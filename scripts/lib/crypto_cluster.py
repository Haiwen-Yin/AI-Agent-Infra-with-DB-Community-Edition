"""Enterprise replay writer epochs. Database locks span the protected write."""
from __future__ import annotations

import os
import uuid

from . import connection, crypto_policy, crypto_service, edition_features, governed_approval

ENV = "CX_CRYPTO_REPLAY_NODES"
ACTION = "PLATFORM_CRYPTO_WRITER"


class Blocked(RuntimeError):
    pass


def members():
    if edition_features.EDITION != "Enterprise":
        raise PermissionError("Enterprise writer coordination required")
    nodes = sorted(crypto_policy._identifier(n.strip()) for n in os.environ.get(ENV,"").split(","))
    if not 1<=len(nodes)<=64 or len(set(nodes))!=len(nodes):
        raise ValueError("Invalid writer membership")
    node = crypto_policy._identifier(os.environ.get("MEMORY_SERVER_NODE_ID",""))
    if node not in nodes:
        raise Blocked("Writer is outside membership")
    return nodes,node


def binding(host):
    nodes,_ = members()
    if not host or "model-replay" not in host.writes or len(host.product)>64:
        raise Blocked("Preloaded replay policy required")
    policy,key=host.versions[host.active]
    scope = dict(product=host.product,domain=host.domain,subject=host.subject,purpose="model-replay")
    doc = dict(scope_id=governed_approval.digest(scope),policy_version=policy.policy_version,
               key_version=policy.key_version,nodes=nodes,**scope)
    # Confirm identical key material across hosts without persisting key bytes.
    if isinstance(key, crypto_service.WrappingProvider):
        doc.update(provider=key.provider, algorithm=key.algorithm)
    doc["key_ref"]=crypto_service.confirmation(key,b"chuanxu-writer-confirmation/v1\n"+crypto_service.canonical(doc))
    return doc


def _change(tx,sql,params):
    if tx.execute(sql,params)!=1:
        raise Blocked("Writer state changed")


def _active(tx,doc):
    rows=tx.query("SELECT POLICY_VERSION,KEY_VERSION,KEY_REF FROM CX_CRYPTO_POLICIES "
                  "WHERE SCOPE_ID=:sid AND POLICY_STATUS='ACTIVE' FOR UPDATE",{"sid":doc["scope_id"]})
    if len(rows)>1:
        raise Blocked("Ambiguous writer epoch")
    return rows[0] if rows else None


def check_writer(tx,host):
    if ENV not in os.environ:
        return
    if tx is None:
        raise Blocked("Writer transaction required")
    doc=binding(host)
    row=_active(tx,doc)
    if not row or any(row[k]!=doc[k] for k in ("policy_version","key_version","key_ref")):
        raise Blocked("Refresh writer policy before storing replay data")
    key=tx.query_one("SELECT KEY_STATUS FROM CX_CRYPTO_KEYS WHERE KEY_REF=:ref_id AND KEY_VERSION=:kv "
                     "AND (EXPIRES_AT IS NULL OR EXPIRES_AT>CURRENT_TIMESTAMP) FOR UPDATE",
                     dict(ref_id=doc["key_ref"],kv=doc["key_version"]))
    if not key or key["key_status"]!="ACTIVE":
        raise Blocked("Writer key unavailable")


def _event(tx,doc,actor,operation,decision):
    _change(tx,"INSERT INTO CX_CRYPTO_EVIDENCE(EVIDENCE_ID,SCOPE_ID,POLICY_VERSION,ACTOR_ID,"
            "CORRELATION_ID,OPERATION_NAME,DECISION_CODE,OBJECT_DIGEST,OBSERVED_AT) "
            "VALUES(:eid,:sid,:pv,:actor,:corr,:op,:decision,:obj,CURRENT_TIMESTAMP)",
            dict(eid=uuid.uuid4().hex,sid=doc["scope_id"],pv=doc["policy_version"],actor=actor,
                 corr=governed_approval.digest(doc),op=operation,decision=decision,obj=doc["key_ref"]))


