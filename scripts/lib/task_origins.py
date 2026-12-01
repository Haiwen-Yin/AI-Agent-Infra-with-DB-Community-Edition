"""Record the exact authorized trigger of a new Task Plan."""

import uuid

from . import connection, context_merge, continuity_sources, db4a2a, identity_api
from .continuity_state import ContinuityConflict


SOURCE_KINDS = frozenset({"CONTEXT", "KNOWLEDGE", "MEMORY", "SOURCE", "MESSAGE"})


def _domain_member(tx, actor, domain):
    return tx.query_one(
        "SELECT m.PRINCIPAL_ID FROM CX_DOMAIN_MEMBERS m JOIN CX_SECURITY_DOMAINS d "
        "ON d.SECURITY_DOMAIN_ID=m.SECURITY_DOMAIN_ID JOIN CX_PRINCIPALS p ON p.PRINCIPAL_ID=m.PRINCIPAL_ID "
        "WHERE m.SECURITY_DOMAIN_ID=:domain AND m.PRINCIPAL_ID=:actor AND m.STATUS='ACTIVE' "
        "AND d.STATUS='ACTIVE' AND p.STATUS='ACTIVE' "
        "AND (m.VALID_UNTIL IS NULL OR m.VALID_UNTIL>CURRENT_TIMESTAMP)",
        {"actor": actor, "domain": domain},
    )


def read_message(tx, actor, source_id, *, lock=False):
    row = tx.query_one(
        "SELECT MESSAGE_ID,CHANNEL_ID,THREAD_TYPE,THREAD_ID,BODY_TEXT,CREATED_AT "
        "FROM CX_CHANNEL_MESSAGES WHERE MESSAGE_ID=:id AND MESSAGE_TYPE='TEXT' AND REDACTED_AT IS NULL"
        + (" FOR UPDATE" if lock else ""), {"id": source_id},
    )
    if not row:
        raise PermissionError("task origin message unavailable")
    channel = identity_api._assert_channel_member(actor, row["channel_id"], transaction=tx)
    if row["thread_type"] in {"PRIVATE", "DIRECT"}:
        try:
            thread = identity_api._assert_thread_member(actor, row["thread_id"], transaction=tx)
        except identity_api.IdentityError as exc:
            raise PermissionError("task origin message unavailable") from exc
        if thread["channel_id"] != row["channel_id"] or thread["thread_type"] != row["thread_type"]:
            raise PermissionError("task origin message unavailable")
    if not _domain_member(tx, actor, channel["security_domain_id"]):
        raise PermissionError("task origin message unavailable")
    body = row.pop("body_text")
    row["security_domain_id"] = channel["security_domain_id"]
    row["content_digest"] = db4a2a.context_snapshot({"body": body.read() if hasattr(body, "read") else body})
    return row


def resolve(tx, actor, domain, source_kind, source_id, revision_id, source_digest, *, lock=False):
    if not _domain_member(tx, actor, domain):
        raise PermissionError("task origin access denied")
    if source_kind == "CONTEXT":
        context = context_merge.context_row(tx, source_id, lock=lock)
        context_merge.authorize_context(tx, actor, context)
        if revision_id != str(context["context_id"]) or db4a2a.context_snapshot(context["context_data"]) != source_digest:
            raise ContinuityConflict("STALE_ORIGIN", "The source context version has changed")
        return context
    if source_kind == "MESSAGE":
        message = read_message(tx, actor, source_id, lock=lock)
        if message["security_domain_id"] != domain:
            raise PermissionError("task origin message outside current security domain")
        if revision_id != message["message_id"] or source_digest != message["content_digest"]:
            raise ContinuityConflict("STALE_ORIGIN", "The source message has changed")
        return message
    value = {"family": source_kind, "entity_id": source_id, "revision_id": revision_id,
             "content_digest": source_digest}
    return continuity_sources.resolve(tx, actor, domain, value, purpose="WORK_CONTEXT")


