"""Governed, finite transactions for rewrapping replay snapshots."""
from __future__ import annotations

import hashlib
import uuid

from . import connection, crypto_service, edition_features, governed_approval, identity_api
from .connection_crypto import local_policy, read_scoped
from .model_governance_api import _json

ACTION = "PLATFORM_CRYPTO_REWRAP"
PERMISSION = "users.security.manage"


def _binding(host, requests):
    if host is None or "model-replay" not in host.writes:
        raise ValueError("Replay write policy required")
    if (not isinstance(requests, list) or not 1 <= len(requests) <= 50
            or any(not isinstance(v, str) or not v.strip() or len(v) > 128 for v in requests)
            or len(set(requests)) != len(requests)):
        raise ValueError("Expected 1 to 50 distinct request references")
    policy, key = host.versions[host.active]
    selection = governed_approval.digest(sorted(requests))
    confirmation = crypto_service.confirmation(key, b"chuanxu-replay-rotation/v1\n" + selection.encode())
    return dict(product=host.product, domain=host.domain, subject=host.subject,
                purpose="model-replay", key_version=host.active, policy_version=policy.policy_version,
                count=len(requests), selection=selection, confirmation=confirmation)


def _require(actor):
    if edition_features.EDITION != "Enterprise":
        raise PermissionError("Enterprise management unavailable")
    identity_api._require(actor, PERMISSION)
    identity_api._require(actor, "model_usage.manage")


def request_rewrap(actor, requests, reason):
    _require(actor)
    return governed_approval.request(actor, ACTION, _binding(local_policy(), requests), reason)


def _rewrap_one(tx, host, request):
    """Lock one row. The authenticated key version is the durable progress marker."""
    row = tx.query_one("SELECT RESPONSE_CIPHER,RESPONSE_DIGEST,KEY_REFERENCE FROM "
                       "CX_MODEL_REPLAY_SNAPSHOTS WHERE REQUEST_ID=:rid FOR UPDATE", {"rid":request})
    if not row:
        return "ABSENT"
    blob = row["response_cipher"]
    blob = blob.read() if hasattr(blob, "read") else str(blob)
    value = read_scoped(blob, "model-replay", request, host)
    if not isinstance(value, dict) or not isinstance(value.get("response"), dict):
        raise ValueError("Unexpected snapshot")
    digest = hashlib.sha256(_json(value["response"]).encode()).hexdigest()
    if digest != row["response_digest"]:
        raise ValueError("Snapshot digest mismatch")
    reference = host.replay_reference
    if (blob.startswith(crypto_service.PREFIX) and crypto_service.retained_version(blob) == host.active
            and row["key_reference"] == reference):
        return "CURRENT"
    wrapped = host.seal(value, "model-replay", request)
    if host.open(wrapped, "model-replay", request) != value:
        raise ValueError("Snapshot verification failed")
    count = tx.execute("UPDATE CX_MODEL_REPLAY_SNAPSHOTS SET RESPONSE_CIPHER=:blob_value,"
                       "KEY_REFERENCE=:ref_value WHERE REQUEST_ID=:rid",
                       {"blob_value":wrapped,"ref_value":reference,"rid":request})
    if count != 1:
        raise RuntimeError("Snapshot update was not confirmed")
    return "REWRAPPED"


def _apply(tx, actor, action_id, binding, request):
    host = local_policy()
    if not host or "model-replay" not in host.writes:
        raise ValueError("Active policy unavailable")
    policy, key = host.versions[host.active]
    confirmation = crypto_service.confirmation(key, b"chuanxu-replay-rotation/v1\n" + binding["selection"].encode())
    expected = (host.product,host.domain,host.subject,host.active,policy.policy_version,confirmation)
    if tuple(binding[k] for k in ("product","domain","subject","key_version","policy_version","confirmation")) != expected:
        raise ValueError("Policy changed during rewrap")
    approval = governed_approval.require_tx(tx, action_id, ACTION, binding, PERMISSION)
    if approval["proposed_by"] != actor:
        raise PermissionError("Original requester required")
    _require(actor)
    from .crypto_cluster import check_writer
    check_writer(tx,host)
    try:
        decision = _rewrap_one(tx, host, request)
    except (ValueError, KeyError, TypeError):
        decision = "UNREADABLE"
    tx.execute("INSERT INTO CX_CRYPTO_EVIDENCE(EVIDENCE_ID,SCOPE_ID,POLICY_VERSION,ACTOR_ID,"
               "CORRELATION_ID,OPERATION_NAME,DECISION_CODE,OBJECT_DIGEST,OBSERVED_AT) "
               "VALUES(:eid,:scope_id,:pv,:actor,:corr,:op,:decision,:obj,CURRENT_TIMESTAMP)",
               dict(eid=uuid.uuid4().hex,scope_id=governed_approval.digest(binding),pv=policy.policy_version,
                    actor=actor,corr=action_id,op=ACTION,decision=decision,obj=governed_approval.digest(request)))
    return decision


def apply_rewrap(actor, requests, action_id):
    """Resume with the same IDs. A new approval is required if the original expired."""
    _require(actor)
    binding = _binding(local_policy(), requests)
    ordered = sorted(requests)
    results = []
    for request in ordered:
        decision = connection.execute_transaction_callback(
            lambda tx: _apply(tx, actor, action_id, binding, request))
        results.append(dict(object_digest=governed_approval.digest(request), decision=decision))
        if decision == "UNREADABLE":
            break
    return dict(items=results, remaining=len(ordered)-len(results),
                complete=len(results)==len(ordered) and all(r["decision"] in ("CURRENT","REWRAPPED") for r in results))
