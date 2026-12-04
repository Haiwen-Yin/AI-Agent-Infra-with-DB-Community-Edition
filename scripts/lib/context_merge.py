"""Review and commit an explicit merge of two workspace context branches."""

import json
import uuid

from . import connection, db4a2a, identity_api


class MergeConflict(ValueError):
    """The merge needs another review of its inputs or decisions."""


def native_id(value):
    if connection.DATABASE_DIALECT in {"pg", "postgresql"}:
        return connection.normalize_execution_reference("WORKSPACE", str(value))
    return str(value)


def branch_row(tx, branch_id, *, lock=False):
    pg = connection.DATABASE_DIALECT in {"pg", "postgresql"}
    status, fork = ("STATUS", "SOURCE_CONTEXT_ID") if pg else ("BRANCH_STATUS", "FORK_CONTEXT_ID")
    session_column = "" if pg else "FORK_SESSION_ID, "
    return tx.query_one(
        "SELECT BRANCH_ID, WORKSPACE_ID, PARENT_BRANCH_ID, BRANCH_NAME, AGENT_ID, "
        f"{session_column}{status} AS STATUS, {fork} AS FORK_CONTEXT_ID FROM CONTEXT_BRANCHES WHERE BRANCH_ID=:id"
        + (" FOR UPDATE" if lock else ""),
        {"id": native_id(branch_id)},
    )


def authorize_workspace(tx, actor, workspace_id, *, operation):
    identity_api._require(actor, operation)
    workspace = tx.query_one(
        "SELECT WORKSPACE_ID, WORKSPACE_NAME, OWNER_USER_ID, CURRENT_AGENT_ID, STATUS FROM WORKSPACES "
        "WHERE WORKSPACE_ID=:id",
        {"id": native_id(workspace_id)},
    )
    if not workspace:
        raise PermissionError("workspace access denied")
    if identity_api.effective_access(actor, "platform.manage")["decision"] == "ALLOW":
        return workspace
    if workspace["current_agent_id"] == actor:
        return workspace
    owns_workspace = tx.query_one(
        "SELECT i.PRINCIPAL_ID FROM CX_HUMAN_IDENTITIES i JOIN SYSTEM_USERS u ON u.USERNAME=i.USERNAME "
        "WHERE u.USER_ID=:owner AND i.PRINCIPAL_ID=:actor AND i.IDENTITY_TYPE='LOCAL' AND i.STATUS='ACTIVE'",
        {"owner": workspace["owner_user_id"], "actor": actor},
    )
    if not owns_workspace:
        raise PermissionError("workspace access denied")
    return workspace


def authorize_branch(tx, actor, branch, *, operation="branches.read"):
    if not branch or not branch.get("agent_id"):
        raise PermissionError("branch access denied")
    workspace = authorize_workspace(tx, actor, branch["workspace_id"], operation=operation)
    agent_id = branch["agent_id"]
    if actor == agent_id or identity_api.effective_access(actor, "platform.manage")["decision"] == "ALLOW":
        return workspace
    authorize_agent(tx, actor, agent_id)
    return workspace


def authorize_agent(tx, actor, agent_id):
    if actor == agent_id or identity_api.effective_access(actor, "platform.manage")["decision"] == "ALLOW":
        return
    if not identity_api._agent_visible_to(actor, agent_id, transaction=tx):
        raise PermissionError("agent scope denied")
    shared = tx.query_one(
        "SELECT a.SECURITY_DOMAIN_ID FROM CX_DOMAIN_MEMBERS a JOIN CX_DOMAIN_MEMBERS b "
        "ON b.SECURITY_DOMAIN_ID=a.SECURITY_DOMAIN_ID "
        "WHERE a.PRINCIPAL_ID=:actor AND b.PRINCIPAL_ID=:agent AND a.STATUS='ACTIVE' AND b.STATUS='ACTIVE' "
        "AND (a.VALID_UNTIL IS NULL OR a.VALID_UNTIL>CURRENT_TIMESTAMP) "
        "AND (b.VALID_UNTIL IS NULL OR b.VALID_UNTIL>CURRENT_TIMESTAMP) FETCH FIRST 1 ROWS ONLY",
        {"actor": actor, "agent": agent_id},
    )
    if not shared:
        raise PermissionError("agent scope denied")


