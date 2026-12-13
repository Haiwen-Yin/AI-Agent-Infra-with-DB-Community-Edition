"""Read recorded task stages through exact attempt and resource authorization."""
from . import connection, identity_api, lineage_api, lineage_execution
from .continuity_state import ContinuityError

MAX_STAGE_RECORDS = 25


def _page(tx, sql, params):
    rows = tx.query(sql + identity_api._limit_clause("record_limit"),
                    {**params, "record_limit": MAX_STAGE_RECORDS + 1})
    return rows[:MAX_STAGE_RECORDS], len(rows) > MAX_STAGE_RECORDS


def attempts(actor, plan_id, *, after=None, limit=20):
    if type(limit) is not int or not 1 <= limit <= 50:
        raise ValueError("Invalid attempt page size")

    def read(tx):
        task = lineage_api._read_task(tx, actor, plan_id)
        params = {"task": str(task["plan_id"]), "actor": actor, "record_limit": limit + 1}
        lower = ""
        if after is not None:
            params["after"] = after
            lower = " AND a.ATTEMPT_ID>:after"
        rows = tx.query(
            "SELECT a.ATTEMPT_ID,a.ATTEMPT_NO,a.STATUS,a.STARTED_AT,a.COMPLETED_AT,l.LINK_KIND "
            "FROM CX_TASK_CONTINUITY_ATTEMPTS a JOIN CX_TASK_CONTINUITY_LINKS l ON l.CONTINUITY_ID=a.CONTINUITY_ID "
            "WHERE l.CANONICAL_TASK_ID=:task AND EXISTS (SELECT 1 FROM CX_DOMAIN_MEMBERS m "
            "JOIN CX_SECURITY_DOMAINS d ON d.SECURITY_DOMAIN_ID=m.SECURITY_DOMAIN_ID "
            "JOIN CX_PRINCIPALS p ON p.PRINCIPAL_ID=m.PRINCIPAL_ID "
            "WHERE m.SECURITY_DOMAIN_ID=l.SECURITY_DOMAIN_ID AND m.PRINCIPAL_ID=:actor "
            "AND m.STATUS='ACTIVE' AND d.STATUS='ACTIVE' AND p.STATUS='ACTIVE' "
            "AND (m.VALID_UNTIL IS NULL OR m.VALID_UNTIL>CURRENT_TIMESTAMP))"
            + lower + " ORDER BY a.ATTEMPT_ID" + identity_api._limit_clause("record_limit"), params,
        )
        items = rows[:limit]
        return {"task_id": str(task["plan_id"]), "items": items,
                "next_cursor": items[-1]["attempt_id"] if len(rows) > limit else None}

    return connection.execute_transaction_callback(read)


def _stage(records, *, limited=False):
    return {"status": "OBSERVED" if records else "UNOBSERVED", "records": records,
            "limit_reached": limited}


