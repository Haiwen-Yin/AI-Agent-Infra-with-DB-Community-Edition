"""Rotate legacy Agent data keys while retaining encrypted recovery versions."""
import base64
from datetime import datetime, timedelta, timezone
import json

from . import connection, crypto_policy, crypto_service, edition_features, governed_approval, identity_api
from .connection_crypto import generate_agent_crypto_key

ACTION = "PLATFORM_AGENT_KEY_ROTATE"
PERMISSION = "users.security.manage"


def _require(actor):
    if edition_features.EDITION!="Enterprise":
        raise PermissionError("Enterprise management required")
    for action in (PERMISSION,"platform.manage","agents.manage.all"):
        identity_api._require(actor,action)


def _host():
    host=crypto_policy.configured()
    if not host or "agent-key" not in host.writes:
        raise ValueError("Managed Agent key storage must be configured")
    return host


def _protect(host,agent_id,version,key):
    if len(base64.b64decode(key,validate=True))!=32:
        raise ValueError("Invalid Agent key material")
    return host.seal({"key":key},"agent-key",f"{agent_id}/{version}")


def stored(agent_id,key):
    host=crypto_policy.configured()
    if host and "agent-key" in host.writes:
        if edition_features.EDITION!="Enterprise":
            raise PermissionError("Managed Agent key storage requires Enterprise")
        return _protect(host,agent_id,1,key)
    return key


def read(agent_id,version,value,host=None):
    if value and value.startswith(crypto_service.PREFIX):
        host=host or crypto_policy.configured()
        if not host:
            raise ValueError("Agent key policy unavailable")
        return host.open(value,"agent-key",f"{agent_id}/{version}")["key"]
    return value


def _get(tx,key):
    row=tx.query_one("SELECT CONFIG_VALUE FROM SYSTEM_CONFIG WHERE CONFIG_KEY=:ck FOR UPDATE",dict(ck=key))
    return row["config_value"] if row else None


def _store(tx,key,value,exists):
    sql=("UPDATE SYSTEM_CONFIG SET CONFIG_VALUE=:cv,UPDATED_AT=CURRENT_TIMESTAMP WHERE CONFIG_KEY=:ck"
         if exists else "INSERT INTO SYSTEM_CONFIG(CONFIG_KEY,CONFIG_VALUE) VALUES(:ck,:cv)")
    if tx.execute(sql,dict(ck=key,cv=value))!=1:
        raise RuntimeError("Agent key state changed")


def _targets(tx,agent_id):
    if agent_id is not None and (not isinstance(agent_id,str) or not agent_id.strip() or len(agent_id)>64):
        raise ValueError("Invalid Agent")
    clause=" AND AGENT_ID=:aid" if agent_id is not None else ""
    agents=tx.query("SELECT AGENT_ID FROM AGENT_REGISTRY WHERE STATUS NOT IN ('DELETED','DECOMMISSIONED')"
                    +clause+" ORDER BY AGENT_ID FOR UPDATE",dict(aid=agent_id) if agent_id else {})
    if not agents:
        raise ValueError("No eligible Agent")
    result=[]
    for row in agents:
        aid=row["agent_id"]
        prior=_get(tx,"agent_crypto_key_version:"+aid)
        value=_get(tx,"agent_crypto_key:"+aid)
        if (prior is None)!=(value is None) or (prior is not None and int(prior)<1):
            raise ValueError("Agent key state requires recovery")
        result.append((aid,int(prior or 0),value))
    return result


def _binding(host,agent_id,targets):
    policy,key=host.versions[host.active]
    return dict(product=host.product,domain=host.domain,subject=host.subject,purpose="agent-key",
                key_version=host.active,policy_version=policy.policy_version,agent_id=agent_id,
                count=len(targets),selection=crypto_service.confirmation(key,b"chuanxu-agent-rotation/v1\n"+
                crypto_service.canonical(targets)))


