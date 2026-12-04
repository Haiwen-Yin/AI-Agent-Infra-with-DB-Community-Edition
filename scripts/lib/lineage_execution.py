"""Execution evidence exposed by the task property graph."""

from dataclasses import dataclass

from . import (
    connection, context_merge, effective_capabilities, governed_model_turns, identity_api,
    model_usage_api, processing_recovery, task_origins,
)


@dataclass(frozen=True)
class Evidence:
    table: str
    key: str
    fields: str
    label: str
    status: str = "status"
    native_key: bool = False


EVIDENCE = {
    "STEP": Evidence("TASK_STEPS", "STEP_ID", "PLAN_ID,DESCRIPTION,STATUS", "description", native_key=True),
    "TOOL_CALL": Evidence("TASK_TOOL_CALLS", "CALL_ID", "PLAN_ID,STEP_ID,TOOL_NAME,STATUS,DURATION_MS,CREATED_AT",
                          "tool_name", native_key=True),
    "CONTINUITY": Evidence("CX_TASK_CONTINUITY_LINKS", "CONTINUITY_ID",
                           "CANONICAL_TASK_ID,ACTOR_ID,SECURITY_DOMAIN_ID,LINK_KIND,LINK_ID,STATUS,CREATED_AT",
                           "link_kind"),
    "ATTEMPT": Evidence("CX_TASK_CONTINUITY_ATTEMPTS", "ATTEMPT_ID", "CONTINUITY_ID,STATUS,STARTED_AT",
                        "attempt_id"),
    "GRAPH_RUN": Evidence("GRAPH_RUNS", "RUN_ID", "ACTOR_ID,GRAPH_VERSION_ID,STATUS,CURRENT_CHECKPOINT_ID,CREATED_AT",
                          "run_id"),
    "CHECKPOINT": Evidence("GRAPH_CHECKPOINTS", "CHECKPOINT_ID", "RUN_ID,STATE_HASH,CREATED_AT", "checkpoint_id"),
    "RECOVERY_BLOCK": Evidence("CX_PROCESSING_BLOCKS", "BLOCK_ID",
                               "CONTINUITY_ID,ATTEMPT_ID,REASON_CODE,CATEGORY,STATUS,CREATED_AT", "reason_code"),
    "RECOVERY": Evidence("CX_PROCESSING_RECOVERIES", "RECOVERY_ID",
                         "BLOCK_ID,ORIGINAL_ATTEMPT_ID,SUCCESSOR_CONTINUITY_ID,CREATED_AT", "recovery_id"),
    "PROCESSING_RESOLUTION": Evidence("CX_PROCESSING_RESOLUTIONS", "RESOLUTION_ID",
                                      "BLOCK_ID,ATTEMPT_ID,EVIDENCE_KIND,EVIDENCE_DIGEST,OUTCOME,CREATED_AT",
                                      "evidence_kind", "outcome"),
    "MODEL_REQUEST": Evidence("CX_MODEL_REQUESTS", "REQUEST_ID",
                              "ACTOR_PRINCIPAL_ID,AGENT_ID,PROFILE_ID,MODEL_ID,STATUS,CREATED_AT", "model_id"),
    "MODEL_PROFILE": Evidence("CX_LLM_PROVIDER_PROFILES", "PROFILE_ID", "PROFILE_KEY,VERSION,STATUS", "profile_key"),
    "MODEL_TOOL_TURN": Evidence("CX_MODEL_TOOL_TURNS", "TURN_ID", "PRINCIPAL_ID,SECURITY_DOMAIN_ID,TASK_ID,STATUS,CREATED_AT",
                                "turn_id"),
    "ACTION_CARD": Evidence("CX_ACTION_CARDS", "ACTION_ID", "CHANNEL_ID,ACTION_TYPE,VERSION,STATUS,CREATED_AT",
                            "action_type"),
    "SDD_CHANGE": Evidence("CX_SDD_CHANGES", "CHANGE_ID", "TITLE,SECURITY_DOMAIN_ID,CURRENT_REVISION_ID,STATUS,CREATED_AT",
                           "title"),
    "SDD_REVISION": Evidence("CX_SDD_REVISIONS", "REVISION_ID",
                             "CHANGE_ID,REVISION_NO,REVISION_STATE,CONTENT_DIGEST,BASELINE_OF_REVISION_ID,CREATED_AT",
                             "revision_id", "revision_state"),
    "SDD_TASK": Evidence("CX_SDD_TASKS", "TASK_ID", "REVISION_ID,TITLE,STATUS,CREATED_AT", "title"),
    "SDD_CLAUSE": Evidence("CX_SDD_CLAUSES", "CLAUSE_ID", "REVISION_ID,TITLE,CLAUSE_KIND,STATUS,CREATED_AT", "title"),
    "SDD_RUN": Evidence("CX_SDD_RUNS", "RUN_ID", "REVISION_ID,CONTEXT_DIGEST,STATUS,CREATED_AT", "run_id"),
    "SDD_ARTIFACT": Evidence("CX_SDD_ARTIFACTS", "ARTIFACT_ID", "RUN_ID,TASK_ID,ARTIFACT_KIND,CONTENT_DIGEST,STATUS,CREATED_AT",
                             "artifact_kind"),
    "SDD_EVIDENCE": Evidence("CX_SDD_EVIDENCE", "EVIDENCE_ID",
                             "REVISION_ID,TASK_ID,CRITERION_CLAUSE_ID,EVIDENCE_TYPE,ARTIFACT_DIGEST,INDEPENDENT_FLAG,STATUS,CREATED_AT",
                             "evidence_type"),
    "SDD_GATE": Evidence("CX_SDD_GATES", "GATE_ID", "RUN_ID,GATE_KIND,DECISION,STATUS,CREATED_AT", "gate_kind"),
}