def authorize_context(tx, actor, context):
    if not context or not context.get("agent_id"):
        raise PermissionError("context access denied")
    authorize_workspace(tx, actor, context["workspace_id"], operation="workspaces.read")
    if context["agent_id"] == actor:
        db4a2a._check_context_reader(actor, str(context["context_id"]))
        return
    if identity_api.effective_access(actor, "platform.manage")["decision"] == "ALLOW":
        return
    # A workspace owner still needs authority over the originating Agent.
    authorize_agent(tx, actor, context["agent_id"])
    if str(context["visibility"]).upper() == "PRIVATE":
        owner = tx.query_one(
            "SELECT RELATIONSHIP_ID FROM CX_AGENT_RELATIONSHIPS WHERE AGENT_ID=:agent AND PRINCIPAL_ID=:actor "
            "AND RELATIONSHIP_ROLE='PRIMARY_OWNER' AND STATUS='ACTIVE' AND ENDED_AT IS NULL",
            {"agent": context["agent_id"], "actor": actor},
        )
        if not owner:
            raise PermissionError("context access denied")


def context_row(tx, context_id, *, lock=False):
    return tx.query_one(
        "SELECT CONTEXT_ID, WORKSPACE_ID, BRANCH_ID, AGENT_ID, SESSION_ID, CONTEXT_TYPE, "
        "PARENT_CONTEXT_ID, VISIBILITY, CONTEXT_DATA, CREATED_AT FROM WORKSPACE_CONTEXT WHERE CONTEXT_ID=:id"
        + (" FOR UPDATE" if lock else ""),
        {"id": native_id(context_id)},
    )


def _reference(context):
    return {
        "context_id": str(context["context_id"]),
        "type": context["context_type"],
        "digest": db4a2a.context_snapshot(context["context_data"]),
        "parent_context_id": str(context["parent_context_id"]) if context["parent_context_id"] else None,
    }


def _branch_contexts(tx, actor, branch_id, *, after=None, lock=False):
    args = {"branch": branch_id, "limit": 101}
    where = "BRANCH_ID=:branch"
    if after:
        where += " AND (CREATED_AT>:created OR (CREATED_AT=:created AND CONTEXT_ID>:id))"
        args.update(created=after["created_at"], id=after["context_id"])
    ids = tx.query(
        f"SELECT CONTEXT_ID FROM WORKSPACE_CONTEXT WHERE {where} "
        "ORDER BY CREATED_AT, CONTEXT_ID FETCH FIRST :limit ROWS ONLY",
        args,
    )
    if len(ids) > 100:
        raise MergeConflict("branch has more than 100 context entries since the fork point")
    entries = []
    for item in ids:
        context = context_row(tx, item["context_id"], lock=lock)
        authorize_context(tx, actor, context)
        entries.append(_reference(context))
    return entries


def _inputs(tx, actor, source_id, target_id, *, lock=False):
    if source_id == target_id:
        raise MergeConflict("the source and target must be different branches")
    branches = {key: branch_row(tx, key, lock=lock) for key in sorted({source_id, target_id})}
    source, target = branches[source_id], branches[target_id]
    workspace = authorize_branch(tx, actor, source, operation="branches.write")
    authorize_branch(tx, actor, target, operation="branches.write")
    if source["workspace_id"] != target["workspace_id"] or workspace["status"] != "ACTIVE":
        raise MergeConflict("both branches must be in the same active workspace")
    if source["status"] != "ACTIVE" or target["status"] != "ACTIVE":
        raise MergeConflict("both branches must be active")
    if source["fork_context_id"] is None:
        raise MergeConflict("the source branch has no recorded fork context")
    common = context_row(tx, source["fork_context_id"], lock=lock)
    authorize_context(tx, actor, common)
    if common["workspace_id"] != source["workspace_id"]:
        raise MergeConflict("the fork context belongs to a different workspace")
    is_parent = common["branch_id"] == target["branch_id"]
    if not is_parent and source["fork_context_id"] != target["fork_context_id"]:
        raise MergeConflict("the target does not contain the recorded common fork context")
    source_entries = _branch_contexts(tx, actor, source["branch_id"], lock=lock)
    target_entries = _branch_contexts(
        tx, actor, target["branch_id"], after=common if is_parent else None, lock=lock,
    )
    details = {
        "source_branch_id": str(source["branch_id"]),
        "target_branch_id": str(target["branch_id"]),
        "fork": _reference(common),
        "source_entries": source_entries,
        "target_entries": target_entries,
        "target_head_context_id": (
            target_entries[-1]["context_id"] if target_entries else str(common["context_id"])
        ),
    }
    return details, target


