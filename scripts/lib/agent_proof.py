"""Optional additional possession proof for an already registered Agent."""
import hashlib
import json
import os
import re
import secrets

from . import connection, crypto_service, product_identity, release_trust
from .crypto_policy import _unique

ENV="CX_AGENT_PROOF_REGISTRY"


def _digest(value):
    return hashlib.sha256(crypto_service.canonical(value)).hexdigest()


def _policy(agent_id,credential):
    if ENV not in os.environ:
        return None
    config=json.loads(release_trust._read(os.environ[ENV]),object_pairs_hook=_unique)
    if (not isinstance(config,dict) or set(config)!={"schema","agents"}
            or config["schema"]!="chuanxu-agent-proof-registry/v1" or not isinstance(config["agents"],dict)):
        raise ValueError("Invalid Agent proof registry")
    if agent_id not in config["agents"]:
        return None
    return release_trust.resolve_policy(config["agents"][agent_id],product_identity.identity()["product_key"],
                                        "agent-proof",agent_id,credential["credential_id"])


def _claims(body,operation,nonce):
    if operation not in ("activation","token"):
        raise ValueError("Invalid operation")
    claims=dict(operation=operation,challenge=nonce,agent_id=body.agent_id,instance_id=body.instance_id,
                node_id=body.node_id,channel_id=body.channel_id,security_domain_id=body.security_domain_id,
                scopes=sorted(set(body.scopes)))
    if operation=="activation":
        claims["baseline_digest"]=_digest(body.baseline)
    return claims


def _record(tx,nonce,scope,policy,claims,decision):
    eid=_digest([decision,nonce])
    count=tx.execute("INSERT INTO CX_CRYPTO_EVIDENCE(EVIDENCE_ID,SCOPE_ID,POLICY_VERSION,ACTOR_ID,"
                     "CORRELATION_ID,OPERATION_NAME,DECISION_CODE,OBJECT_DIGEST,OBSERVED_AT) "
                     "VALUES(:eid,:sid,:pv,:aid,:corr,'AGENT_PROOF',:decision,:obj,CURRENT_TIMESTAMP)",
                     dict(eid=eid,sid=_digest(vars(scope)),pv=policy.policy_version,aid=claims["agent_id"],
                          corr=_digest(nonce),decision=decision,obj=_digest(claims)))
    if count!=1:
        raise ValueError("Proof recording failed")


def issue(body,credential,operation):
    from dataclasses import asdict
    policy_set=_policy(body.agent_id,credential)
    if policy_set is None:
        raise ValueError("Managed proof unavailable")
    scope,policy,mode,_=policy_set
    nonce=secrets.token_hex(32)
    claims=_claims(body,operation,nonce)
    connection.execute_transaction_callback(lambda tx:_record(tx,nonce,scope,policy,claims,"ISSUED"))
    return dict(scope=asdict(scope),policy=asdict(policy),mode=mode,claims=claims,expires_in=60)


def require(body,credential,operation):
    policy_set=_policy(body.agent_id,credential)
    proof=getattr(body,"possession_proof",None)
    if policy_set is None:
        if proof is not None:
            raise ValueError("Agent proof policy unavailable")
        return
    if not proof or not re.fullmatch("[0-9a-f]{64}",proof.nonce):
        raise ValueError("Missing proof")
    scope,policy,mode,trusted=policy_set
    claims=_claims(body,operation,proof.nonce)
    crypto_service.verify(crypto_service.canonical(claims),proof.signature,scope,policy,mode,trusted)
    def consume(tx):
        cutoff=("clock_timestamp()-INTERVAL '60 seconds'" if connection.DATABASE_DIALECT in {"pg","postgresql"}
                else "CURRENT_TIMESTAMP-INTERVAL '60' SECOND")
        row=tx.query_one("SELECT OBJECT_DIGEST FROM CX_CRYPTO_EVIDENCE WHERE EVIDENCE_ID=:eid AND "
                         "SCOPE_ID=:sid AND POLICY_VERSION=:pv AND ACTOR_ID=:aid AND OPERATION_NAME='AGENT_PROOF' "
                         f"AND DECISION_CODE='ISSUED' AND OBSERVED_AT>{cutoff} FOR UPDATE",
                         dict(eid=_digest(["ISSUED",proof.nonce]),sid=_digest(vars(scope)),
                              pv=policy.policy_version,aid=body.agent_id))
        if not row or row["object_digest"]!=_digest(claims):
            raise ValueError("Expired or invalid challenge")
        if tx.query_one("SELECT EVIDENCE_ID FROM CX_CRYPTO_EVIDENCE WHERE EVIDENCE_ID=:eid",
                        dict(eid=_digest(["CONSUMED",proof.nonce]))):
            raise ValueError("Already used")
        if not tx.query_one("SELECT CREDENTIAL_ID FROM CX_AGENT_CREDENTIALS WHERE AGENT_ID=:aid AND "
                            "CREDENTIAL_ID=:cid AND STATUS='ACTIVE' AND REVOKED_AT IS NULL AND "
                            "(EXPIRES_AT IS NULL OR EXPIRES_AT>CURRENT_TIMESTAMP) FOR UPDATE",
                            dict(aid=body.agent_id,cid=credential["credential_id"])):
            raise ValueError("Credential unavailable")
        _record(tx,proof.nonce,scope,policy,claims,"CONSUMED")
    connection.execute_transaction_callback(consume)