def _get(tx, kind, identifier):
    schema = EVIDENCE[kind]
    key = context_merge.native_id(identifier) if schema.native_key else identifier
    fields = schema.fields
    if kind == "STEP" and connection.DATABASE_DIALECT in {"postgresql", "pg"}:
        fields += ",CREATED_AT"
    row = tx.query_one(
        f"SELECT {schema.key}, {fields} FROM {schema.table} WHERE {schema.key}=:id",
        {"id": key},
    )
    if not row:
        raise PermissionError("execution evidence unavailable")
    return row


def _sdd_change(tx, kind, row):
    if kind == "SDD_CHANGE":
        return row
    if kind == "SDD_REVISION":
        return _get(tx, "SDD_CHANGE", row["change_id"])
    if kind == "SDD_GATE":
        return _sdd_change(tx, "SDD_RUN", _get(tx, "SDD_RUN", row["run_id"]))
    if kind == "SDD_ARTIFACT":
        if row["run_id"]:
            return _sdd_change(tx, "SDD_RUN", _get(tx, "SDD_RUN", row["run_id"]))
        if row["task_id"]:
            return _sdd_change(tx, "SDD_TASK", _get(tx, "SDD_TASK", row["task_id"]))
        raise PermissionError("unbound SDD artifact")
    return _sdd_change(tx, "SDD_REVISION", _get(tx, "SDD_REVISION", row["revision_id"]))