def request(actor,agent_id,reason,execute_at=None):
    _require(actor)
    if execute_at is not None:
        due=datetime.fromisoformat(execute_at)
        now=datetime.now(timezone.utc)
        if due.tzinfo is None or not now < due <= now+timedelta(minutes=12):
            raise ValueError("Choose a time within the current approval window")
    doc=connection.execute_transaction_callback(lambda tx:_binding(_host(),agent_id,_targets(tx,agent_id)))
    if execute_at is not None:
        doc["execute_at"]=due.astimezone(timezone.utc).isoformat()
    return governed_approval.request(actor,ACTION,doc,reason)


def scheduled(action_id):
    """One-shot timer entry. The database card supplies the actor and selection."""
    if edition_features.EDITION!="Enterprise":
        raise PermissionError("Enterprise management required")
    row=connection.execute_query_one("SELECT PROPOSED_BY,PAYLOAD_JSON FROM CX_ACTION_CARDS "
        "WHERE ACTION_ID=:aid AND ACTION_TYPE=:kind AND STATUS='CONFIRMED' "
        "AND CHANNEL_ID='CH_PLATFORM_ADMINISTRATION'",dict(aid=action_id,kind=ACTION))
    if not row:
        raise PermissionError("Confirmed schedule required")
    raw=row["payload_json"]
    if hasattr(raw,"read"):
        raw=raw.read()
    payload=raw if isinstance(raw,dict) else json.loads(raw)
    doc=payload["binding"]
    if not doc.get("execute_at"):
        raise PermissionError("Scheduled approval required")
    return apply(row["proposed_by"],doc["agent_id"],action_id,execute_at=doc["execute_at"])


def _rotate(tx,host,aid,version,previous):
    if previous is not None:
        clear=read(aid,version,previous,host)
        retained=_protect(host,aid,version,clear)
        if read(aid,version,retained,host)!=clear:
            raise ValueError("Recovery verification failed")
        _store(tx,f"agent_history:{aid}:{version}",retained,False)
    current=generate_agent_crypto_key()
    next_version=version+1
    _store(tx,"agent_crypto_key:"+aid,_protect(host,aid,next_version,current),previous is not None)
    _store(tx,"agent_crypto_key_version:"+aid,str(next_version),previous is not None)
    if read(aid,next_version,_get(tx,"agent_crypto_key:"+aid),host)!=current:
        raise ValueError("New key verification failed")
    return dict(agent_id=aid,key_version=next_version)


def apply(actor,agent_id,action_id,*,execute_at=None):
    _require(actor)
    def execute(tx):
        host=_host()
        targets=_targets(tx,agent_id)
        scope=governed_approval.digest([ACTION,actor,action_id,agent_id])
        prior=tx.query_one("SELECT EVIDENCE_ID FROM CX_CRYPTO_EVIDENCE WHERE EVIDENCE_ID=:eid",dict(eid=scope))
        if prior:
            return dict(rotated=[],count=0,idempotent=True)
        doc=_binding(host,agent_id,targets)
        if execute_at is not None:
            due=datetime.fromisoformat(execute_at)
            if due.tzinfo is None or datetime.now(timezone.utc)<due:
                raise PermissionError("Scheduled execution is not due")
            doc["execute_at"]=execute_at
        action=governed_approval.require_tx(tx,action_id,ACTION,doc,PERMISSION)
        if action["proposed_by"]!=actor:
            raise PermissionError("Original requester required")
        _require(actor)
        results=[_rotate(tx,host,*item) for item in targets]
        if tx.execute("INSERT INTO CX_CRYPTO_EVIDENCE(EVIDENCE_ID,SCOPE_ID,POLICY_VERSION,ACTOR_ID,"
                      "CORRELATION_ID,OPERATION_NAME,DECISION_CODE,OBJECT_DIGEST,OBSERVED_AT) "
                      "VALUES(:eid,:sid,:pv,:actor,:corr,:op,'COMPLETED',:obj,CURRENT_TIMESTAMP)",
                      dict(eid=scope,sid=governed_approval.digest(doc),pv=doc["policy_version"],
                           actor=actor,corr=action_id,op=ACTION,obj=doc["selection"]))!=1:
            raise RuntimeError("Rotation evidence unavailable")
        return dict(rotated=results,count=len(results),idempotent=False)
    return connection.execute_transaction_callback(execute)