def _prepare(tx,doc,actor,reviewer):
    if not actor or not reviewer or actor==reviewer:
        raise PermissionError("Independent approval required")
    rid=governed_approval.digest(doc)
    # Serialize the first epoch too, when no ACTIVE policy exists yet.
    if not tx.query_one("SELECT KEY_REF FROM CX_CRYPTO_KEYS WHERE KEY_REF=:sid AND KEY_VERSION='cluster' "
                        "FOR UPDATE",dict(sid=doc["scope_id"])):
        _change(tx,"INSERT INTO CX_CRYPTO_KEYS(KEY_REF,KEY_VERSION,PROVIDER_ID,ALGORITHM_ID,USAGE_KIND,KEY_STATUS,CREATED_AT) "
                "VALUES(:sid,'cluster','internal','NONE','scope-lock','RESERVED',CURRENT_TIMESTAMP)",
                dict(sid=doc["scope_id"]))
    old=_active(tx,doc)
    prior=old["policy_version"] if old else 0
    row=tx.query_one("SELECT REQUESTED_BY,APPROVED_BY,ROTATION_STATUS FROM CX_CRYPTO_ROTATIONS "
                     "WHERE ROTATION_ID=:rid FOR UPDATE",dict(rid=rid))
    if row:
        if row["requested_by"]!=actor or row["approved_by"]!=reviewer:
            raise Blocked("Rotation participants changed")
        return row["rotation_status"]
    if prior>=doc["policy_version"] or (old and old["key_version"]==doc["key_version"]):
        raise Blocked("A new key and higher policy version are required")
    if tx.query_one("SELECT POLICY_VERSION FROM CX_CRYPTO_POLICIES WHERE SCOPE_ID=:sid "
                    "AND (KEY_VERSION=:kv OR POLICY_STATUS='PREPARED')",dict(sid=doc["scope_id"],kv=doc["key_version"])):
        raise Blocked("Key version reused or rotation pending")
    _change(tx,"INSERT INTO CX_CRYPTO_ROTATIONS(ROTATION_ID,SCOPE_ID,FROM_VERSION,TO_VERSION,REQUESTED_BY,"
            "APPROVED_BY,ROTATION_STATUS,FENCE_NO,REQUESTED_AT) "
            "VALUES(:rid,:sid,:prior_pv,:pv,:actor,:reviewer,'PREPARED',0,CURRENT_TIMESTAMP)",
            dict(rid=rid,sid=doc["scope_id"],prior_pv=prior,pv=doc["policy_version"],actor=actor,reviewer=reviewer))
    _change(tx,"INSERT INTO CX_CRYPTO_KEYS(KEY_REF,KEY_VERSION,PROVIDER_ID,ALGORITHM_ID,USAGE_KIND,KEY_STATUS,CREATED_AT) "
            "VALUES(:ref_id,:kv,:provider_id,:alg_id,'model-replay','PREPARED',CURRENT_TIMESTAMP)",
            dict(ref_id=doc["key_ref"],kv=doc["key_version"],provider_id=doc.get("provider","local"),
                 alg_id=doc.get("algorithm","A256KW+A256GCM")))
    _change(tx,"INSERT INTO CX_CRYPTO_POLICIES(SCOPE_ID,POLICY_VERSION,PRODUCT_KEY,DOMAIN_ID,SUBJECT_ID,PURPOSE,"
            "KEY_REF,KEY_VERSION,PROVIDER_ID,SIGNATURE_MODE,POLICY_STATUS,CREATED_BY,CREATED_AT) "
            "VALUES(:sid,:pv,:prod,:dom,:subj,'model-replay',:ref_id,:kv,:provider_id,'NONE','PREPARED',:actor,CURRENT_TIMESTAMP)",
            dict(sid=doc["scope_id"],pv=doc["policy_version"],prod=doc["product"],dom=doc["domain"],
                 subj=doc["subject"],ref_id=doc["key_ref"],kv=doc["key_version"],actor=actor,
                 provider_id=doc.get("provider","local")))
    _event(tx,doc,actor,ACTION,"PREPARED")
    return "PREPARED"


def _clock():
    if connection.DATABASE_DIALECT in {"pg","postgresql"}:
        return "clock_timestamp()","INTERVAL '60 seconds'"
    return "CURRENT_TIMESTAMP","INTERVAL '60' SECOND"