def read(tx, actor, kind, identifier, *, read_task):
    row = _get(tx, kind, identifier)
    recovery_kinds = {"RECOVERY_BLOCK", "RECOVERY", "PROCESSING_RESOLUTION"}
    restricted = {"STEP", "TOOL_CALL", "CONTINUITY", "ATTEMPT"} | recovery_kinds
    if kind in restricted:
        target = row
        if kind in {"RECOVERY", "PROCESSING_RESOLUTION"}:
            target = _get(tx, "RECOVERY_BLOCK", row["block_id"])
        if "continuity_id" in target and kind != "CONTINUITY":
            target = _get(tx, "CONTINUITY", target["continuity_id"])
        if "canonical_task_id" in target:
            if not task_origins._domain_member(tx, actor, target["security_domain_id"]):
                raise PermissionError("execution evidence outside current security domain")
            if not target["canonical_task_id"]:
                raise PermissionError("execution evidence has no canonical task")
            read_task(tx, actor, str(target["canonical_task_id"]))
        else:
            read_task(tx, actor, str(target["plan_id"]))
        if kind in recovery_kinds:
            block = tx.query_one(
                "SELECT * FROM CX_PROCESSING_BLOCKS WHERE BLOCK_ID=:id",
                {"id": identifier if kind == "RECOVERY_BLOCK" else row["block_id"]},
            )
            if not block:
                raise PermissionError("processing evidence unavailable")
            processing_recovery._authorize(tx, actor, processing_recovery._target(block), "READ", None)
    elif kind in {"GRAPH_RUN", "CHECKPOINT"}:
        effective_capabilities.require(actor, graph="graph_inspection")
        run = row if kind == "GRAPH_RUN" else _get(tx, "GRAPH_RUN", row["run_id"])
        access = effective_capabilities.authorize(actor)
        if run["actor_id"] != actor and "ALL" not in access.get("scopes", []):
            raise PermissionError("Graph Run is outside current scope")
    elif kind == "MODEL_REQUEST":
        access = model_usage_api._scope(actor)
        if "ALL" not in access.get("scopes", []) and row["actor_principal_id"] != actor:
            context_merge.authorize_agent(tx, actor, row["agent_id"])
        usage = tx.query_one(
            "SELECT PROMPT_TOKENS,COMPLETION_TOKENS,TOTAL_TOKENS,LATENCY_MS,COST,CURRENCY,USAGE_PROVENANCE "
            "FROM CX_MODEL_USAGE WHERE REQUEST_ID=:id", {"id": identifier},
        )
        if usage:
            row.update(usage)
    elif kind == "MODEL_PROFILE":
        identity_api._require(actor, "platform.manage")
    elif kind == "MODEL_TOOL_TURN":
        root = governed_model_turns._root(tx, identifier, observer=actor)
        governed_model_turns._authorize_read(tx, actor, root)
        read_task(tx, actor, str(row["task_id"]))
    elif kind == "ACTION_CARD":
        identity_api._assert_channel_member(actor, row["channel_id"], transaction=tx)
    elif kind.startswith("SDD_"):
        access = identity_api.effective_access(actor, "platform.manage")
        if access["decision"] != "ALLOW" or "SYSTEM_ADMIN" not in access["roles"]:
            raise PermissionError("SDD administrator access required")
        domain = _sdd_change(tx, kind, row).get("security_domain_id")
        if domain and not task_origins._domain_member(tx, actor, domain):
            raise PermissionError("SDD evidence outside current security domain")
    schema = EVIDENCE[kind]
    details = {field: row[field] for field in (
        "duration_ms", "total_tokens", "usage_provenance", "cost", "currency", "latency_ms", "version",
        "revision_no", "content_digest", "artifact_digest", "independent_flag", "decision", "category",
        "evidence_kind", "evidence_digest",
    ) if field in row}
    return row, {
        "label": row[schema.label], "status": row.get(schema.status),
        "created_at": row.get("created_at") or row.get("started_at"), **details,
    }


def relation_pages(tx, sql, params, page_size):
    """Scan ordered candidates lazily so unreadable rows do not consume a node slot."""
    offset = 0
    while True:
        rows = tx.query(sql + " OFFSET :off ROWS FETCH NEXT :lim ROWS ONLY",
                        {**params, "off": offset, "lim": page_size})
        yield from rows
        if len(rows) < page_size:
            return
        offset += page_size