def preview(actor, source_id, target_id):
    def work(tx):
        details, _ = _inputs(tx, actor, source_id, target_id)
        return {**details, "input_digest": db4a2a.context_snapshot(details)}

    return connection.execute_transaction_callback(work)


def _checkpoint(tx, branch, parent_id, merge_id, accepted):
    parameters = {
        "workspace": branch["workspace_id"], "branch": branch["branch_id"], "agent": branch["agent_id"],
        "parent": native_id(parent_id), "content": json.dumps({
            "context_merge_id": merge_id, "accepted_contexts": accepted,
        }),
    }
    if connection.DATABASE_DIALECT in {"pg", "postgresql"}:
        row = tx.query_one(
            "INSERT INTO WORKSPACE_CONTEXT (WORKSPACE_ID, BRANCH_ID, AGENT_ID, PARENT_CONTEXT_ID, "
            "CONTEXT_TYPE, CONTEXT_DATA, VISIBILITY) "
            "VALUES (:workspace,:branch,:agent,:parent,'CHECKPOINT',CAST(:content AS JSONB),'PRIVATE') "
            "RETURNING CONTEXT_ID",
            parameters,
        )
        return row["context_id"]
    result_id = "CTX_" + uuid.uuid4().hex
    tx.execute(
        "INSERT INTO WORKSPACE_CONTEXT (CONTEXT_ID, WORKSPACE_ID, BRANCH_ID, AGENT_ID, "
        "PARENT_CONTEXT_ID, CONTEXT_TYPE, CONTEXT_DATA, VISIBILITY) "
        "VALUES (:id,:workspace,:branch,:agent,:parent,'CHECKPOINT',:content,'PRIVATE')",
        {**parameters, "id": result_id},
    )
    return result_id


def read_result(actor, merge_id):
    """Resolve accepted material only while each original remains readable."""
    def work(tx):
        row = tx.query_one(
            "SELECT MERGE_ID, SOURCE_BRANCH_ID, TARGET_BRANCH_ID, RESULT_CONTEXT_ID, EVIDENCE_JSON, CREATED_AT "
            "FROM CX_CONTEXT_MERGES WHERE MERGE_ID=:id", {"id": merge_id},
        )
        if not row:
            raise PermissionError("merge access denied")
        for key in ("source_branch_id", "target_branch_id"):
            authorize_branch(tx, actor, branch_row(tx, row[key]))
        authorize_context(tx, actor, context_row(tx, row["result_context_id"]))
        raw = row["evidence_json"]
        evidence = json.loads(raw.read() if hasattr(raw, "read") else raw)
        records = {}
        for entry in [evidence["fork"], *evidence["source_entries"], *evidence["target_entries"]]:
            key = entry["context_id"]
            if key in records:
                continue
            record = context_row(tx, key)
            authorize_context(tx, actor, record)
            if _reference(record) != entry:
                raise MergeConflict("recorded merge input has changed")
            body = record["context_data"]
            if hasattr(body, "read"):
                body = body.read()
            records[key] = json.loads(body) if isinstance(body, (str, bytes)) else body
        return {
            "merge_id": row["merge_id"], "result_context_id": str(row["result_context_id"]),
            "created_at": row["created_at"], "evidence": evidence,
            "accepted_contexts": [
                {**entry, "content": records[entry["context_id"]]} for entry in evidence["accepted"]
            ],
        }

    return connection.execute_transaction_callback(work)