def _advance(tx,doc,actor,reviewer,fence=None):
    nodes,node=members()
    if doc["nodes"]!=nodes:
        raise Blocked("Writer membership changed")
    rid=governed_approval.digest(doc)
    state=_prepare(tx,doc,actor,reviewer)
    if state=="COMPLETED":
        return dict(status=state)
    if state!="PREPARED":
        raise Blocked("Rotation unavailable")
    now,ttl=_clock()
    ack=tx.query_one("SELECT POLICY_DIGEST,ACK_STATUS FROM CX_CRYPTO_NODE_ACKS WHERE ROTATION_ID=:rid AND NODE_ID=:nd",
                     dict(rid=rid,nd=node))
    if not ack:
        _change(tx,"INSERT INTO CX_CRYPTO_NODE_ACKS(ROTATION_ID,NODE_ID,POLICY_DIGEST,ACK_STATUS,ACK_AT) "
                f"VALUES(:rid,:nd,:pd,'READY',{now})",dict(rid=rid,nd=node,pd=rid))
        _event(tx,doc,node,"WRITER_ACK","READY")
    elif ack["policy_digest"]!=rid or ack["ack_status"]!="READY":
        raise Blocked("Writer acknowledgement mismatch")
    else:
        _change(tx,f"UPDATE CX_CRYPTO_NODE_ACKS SET ACK_AT={now} WHERE ROTATION_ID=:rid AND NODE_ID=:nd "
                "AND POLICY_DIGEST=:pd AND ACK_STATUS='READY'",dict(rid=rid,nd=node,pd=rid))
    ready=tx.query("SELECT NODE_ID FROM CX_CRYPTO_NODE_ACKS WHERE ROTATION_ID=:rid AND POLICY_DIGEST=:pd "
                   f"AND ACK_STATUS='READY' AND ACK_AT<={now} AND ACK_AT>{now}-{ttl}",dict(rid=rid,pd=rid))
    missing=sorted(set(nodes)-{r["node_id"] for r in ready})
    if missing:
        return dict(status="WAITING",missing=missing)
    if fence is None:
        tx.execute(f"UPDATE CX_CRYPTO_ROTATIONS SET LEASE_OWNER=:nd,LEASE_UNTIL={now}+{ttl},FENCE_NO=FENCE_NO+1 "
                   f"WHERE ROTATION_ID=:rid AND (LEASE_UNTIL IS NULL OR LEASE_UNTIL<={now})",dict(nd=node,rid=rid))
        lease=tx.query_one(f"SELECT FENCE_NO FROM CX_CRYPTO_ROTATIONS WHERE ROTATION_ID=:rid "
                           f"AND LEASE_OWNER=:nd AND LEASE_UNTIL>{now}",dict(rid=rid,nd=node))
        return dict(status="LEASED",fence=int(lease["fence_no"])) if lease else dict(status="BUSY")
    prior=_active(tx,doc)
    source=prior["policy_version"] if prior else 0
    _change(tx,f"UPDATE CX_CRYPTO_ROTATIONS SET ROTATION_STATUS='COMPLETED' WHERE ROTATION_ID=:rid "
            f"AND ROTATION_STATUS='PREPARED' AND LEASE_OWNER=:nd AND FENCE_NO=:fn AND LEASE_UNTIL>{now} "
            "AND FROM_VERSION=:pv",dict(rid=rid,nd=node,fn=fence,pv=source))
    if prior:
        _change(tx,"UPDATE CX_CRYPTO_POLICIES SET POLICY_STATUS='HISTORICAL' WHERE SCOPE_ID=:sid "
                "AND POLICY_VERSION=:pv AND POLICY_STATUS='ACTIVE'",dict(sid=doc["scope_id"],pv=source))
        _change(tx,"UPDATE CX_CRYPTO_KEYS SET KEY_STATUS='READ_ONLY' WHERE KEY_REF=:ref_id AND KEY_VERSION=:kv "
                "AND KEY_STATUS='ACTIVE'",dict(ref_id=prior["key_ref"],kv=prior["key_version"]))
    _change(tx,"UPDATE CX_CRYPTO_KEYS SET KEY_STATUS='ACTIVE' WHERE KEY_REF=:ref_id AND KEY_VERSION=:kv "
            "AND KEY_STATUS='PREPARED' AND (EXPIRES_AT IS NULL OR EXPIRES_AT>CURRENT_TIMESTAMP)",
            dict(ref_id=doc["key_ref"],kv=doc["key_version"]))
    _change(tx,"UPDATE CX_CRYPTO_POLICIES SET POLICY_STATUS='ACTIVE' WHERE SCOPE_ID=:sid "
            "AND POLICY_VERSION=:pv AND KEY_REF=:ref_id AND POLICY_STATUS='PREPARED'",
            dict(sid=doc["scope_id"],pv=doc["policy_version"],ref_id=doc["key_ref"]))
    _event(tx,doc,actor,ACTION,"COMPLETED")
    return dict(status="COMPLETED")


def request(actor,reason):
    from .crypto_rotation import _require
    _require(actor)
    return governed_approval.request(actor,ACTION,binding(crypto_policy.configured()),reason)