def _native_stages(tx, actor, attempt_id):
    from . import context_selection, continuity_assembly, continuity_runtime, native_runtime

    prepared = tx.query_one(
        "SELECT n.EXECUTION_ID,b.ASSEMBLY_ID,b.AGENT_ID,b.REQUESTED_BY,b.SECURITY_DOMAIN_ID,"
        "u.USE_ID,u.STATUS AS INPUT_STATUS,u.ITEM_COUNT,u.CREATED_AT AS INPUT_STARTED_AT,"
        "u.COMPLETED_AT AS INPUT_COMPLETED_AT "
        "FROM CX_PROCESSING_NATIVE_ATTEMPTS n "
        "LEFT JOIN CX_RUNTIME_CONTEXT_BINDINGS b ON b.EXECUTION_ID=n.EXECUTION_ID "
        "LEFT JOIN CX_RUNTIME_CONTEXT_ATTEMPTS c ON c.EXECUTION_ID=n.EXECUTION_ID "
        "AND c.FENCING_TOKEN=n.NATIVE_FENCING_TOKEN "
        "LEFT JOIN CX_CONTEXT_INPUT_USES u ON u.USE_ID=c.USE_ID AND u.ASSEMBLY_ID=b.ASSEMBLY_ID "
        "WHERE n.TASK_ATTEMPT_ID=:attempt", {"attempt": attempt_id},
    )
    if not prepared:
        return {}
    result = {}
    if prepared.get("assembly_id"):
        agent = prepared["agent_id"]
        requester = prepared["requested_by"]
        domain = prepared["security_domain_id"]
        if actor not in {agent, requester}:
            return {}
        try:
            continuity_runtime._authority(tx, requester, agent, domain)
            context = continuity_runtime._requester_context(
                tx, requester, agent, domain, prepared["assembly_id"], historical=True,
            )
        except (PermissionError, ContinuityError):
            return {}
        representations = context.get("representations", [])
        if requester != agent:
            omitted = [item for item in representations if item["representation"] == "OMITTED"]
            visible = context_selection.metadata_many(tx, requester, domain,
                [{key: item[key] for key in ("family", "entity_id", "revision_id", "content_digest")}
                 for item in omitted], omit_denied=True) if omitted else []
            denied = {item["source_no"] for item, current in zip(omitted, visible) if current is None}
            representations = [item for item in representations if item["source_no"] not in denied]
        preparation = continuity_assembly.preparation_evidence(tx, agent, context["assembly_id"])
        result["assembly"] = _stage([{
            "assembly_id": context["assembly_id"],
            "representations": [
                {key: item.get(key) for key in ("family", "entity_id", "revision_id",
                 "representation", "selection_reason", "token_count", "byte_count")}
                for item in representations
            ],
            "budget": context.get("budget"),
            **({"preparation": {k: v for k, v in preparation.items() if k != "preparation_digest"}} if preparation else {}),
        }])
        retrieval = continuity_assembly.retrieval_evidence(tx, agent, context["assembly_id"])
        if retrieval:
            result["retrieval"] = _stage([retrieval])
    else:
        try:
            native_runtime.get_execution(actor, prepared["execution_id"], transaction=tx)
        except (PermissionError, ContinuityError):
            return {}
    if prepared.get("use_id"):
        result["input"] = _stage([{
            "receipt_id": prepared["use_id"], "status": prepared["input_status"],
            "item_count": prepared["item_count"], "started_at": prepared["input_started_at"],
            "completed_at": prepared["input_completed_at"],
        }])
    observations, limited = _page(
        tx, "SELECT a.ADMISSION_ID,a.STATUS AS ADMISSION_STATUS,t.ATTEMPT_ID AS MODEL_ATTEMPT_ID,"
        "t.DISPATCH_AT_MS,t.STATUS AS TRANSPORT_STATUS,o.REQUEST_COMPLETE,o.RESULT_STATE,"
        "o.FINISH_CODE,o.USAGE_PROVENANCE,o.QUEUE_MS,o.FIRST_CONTENT_MS,o.PROVIDER_MS,o.TOTAL_MS,"
        "o.PROMPT_TOKENS,o.COMPLETION_TOKENS,o.TOTAL_TOKENS,o.CACHED_TOKENS,o.CACHE_WRITE_TOKENS "
        "FROM CX_PROCESSING_NATIVE_CALLS n JOIN CX_MODEL_ADMISSIONS a ON a.SOURCE_ATTEMPT_ID=n.SOURCE_ATTEMPT_ID "
        "AND a.SOURCE_KIND=n.SOURCE_KIND AND a.SOURCE_ID=:execution "
        "LEFT JOIN CX_MODEL_CAP_ATTEMPTS t ON t.ADMISSION_ID=a.ADMISSION_ID "
        "LEFT JOIN CX_MODEL_RUNTIME_OBSERVATIONS o ON o.ADMISSION_ID=a.ADMISSION_ID AND o.ATTEMPT_ID=t.ATTEMPT_ID "
        "WHERE n.TASK_ATTEMPT_ID=:attempt ORDER BY n.PROVIDER_NO,a.ADMISSION_ID",
        {"attempt": attempt_id, "execution": prepared["execution_id"]},
    )
    result["transport"] = _stage(observations, limited=limited)
    return result