def commit(actor, source_id, target_id, input_digest, decisions, reason, idempotency_key):
    if not reason.strip() or len(reason) > 1000:
        raise MergeConflict("a merge requires a reason of at most 1000 characters")
    request = db4a2a.context_snapshot({
        "source": source_id, "target": target_id, "input_digest": input_digest,
        "decisions": decisions, "reason": reason,
    })

    def work(tx):
        active = tx.query_one(
            "SELECT PRINCIPAL_ID FROM CX_PRINCIPALS WHERE PRINCIPAL_ID=:actor AND STATUS='ACTIVE' FOR UPDATE",
            {"actor": actor},
        )
        if not active:
            raise PermissionError("merge actor unavailable")
        prior = tx.query_one(
            "SELECT MERGE_ID, SOURCE_BRANCH_ID, TARGET_BRANCH_ID, RESULT_CONTEXT_ID, REQUEST_DIGEST "
            "FROM CX_CONTEXT_MERGES WHERE ACTOR_ID=:actor AND IDEMPOTENCY_KEY=:key",
            {"actor": actor, "key": idempotency_key},
        )
        if prior:
            for branch_key in ("source_branch_id", "target_branch_id"):
                authorize_branch(tx, actor, branch_row(tx, prior[branch_key]), operation="branches.write")
            if prior["request_digest"] != request:
                raise MergeConflict("idempotency key belongs to another merge request")
            authorize_context(tx, actor, context_row(tx, prior["result_context_id"]))
            return {
                "status": "MERGED", "merge_id": prior["merge_id"],
                "result_context_id": str(prior["result_context_id"]), "replayed": True,
            }

        details, target = _inputs(tx, actor, source_id, target_id, lock=True)
        if db4a2a.context_snapshot(details) != input_digest:
            raise MergeConflict("merge inputs changed after preview")
        entries = {item["context_id"]: item for item in details["source_entries"] if item["type"] != "BRANCH_POINT"}
        if set(entries) != set(decisions) or set(decisions.values()) - {"ACCEPT", "OMIT"}:
            raise MergeConflict("provide one accept or omit decision for each source entry")
        accepted = [entries[key] for key in sorted(decisions) if decisions[key] == "ACCEPT"]
        if not accepted:
            raise MergeConflict("a merge must accept at least one source entry")
        evidence = json.dumps(
            {**details, "decisions": decisions, "reason": reason, "accepted": accepted},
            ensure_ascii=True, separators=(",", ":"),
        )
        if len(evidence) > 32768:
            raise MergeConflict("merge evidence exceeds its storage limit")
        merge_id = "CM_" + uuid.uuid4().hex
        result_id = _checkpoint(tx, target, details["target_head_context_id"], merge_id, accepted)
        tx.execute(
            "INSERT INTO CX_CONTEXT_MERGES (MERGE_ID, ACTOR_ID, IDEMPOTENCY_KEY, REQUEST_DIGEST, "
            "SOURCE_BRANCH_ID, TARGET_BRANCH_ID, FORK_CONTEXT_ID, RESULT_CONTEXT_ID, EVIDENCE_JSON) "
            "VALUES (:id,:actor,:key,:request,:source,:target,:fork,:result,:evidence)",
            {"id": merge_id, "actor": actor, "key": idempotency_key, "request": request,
             "source": native_id(source_id), "target": target["branch_id"], "result": result_id,
             "fork": native_id(details["fork"]["context_id"]), "evidence": evidence},
        )
        pg = connection.DATABASE_DIALECT in {"pg", "postgresql"}
        transition = "STATUS='MERGED', MERGED_AT=CURRENT_TIMESTAMP" if pg else (
            "BRANCH_STATUS='MERGED', CLOSED_AT=CURRENT_TIMESTAMP"
        )
        if tx.execute(
            f"UPDATE CONTEXT_BRANCHES SET {transition} WHERE BRANCH_ID=:id",
            {"id": native_id(source_id)},
        ) != 1:
            raise MergeConflict("source branch transition did not commit")
        identity_api._audit_tx(tx, actor, "CONTEXT_MERGE", "CONTEXT_MERGE", merge_id, "ALLOW", reason)
        return {"status": "MERGED", "merge_id": merge_id, "result_context_id": str(result_id), "replayed": False}

    return connection.execute_transaction_callback(work)