def advance(actor,action_id,fence=None):
    from .crypto_rotation import _require,PERMISSION
    _require(actor)
    def apply(tx):
        doc=binding(crypto_policy.configured())
        action=governed_approval.require_tx(tx,action_id,ACTION,doc,PERMISSION)
        if action["proposed_by"]!=actor:
            raise PermissionError("Original requester required")
        _require(actor)
        return _advance(tx,doc,actor,action["decided_by"],fence)
    return connection.execute_transaction_callback(apply)


def _retention(tx, doc, actor, version, backup=None):
    """Store recovery holds against an immutable writer epoch. Never erase provider keys."""
    params = dict(sid=doc["scope_id"], pv=version)
    row = tx.query_one(
        "SELECT KEY_VERSION,PROVIDER_ID,POLICY_STATUS FROM CX_CRYPTO_POLICIES "
        "WHERE SCOPE_ID=:sid AND POLICY_VERSION=:pv AND PURPOSE='model-replay' FOR UPDATE", params)
    if not row or row["policy_status"] not in {"ACTIVE","HISTORICAL"}:
        raise Blocked("Unknown writer epoch")
    if backup is not None:
        # A backup may span multiple epochs. Bind the hold to both identifiers.
        hold = governed_approval.digest(dict(**params, backup=backup))
        if not tx.query_one("SELECT EVIDENCE_ID FROM CX_CRYPTO_EVIDENCE WHERE EVIDENCE_ID=:eid",
                            dict(eid=hold)):
            _change(tx,"INSERT INTO CX_CRYPTO_EVIDENCE(EVIDENCE_ID,SCOPE_ID,POLICY_VERSION,ACTOR_ID,"
                    "CORRELATION_ID,OPERATION_NAME,DECISION_CODE,OBJECT_DIGEST,OBSERVED_AT) "
                    "VALUES(:eid,:sid,:pv,:actor,:corr,'REPLAY_BACKUP','RETAINED',:obj,CURRENT_TIMESTAMP)",
                    dict(**params,eid=hold,actor=actor,corr=hold,obj=backup))
        return dict(status="RETAINED",reference=hold)
    reasons = []
    if row["policy_status"]=="ACTIVE":
        reasons.append("ACTIVE_WRITER")
    limit = " LIMIT 1" if connection.DATABASE_DIALECT in ("postgresql","pg") else " FETCH FIRST 1 ROWS ONLY"
    if tx.query_one("SELECT EVIDENCE_ID FROM CX_CRYPTO_EVIDENCE WHERE SCOPE_ID=:sid AND POLICY_VERSION=:pv "
                    "AND OPERATION_NAME='REPLAY_BACKUP' AND DECISION_CODE='RETAINED'"+limit,params):
        reasons.append("BACKUP_RETAINED")
    reference = row["provider_id"]+":aigcm:v2:"+row["key_version"]
    if tx.query_one("SELECT 1 AS PRESENT_FLAG FROM CX_MODEL_REPLAY_SNAPSHOTS WHERE KEY_REFERENCE=:ref_id"+limit,
                    dict(ref_id=reference)):
        reasons.append("SNAPSHOT_RETAINED")
    # The database cannot certify absence of unregistered offline copies.
    if not reasons:
        reasons.append("OFFLINE_INVENTORY_UNVERIFIED")
    request_id = uuid.uuid4().hex
    for reason in reasons:
        _change(tx,"INSERT INTO CX_CRYPTO_EVIDENCE(EVIDENCE_ID,SCOPE_ID,POLICY_VERSION,ACTOR_ID,"
                "CORRELATION_ID,OPERATION_NAME,DECISION_CODE,OBJECT_DIGEST,OBSERVED_AT) "
                "VALUES(:eid,:sid,:pv,:actor,:corr,'REPLAY_DESTROY_CHECK',:decision,NULL,CURRENT_TIMESTAMP)",
                dict(**params,eid=uuid.uuid4().hex,actor=actor,corr=request_id,decision=reason))
    return dict(status="BLOCKED",reasons=reasons,reference=request_id)


def retention(actor, version, backup=None):
    import re
    from .crypto_rotation import _require
    _require(actor)
    if type(version) is not int or not 1 <= version <= 2147483647:
        raise ValueError("Invalid writer epoch")
    if backup is not None and (not isinstance(backup,str) or not re.fullmatch("[0-9a-f]{64}",backup)):
        raise ValueError("Invalid backup digest")
    doc=binding(crypto_policy.configured())
    return connection.execute_transaction_callback(lambda tx: _retention(tx,doc,actor,version,backup))
