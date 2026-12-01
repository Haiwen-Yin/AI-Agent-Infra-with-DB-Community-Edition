"""Verify recorded business outcomes against a configured connector's snapshot."""

import json
import os
from typing import Literal

from pydantic import Field, ValidationError

from . import identity_api, task_origins
from .continuity_contracts import Contract, Identifier
from .continuity_state import ContinuityConflict


class ConnectorReceipt(Contract):
    schema_version: Literal[1]
    receipt_id: Identifier
    namespace: Identifier
    object_key: Identifier
    attempt_id: Identifier
    request_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    operation: Literal["READ", "WRITE"]
    outcome: Literal["CONFIRMED", "REJECTED"]


def _read_snapshot(tx, actor, domain, namespace, revision_id, digest):
    revision = tx.query_one(
        "SELECT r.SOURCE_ID,s.CONFIG_DIGEST FROM CX_AGENT_SOURCE_REVISIONS r "
        "JOIN CX_AGENT_SOURCES s ON s.SOURCE_ID=r.SOURCE_ID "
        "WHERE r.REVISION_ID=:revision AND s.SOURCE_KIND='DOCUMENT' AND r.SOURCE_PATH='/' "
        "AND EXISTS (SELECT 1 FROM CX_AGENT_SYNC_IMPORTS i JOIN CX_AGENT_SYNC_JOBS j ON j.JOB_ID=i.JOB_ID "
        "WHERE i.REVISION_ID=r.REVISION_ID AND j.SOURCE_ID=s.SOURCE_ID AND j.CONFIG_DIGEST=s.CONFIG_DIGEST "
        "AND j.STATUS='SUCCEEDED')",
        {"revision": revision_id},
    )
    try:
        configured = json.loads(os.environ.get("CX_BUSINESS_RECEIPT_SOURCES", "{}"))
        pinned = configured.get(namespace) if isinstance(configured, dict) else None
    except ValueError:
        pinned = None
    if not revision or pinned != dict(revision):
        raise PermissionError("configured connector receipt unavailable")
    snapshot = task_origins.resolve(tx, actor, domain, "SOURCE", revision["source_id"], revision_id, digest)
    try:
        return ConnectorReceipt.model_validate_json(snapshot["text"], strict=True)
    except ValidationError as exc:
        raise ContinuityConflict("INVALID_BUSINESS_RECEIPT", "The connector receipt has an invalid format") from exc


def attach(tx, actor, task, object_id, attempt_id, revision_id, digest):
    identity_api._require(actor, "tasks.write")
    link = tx.query_one(
        "SELECT SECURITY_DOMAIN_ID,NAMESPACE,EXTERNAL_KEY FROM CX_TASK_BUSINESS_LINKS "
        "WHERE OBJECT_ID=:object_id AND PLAN_ID=:plan",
        {"object_id": object_id, "plan": task["plan_id"]},
    )
    attempt = tx.query_one(
        "SELECT a.REQUEST_DIGEST,c.SECURITY_DOMAIN_ID FROM CX_TASK_CONTINUITY_ATTEMPTS a "
        "JOIN CX_TASK_CONTINUITY_LINKS c ON c.CONTINUITY_ID=a.CONTINUITY_ID "
        "WHERE a.ATTEMPT_ID=:attempt AND c.CANONICAL_TASK_ID=:plan",
        {"attempt": attempt_id, "plan": str(task["plan_id"])},
    )
    if not link or not attempt or link["security_domain_id"] != attempt["security_domain_id"]:
        raise PermissionError("business receipt target unavailable")
    domain = link["security_domain_id"]
    receipt = _read_snapshot(tx, actor, domain, link["namespace"], revision_id, digest)
    if (receipt.namespace, receipt.object_key, receipt.attempt_id, receipt.request_digest) != (
        link["namespace"], link["external_key"], attempt_id, attempt["request_digest"],
    ):
        raise ContinuityConflict("BUSINESS_RECEIPT_MISMATCH", "The receipt identifies a different operation")
    params = {"object_id": object_id, "plan": task["plan_id"], "attempt": attempt_id, "revision": revision_id,
              "digest": digest, "operation": receipt.operation, "outcome": receipt.outcome, "actor": actor}
    existing = tx.query_one(
        "SELECT ATTEMPT_ID,OBJECT_ID,PLAN_ID,SOURCE_DIGEST FROM CX_BUSINESS_RECEIPTS WHERE SOURCE_REVISION_ID=:revision",
        {"revision": revision_id},
    )
    if existing:
        if (existing["attempt_id"], existing["object_id"], existing["plan_id"], existing["source_digest"]) != (
            attempt_id, object_id, task["plan_id"], digest,
        ):
            raise ContinuityConflict("BUSINESS_RECEIPT_MISMATCH", "The receipt already identifies another operation")
        return {"source_revision_id": revision_id, "outcome": receipt.outcome, "replayed": True}
    tx.execute(
        "INSERT INTO CX_BUSINESS_RECEIPTS (SOURCE_REVISION_ID,OBJECT_ID,PLAN_ID,ATTEMPT_ID,SOURCE_DIGEST,"
        "OPERATION_KIND,OUTCOME,ACTOR_ID) VALUES (:revision,:object_id,:plan,:attempt,:digest,:operation,:outcome,:actor)",
        params,
    )
    identity_api._audit_tx(tx, actor, "BUSINESS_RECEIPT_ATTACHED", "TASK", str(task["plan_id"]), "ALLOW", revision_id)
    return {"source_revision_id": revision_id, "outcome": receipt.outcome, "replayed": False}
