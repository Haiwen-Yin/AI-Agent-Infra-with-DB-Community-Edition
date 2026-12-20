"""Dashboard view of local policy, endpoint observations and bounded audit evidence."""
import os
from datetime import datetime,timezone

from . import connection, crypto_policy, edition_features, identity_api, product_identity, transport_policy


def audit_view(actor):
    """Scope digests aren't domain identifiers. Don't infer access from domain membership."""
    if edition_features.EDITION!="Enterprise":
        raise PermissionError("Enterprise audit required")
    access=identity_api.effective_access(actor,"audit.read")
    if access.get("decision")!="ALLOW":
        raise PermissionError("Audit access required")
    if "ALL" not in (access.get("scopes") or []):
        return dict(available=False,events=[])
    limit="LIMIT 50" if connection.DATABASE_DIALECT in ("postgresql","pg") else "FETCH FIRST 50 ROWS ONLY"
    events=connection.execute_query("SELECT OPERATION_NAME,DECISION_CODE,POLICY_VERSION,OBSERVED_AT,"
        "ACTOR_ID,SCOPE_ID,CORRELATION_ID FROM CX_CRYPTO_EVIDENCE ORDER BY OBSERVED_AT DESC,EVIDENCE_ID DESC "+limit)
    return dict(available=True,events=events)


def status(actor):
    identity_api._require(actor,"platform.manage")
    enterprise=edition_features.EDITION=="Enterprise"
    def allowed(*actions):
        return enterprise and all(identity_api.effective_access(actor,a).get("decision")=="ALLOW" for a in actions)
    try:
        host=crypto_policy.configured()
        state="CONFIGURED" if host else "COMPATIBILITY"
    except ValueError:
        host=None
        state="BLOCKED"
    writes=sorted(host.writes) if host else []
    records=transport_policy.observations()
    now=datetime.now(timezone.utc)
    hops=[]
    agentx=product_identity.identity()["brand_key"]=="agentx"
    for name in transport_policy.HOPS:
        if agentx and name in {"oracle","yashandb"}:
            continue
        selected=[r for r in records if r["hop"]==name]
        for row in selected:
            decision=transport_policy.route_status([(name,row["endpoint_digest"])],now=now)["hops"][0]
            hops.append(dict(row,coverage=decision))
        if not selected:
            hops.append(dict(hop=name,coverage="UNKNOWN"))
    can_replay=allowed("users.security.manage","model_usage.manage")
    modes=[]
    if (host and host.provider=="vault-transit" and os.environ.get("CX_TRANSIT_ROTATION_TOKEN_FILE")
            and allowed("users.security.manage")):
        modes.append("transit")
    if can_replay and "model-replay" in writes:
        modes.append("replay")
        if "CX_CRYPTO_REPLAY_NODES" in os.environ:
            modes.append("writer")
    if "agent-key" in writes and allowed("users.security.manage","agents.manage.all"):
        modes.extend(["agent","all"])
    view=audit_view(actor) if allowed("audit.read","users.security.manage") else {}
    can_audit=bool(view.get("available"))
    evidence=view.get("events",[])
    commercial=None
    if enterprise and can_audit:
        from . import commercial_crypto
        commercial=commercial_crypto.profile(host,product_identity.identity()["product_key"])
    return dict(state=state,enterprise=enterprise,writes=writes,commercial=commercial,
                provider=host.provider if host else None,
                policy_version=host.versions[host.active][0].policy_version if host else None,
                retained=len(host.versions)-1 if host else 0,
                release_policy="CX_RELEASE_TRUST_FILE" in os.environ,
                graph_policy="CX_GRAPH_TRUST_FILE" in os.environ,
                agent_policy="CX_AGENT_PROOF_REGISTRY" in os.environ,
                hops=hops,actions=modes,evidence=evidence,can_audit=can_audit,
                can_export=can_audit and allowed("audit.export") and "ALL" in (
                    identity_api.effective_access(actor,"audit.export").get("scopes") or []),
                observed_at=now.isoformat())