def _recovery_stage(tx, actor, attempt_id, after):
    params = {"attempt": attempt_id}
    boundary = ""
    if after:
        boundary = (
            " AND EXISTS (SELECT 1 FROM CX_PROCESSING_RECOVERIES anchor "
            "WHERE anchor.RECOVERY_ID=:after AND anchor.ORIGINAL_ATTEMPT_ID=:attempt "
            "AND (r.CREATED_AT>anchor.CREATED_AT OR "
            "(r.CREATED_AT=anchor.CREATED_AT AND r.RECOVERY_ID>anchor.RECOVERY_ID)))"
        )
        params["after"] = after
    candidates = lineage_execution.relation_pages(
        tx,
        "SELECT r.RECOVERY_ID,r.BLOCK_ID,r.CREATED_AT,s.STATUS FROM CX_PROCESSING_RECOVERIES r "
        "JOIN CX_PROCESSING_RECOVERY_STATES s ON s.RECOVERY_ID=r.RECOVERY_ID "
        "JOIN CX_PROCESSING_BLOCKS b ON b.BLOCK_ID=r.BLOCK_ID AND b.ATTEMPT_ID=:attempt "
        "WHERE r.ORIGINAL_ATTEMPT_ID=:attempt" + boundary + " ORDER BY r.CREATED_AT,r.RECOVERY_ID",
        params, MAX_STAGE_RECORDS + 1,
    )
    visible = []
    for row in candidates:
        try:
            lineage_execution.read(tx, actor, "RECOVERY_BLOCK", row["block_id"],
                                   read_task=lineage_api._read_task)
        except (PermissionError, ContinuityError):
            continue
        if len(visible) == MAX_STAGE_RECORDS:
            return dict(_stage(visible, limited=True), next_cursor=visible[-1]["recovery_id"])
        visible.append(row)
    return dict(_stage(visible), next_cursor=None)


def read_timeline(actor, plan_id, attempt_id, *, recovery_after=None):
    def read(tx):
        task = lineage_api._read_task(tx, actor, plan_id)
        attempt, _ = lineage_execution.read(tx, actor, "ATTEMPT", attempt_id, read_task=lineage_api._read_task)
        observed = tx.query_one(
            "SELECT a.STATUS,a.STARTED_AT,a.COMPLETED_AT,l.LINK_KIND FROM CX_TASK_CONTINUITY_ATTEMPTS a "
            "JOIN CX_TASK_CONTINUITY_LINKS l ON l.CONTINUITY_ID=a.CONTINUITY_ID "
            "WHERE l.CANONICAL_TASK_ID=:task AND a.ATTEMPT_ID=:attempt",
            {"task": str(task["plan_id"]), "attempt": attempt["attempt_id"]},
        )
        if not observed:
            raise PermissionError("Attempt is outside the selected task")
        stages = dict.fromkeys(("retrieval", "assembly", "input", "transport", "outcome", "recovery"))
        blocks, blocks_limited = _page(tx,
            "SELECT BLOCK_ID,REASON_CODE,CATEGORY,RETRIEVAL_PATH,MATCH_STATE,CREATED_AT "
            "FROM CX_PROCESSING_BLOCKS WHERE ATTEMPT_ID=:attempt ORDER BY CREATED_AT,BLOCK_ID",
            {"attempt": attempt_id},
        )
        allowed = set()
        retrieval = []
        for block in blocks:
            try:
                lineage_execution.read(tx, actor, "RECOVERY_BLOCK", block["block_id"],
                                       read_task=lineage_api._read_task)
            except (PermissionError, ContinuityError):
                continue
            allowed.add(block["block_id"])
            if block["retrieval_path"] != "NOT_APPLICABLE":
                retrieval.append(block)
        stages["retrieval"] = _stage(retrieval, limited=blocks_limited and bool(allowed))
        stages["recovery"] = _recovery_stage(tx, actor, attempt_id, recovery_after)
        if observed["link_kind"] == "RUNTIME":
            native = _native_stages(tx, actor, attempt_id)
            if "retrieval" in native:
                retrieval[:0] = native.pop("retrieval")["records"]
                stages["retrieval"] = _stage(retrieval, limited=blocks_limited and bool(allowed))
            stages.update(native)
        stages["outcome"] = _stage([observed])
        return {"task_id": str(task["plan_id"]), "attempt_id": attempt_id,
                "stages": {name: stage if stage is not None else _stage([]) for name, stage in stages.items()}}

    return connection.execute_transaction_callback(read)