def create(tx, actor, domain, goal, agent, source_kind, source_id, revision_id, source_digest, idempotency_key):
    identity_api._require(actor, "tasks.write")
    if source_kind not in SOURCE_KINDS:
        raise ValueError("invalid task source")
    if not goal.strip():
        raise ValueError("task objective is required")
    if not tx.query_one(
        "SELECT PRINCIPAL_ID FROM CX_PRINCIPALS WHERE PRINCIPAL_ID=:agent AND PRINCIPAL_TYPE='AGENT' AND STATUS='ACTIVE'",
        {"agent": agent},
    ):
        raise PermissionError("task Agent unavailable")
    if not _domain_member(tx, actor, domain) or not _domain_member(tx, agent, domain):
        raise PermissionError("task assignment outside the current security domain")
    context_merge.authorize_agent(tx, actor, agent)
    if not tx.query_one(
        "SELECT PRINCIPAL_ID FROM CX_PRINCIPALS WHERE PRINCIPAL_ID=:actor AND STATUS='ACTIVE' FOR UPDATE",
        {"actor": actor},
    ):
        raise PermissionError("task actor unavailable")
    origin = resolve(tx, actor, domain, source_kind, source_id, revision_id, source_digest, lock=True)
    branch_id = origin["branch_id"] if source_kind == "CONTEXT" else None
    request = db4a2a.context_snapshot({
        "domain": domain, "goal": goal, "agent": agent, "source_kind": source_kind, "source_id": source_id,
        "revision_id": revision_id, "source_digest": source_digest,
    })
    prior = tx.query_one(
        "SELECT PLAN_ID, REQUEST_DIGEST FROM CX_TASK_ORIGINS WHERE ACTOR_ID=:actor AND IDEMPOTENCY_KEY=:key",
        {"actor": actor, "key": idempotency_key},
    )
    if prior:
        if prior["request_digest"] != request:
            raise ContinuityConflict("ORIGIN_REQUEST_CONFLICT", "The key already identifies a different task")
        return {"plan_id": str(prior["plan_id"]), "replayed": True}

    args = {"agent": agent, "goal": goal, "branch": branch_id}
    values = "VALUES(:agent,:goal,'PENDING',5,:branch)"
    if connection.DATABASE_DIALECT in {"pg", "postgresql"}:
        row = tx.query_one(
            f"INSERT INTO TASK_PLANS (AGENT_ID, GOAL, STATUS, PRIORITY, BRANCH_ID) {values} RETURNING PLAN_ID",
            args,
        )
        plan_id = row["plan_id"]
    else:
        plan_id = "PLAN_" + uuid.uuid4().hex
        tx.execute(
            "INSERT INTO TASK_PLANS (PLAN_ID, AGENT_ID, GOAL, STATUS, PRIORITY, BRANCH_ID) "
            "VALUES (:plan,:agent,:goal,'PENDING',5,:branch)",
            {**args, "plan": plan_id},
        )
    tx.execute(
        "INSERT INTO CX_TASK_ORIGINS (PLAN_ID,ACTOR_ID,SECURITY_DOMAIN_ID,IDEMPOTENCY_KEY,REQUEST_DIGEST,"
        "SOURCE_KIND,SOURCE_ID,REVISION_ID,SOURCE_DIGEST) "
        "VALUES (:plan,:actor,:domain,:key,:request,:kind,:source,:rev,:digest)",
        {"plan": plan_id, "actor": actor, "domain": domain, "key": idempotency_key, "request": request,
         "kind": source_kind, "source": source_id, "rev": revision_id, "digest": source_digest},
    )
    if source_kind == "CONTEXT":
        tx.execute(
            "INSERT INTO WORKSPACE_TASKS (WORKSPACE_ID,PLAN_ID) VALUES (:workspace,:plan)",
            {"workspace": origin["workspace_id"], "plan": plan_id},
        )
    identity_api._audit_tx(tx, actor, "TASK_ORIGIN_CREATE", "TASK", str(plan_id), "ALLOW", "Exact task origin")
    return {"plan_id": str(plan_id), "replayed": False}