def related_rows(tx, kind, field, value, limit):
    schema = EVIDENCE[kind]
    sql = f"SELECT {schema.key} FROM {schema.table} WHERE {field}=:id ORDER BY {schema.key}"
    for row in relation_pages(tx, sql, {"id": value}, limit):
        yield row[schema.key.lower()]


def relations(tx, kind, key, row, limit):
    """Yield exact stored adjacency. Each destination is authorized by the caller."""
    if kind == "STEP":
        yield "TASK", row["plan_id"], "HAS_STEP", True
        for call in related_rows(tx, "TOOL_CALL", "STEP_ID", row["step_id"], limit):
            yield "TOOL_CALL", call, "CALLED_TOOL", False
    elif kind == "TOOL_CALL":
        yield "TASK", row["plan_id"], "CALLED_TOOL", True
        yield "STEP", row["step_id"], "CALLED_TOOL", True
    elif kind == "CONTINUITY":
        yield "TASK", row["canonical_task_id"], "HAS_EXECUTION_LINK", True
        destination = {"DB4A2A": "DB4A2A", "GRAPH": "GRAPH_RUN"}.get(row["link_kind"])
        if destination:
            yield destination, row["link_id"], "EXECUTION_RECORD", False
        for attempt in related_rows(tx, "ATTEMPT", "CONTINUITY_ID", key, limit):
            yield "ATTEMPT", attempt, "ATTEMPTED", False
        for block in related_rows(tx, "RECOVERY_BLOCK", "CONTINUITY_ID", key, limit):
            yield "RECOVERY_BLOCK", block, "REPORTED_BLOCK", False
    elif kind == "ATTEMPT":
        yield "CONTINUITY", row["continuity_id"], "ATTEMPTED", True
        for block in related_rows(tx, "RECOVERY_BLOCK", "ATTEMPT_ID", key, limit):
            yield "RECOVERY_BLOCK", block, "REPORTED_BLOCK", False
        stages = tx.query(
            "SELECT MODEL_REQUEST_ID FROM CX_MODEL_TOOL_STAGES WHERE ATTEMPT_ID=:id AND MODEL_REQUEST_ID IS NOT NULL",
            {"id": key},
        )
        for stage in stages:
            yield "MODEL_REQUEST", stage["model_request_id"], "CALLED_MODEL", False
    elif kind == "GRAPH_RUN":
        yield "CHECKPOINT", row["current_checkpoint_id"], "CURRENT_CHECKPOINT", False
    elif kind == "CHECKPOINT":
        yield "GRAPH_RUN", row["run_id"], "HAS_CHECKPOINT", True
    elif kind == "RECOVERY_BLOCK":
        yield "ATTEMPT", row["attempt_id"], "REPORTED_BLOCK", True
        for recovery in related_rows(tx, "RECOVERY", "BLOCK_ID", key, limit):
            yield "RECOVERY", recovery, "RECOVERY_DECISION", False
        for resolution in related_rows(tx, "PROCESSING_RESOLUTION", "BLOCK_ID", key, limit):
            yield "PROCESSING_RESOLUTION", resolution, "RECONCILED_BY", False
    elif kind == "RECOVERY":
        yield "RECOVERY_BLOCK", row["block_id"], "RECOVERY_DECISION", True
        yield "CONTINUITY", row["successor_continuity_id"], "CONTINUED_AS", False
    elif kind == "PROCESSING_RESOLUTION":
        yield "RECOVERY_BLOCK", row["block_id"], "RECONCILED_BY", True
        yield "ATTEMPT", row["attempt_id"], "OBSERVES_ATTEMPT", False
    elif kind == "MODEL_REQUEST":
        yield "AGENT", row["agent_id"], "CALLED_MODEL", True
        yield "MODEL_PROFILE", row["profile_id"], "USED_PROFILE", False
    elif kind == "MODEL_PROFILE":
        agents = relation_pages(tx,
            "SELECT AGENT_ID FROM CX_NATIVE_AGENTS WHERE LLM_PROFILE_ID=:id "
            "ORDER BY AGENT_ID", {"id": key}, limit,
        )
        for agent in agents:
            yield "AGENT", agent["agent_id"], "CONFIGURED_PROFILE", True
        for request in related_rows(tx, "MODEL_REQUEST", "PROFILE_ID", key, limit):
            yield "MODEL_REQUEST", request, "USED_PROFILE", True
    elif kind == "MODEL_TOOL_TURN":
        yield "TASK", row["task_id"], "HAS_GOVERNED_TURN", True
        call = tx.query_one("SELECT ACTION_ID FROM CX_MODEL_TOOL_CALLS WHERE TURN_ID=:id", {"id": key})
        if call:
            yield "ACTION_CARD", call["action_id"], "REQUIRES_DECISION", False
        stages = tx.query(
            "SELECT CONTINUITY_ID,MODEL_REQUEST_ID FROM CX_MODEL_TOOL_STAGES WHERE TURN_ID=:id ORDER BY PHASE",
            {"id": key},
        )
        for stage in stages:
            yield "CONTINUITY", stage["continuity_id"], "HAS_EXECUTION_LINK", False
            yield "MODEL_REQUEST", stage["model_request_id"], "CALLED_MODEL", False
    elif kind == "ACTION_CARD":
        calls = relation_pages(tx,
            "SELECT TURN_ID FROM CX_MODEL_TOOL_CALLS WHERE ACTION_ID=:id ORDER BY TURN_ID",
            {"id": key}, limit,
        )
        for call in calls:
            yield "MODEL_TOOL_TURN", call["turn_id"], "REQUIRES_DECISION", True
    elif kind == "SDD_CHANGE":
        yield "SDD_REVISION", row["current_revision_id"], "CURRENT_REVISION", False
    elif kind == "SDD_REVISION":
        yield "SDD_CHANGE", row["change_id"], "HAS_REVISION", True
        yield "SDD_REVISION", row["baseline_of_revision_id"], "DERIVED_FROM", False
        for child in ("SDD_TASK", "SDD_CLAUSE", "SDD_RUN", "SDD_EVIDENCE"):
            for identifier in related_rows(tx, child, "REVISION_ID", key, limit):
                yield child, identifier, "BASED_ON", True
    elif kind == "SDD_ARTIFACT":
        yield "SDD_TASK", row["task_id"], "PRODUCED", True
        yield "SDD_RUN", row["run_id"], "PRODUCED", True
    elif kind == "SDD_EVIDENCE":
        yield "SDD_REVISION", row["revision_id"], "BASED_ON", False
        yield "SDD_TASK", row["task_id"], "VERIFIES", False
        yield "SDD_CLAUSE", row["criterion_clause_id"], "VERIFIES", False
    elif kind == "SDD_GATE":
        yield "SDD_RUN", row["run_id"], "HAS_GATE", True
    elif kind in {"SDD_TASK", "SDD_CLAUSE", "SDD_RUN"}:
        yield "SDD_REVISION", row["revision_id"], "BASED_ON", False
        if kind in {"SDD_TASK", "SDD_RUN"}:
            for artifact in related_rows(tx, "SDD_ARTIFACT", EVIDENCE[kind].key, key, limit):
                yield "SDD_ARTIFACT", artifact, "PRODUCED", False
        if kind in {"SDD_TASK", "SDD_CLAUSE"}:
            field = "TASK_ID" if kind == "SDD_TASK" else "CRITERION_CLAUSE_ID"
            for evidence in related_rows(tx, "SDD_EVIDENCE", field, key, limit):
                yield "SDD_EVIDENCE", evidence, "VERIFIES", True
        if kind == "SDD_RUN":
            for gate in related_rows(tx, "SDD_GATE", "RUN_ID", key, limit):
                yield "SDD_GATE", gate, "HAS_GATE", False
