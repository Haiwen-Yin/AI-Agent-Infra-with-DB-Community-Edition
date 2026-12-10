"""AI Agent Infra v5.0.7 - Context Branching API

Context branch lifecycle management: fork, merge, abandon, pause, resume,
branch comparison, conflict detection, and lesson extraction from abandoned branches.
"""

import json
import logging
import uuid
from typing import Any, Dict, List, Optional

from .connection import (
    DATABASE_DIALECT, execute, execute_insert_returning_id, execute_query,
    execute_query_one, execute_transaction_callback, get_connection,
)

try:
    import oracledb
except ImportError:
    oracledb = None

logger = logging.getLogger(__name__)

_JSON_COLUMNS = {"context_data", "metadata", "conflicts"}


def _row_to_dict(row: Any) -> Dict[str, Any]:
    if row is None:
        return {}
    result = dict(row)
    for key in result:
        if key.lower() in _JSON_COLUMNS and isinstance(result[key], str):
            try:
                result[key] = json.loads(result[key])
            except (json.JSONDecodeError, TypeError):
                pass
    return result


def fork_branch(
    workspace_id: str,
    fork_context_id: str,
    branch_name: str,
    branch_type: str,
    agent_id: str,
    source_agent_id: Optional[str] = None,
    purpose: Optional[str] = None,
    fork_session_id: Optional[str] = None,
) -> str:
    # HTML forms encode an omitted optional context as an empty string.
    # PostgreSQL's numeric reference rejects it; all adapters should receive
    # the same absent value without changing a nonempty reference.
    if isinstance(fork_context_id, str) and not fork_context_id.strip():
        fork_context_id = None
    if DATABASE_DIALECT == "oracle" and oracledb is not None:
        try:
            with get_connection() as conn:
                cur = conn.cursor()
                cur.execute("""
                    BEGIN
                        :result := BRANCH_MANAGER.fork_branch(
                            :vwid, :vfcid, :vbname, :vbtype, :vaid,
                            :vsaid, :vpurpose, :vfsid
                        );
                    END;
                """, {
                    "vwid": workspace_id,
                    "vfcid": fork_context_id,
                    "vbname": branch_name,
                    "vbtype": branch_type,
                    "vaid": agent_id,
                    "vsaid": source_agent_id,
                    "vpurpose": purpose,
                    "vfsid": fork_session_id,
                    "result": cur.var(str),
                })
                result = cur.bindvars["result"].getvalue()
                conn.commit()
                return result
        except Exception as e:
            logger.debug(f"fork_branch PL/SQL call failed, falling back: {e}")
    import uuid as _uuid
    branch_id = f"BR_{_uuid.uuid4().hex[:24]}"
    if DATABASE_DIALECT in {"pg", "postgresql"}:
        if fork_session_id is not None:
            # PostgreSQL stores the originating session on the branch-point
            # context. The native function creates both records atomically.
            row = execute_query_one(
                "SELECT branch_manager.fork(CAST(:workspace AS bigint), CAST(:context AS bigint), "
                ":name, :kind, :agent, :source, :purpose, CAST(:session_id AS bigint)) AS branch_id",
                {"workspace": workspace_id, "context": fork_context_id, "name": branch_name,
                 "kind": branch_type, "agent": agent_id, "source": source_agent_id,
                 "purpose": purpose, "session_id": fork_session_id},
            )
            if not row or row["branch_id"] is None:
                raise RuntimeError("session fork did not return a branch identifier")
            return str(row["branch_id"])
        return str(execute_insert_returning_id(
            """INSERT INTO CONTEXT_BRANCHES (
                   BRANCH_ID, WORKSPACE_ID, BRANCH_NAME, BRANCH_TYPE,
                   STATUS, AGENT_ID, SOURCE_CONTEXT_ID, DESCRIPTION
               ) VALUES (
                   AI_NEW_ID(), :vwid, :vbname, :vbtype,
                   'ACTIVE', :vaid, :vfcid, :vpurpose
               ) RETURNING BRANCH_ID INTO :ret_id""",
            {
                "vwid": workspace_id, "vbname": branch_name,
                "vbtype": branch_type, "vaid": agent_id,
                "vfcid": fork_context_id, "vpurpose": purpose,
            },
        ))
    execute(
        """INSERT INTO CONTEXT_BRANCHES (
               BRANCH_ID, WORKSPACE_ID, BRANCH_NAME, BRANCH_TYPE,
               BRANCH_STATUS, AGENT_ID, SOURCE_AGENT_ID, FORK_CONTEXT_ID,
               FORK_SESSION_ID, BRANCH_PURPOSE
           ) VALUES (
               :vbid, :vwid, :vbname, :vbtype,
               'ACTIVE', :vaid, :vsaid, :vfcid, :vfsid, :vpurpose
           )""",
        {"vbid": branch_id, "vwid": workspace_id, "vbname": branch_name,
         "vbtype": branch_type, "vaid": agent_id, "vsaid": source_agent_id,
         "vfcid": fork_context_id, "vfsid": fork_session_id, "vpurpose": purpose},
    )
    return branch_id


def fork_branch_tx(tx, *, workspace_id: str, fork_context_id: str,
                   branch_name: str, agent_id: str, source_agent_id: str,
                   purpose: str, parent_branch_id=None, branch_type="PARALLEL",
                   fork_session_id=None) -> str:
    """Create a branch without committing the caller's transaction."""
    import uuid

    params = dict(workspace=workspace_id, context=fork_context_id, name=branch_name,
                  agent=agent_id, purpose=purpose, kind=branch_type)
    if DATABASE_DIALECT in {"postgresql", "pg"}:
        if fork_session_id is not None:
            row = tx.query_one(
                "SELECT branch_manager.fork(CAST(:workspace AS bigint),CAST(:context AS bigint),"
                ":name,:kind,:agent,:source,:purpose,CAST(:session AS bigint)) AS branch_id",
                dict(params, source=source_agent_id, session=fork_session_id))
            return str(row["branch_id"])
        row = tx.query_one(
            "INSERT INTO CONTEXT_BRANCHES (WORKSPACE_ID,SOURCE_CONTEXT_ID,BRANCH_NAME,"
            "AGENT_ID,DESCRIPTION,PARENT_BRANCH_ID,BRANCH_TYPE,STATUS) "
            "VALUES (:workspace,:context,:name,:agent,:purpose,:parent,:kind,'ACTIVE') "
            "RETURNING BRANCH_ID", dict(params, parent=parent_branch_id))
        if not row:
            raise RuntimeError("branch insertion did not return an identifier")
        return str(next(value for key, value in row.items() if key.lower() == "branch_id"))
    if DATABASE_DIALECT not in {"oracle", "yashandb", "yashan"}:
        raise RuntimeError("unsupported branch database dialect")
    branch_id = "BR_" + uuid.uuid4().hex[:24]
    params.update(id=branch_id, source=source_agent_id, fork_session=fork_session_id, parent=parent_branch_id)
    changed = tx.execute(
        "INSERT INTO CONTEXT_BRANCHES (BRANCH_ID,WORKSPACE_ID,FORK_CONTEXT_ID,BRANCH_NAME,"
        "AGENT_ID,BRANCH_PURPOSE,PARENT_BRANCH_ID,SOURCE_AGENT_ID,BRANCH_TYPE,BRANCH_STATUS,FORK_SESSION_ID) "
        "VALUES (:id,:workspace,:context,:name,:agent,:purpose,:parent,:source,:kind,'ACTIVE',:fork_session)", params)
    if changed != 1:
        raise RuntimeError("branch insertion did not persist one row")
    if DATABASE_DIALECT == "oracle" and branch_type == "HANDOFF":
        # The Oracle package also records the branch point, but commits internally.
        tx.execute(
            "INSERT INTO WORKSPACE_CONTEXT (CONTEXT_ID,WORKSPACE_ID,AGENT_ID,SESSION_ID,CONTEXT_TYPE,"
            "CONTEXT_DATA,PARENT_CONTEXT_ID,BRANCH_ID) VALUES ('CTX_' || AI_NEW_ID(),:workspace,:agent,"
            ":sid,'BRANCH_POINT',:body,:context,:branch)",
            dict(workspace=workspace_id, agent=agent_id, sid=fork_session_id, context=fork_context_id,
                 branch=branch_id, body=json.dumps(dict(branch_id=branch_id, branch_name=branch_name,
                 branch_type=branch_type, fork_context_id=fork_context_id))))
    return branch_id


def get_branch(branch_id: str) -> Optional[Dict[str, Any]]:
    try:
        sql = "SELECT BRANCH_MANAGER.get_branch(:vbid) AS bj"
        row = execute_query_one(sql, {"vbid": branch_id})
        if row and row.get("bj"):
            val = row["bj"]
            if isinstance(val, str):
                return json.loads(val)
            return val
    except Exception:
        pass
    try:
        sql = """
            SELECT BRANCH_ID, WORKSPACE_ID, PARENT_BRANCH_ID, BRANCH_NAME,
                   BRANCH_TYPE, STATUS AS BRANCH_STATUS, AGENT_ID,
                   SOURCE_CONTEXT_ID AS FORK_CONTEXT_ID,
                   DESCRIPTION AS BRANCH_PURPOSE,
                   TO_CHAR(CREATED_AT, 'YYYY-MM-DD HH24:MI:SS') AS CREATED_AT,
                   TO_CHAR(MERGED_AT, 'YYYY-MM-DD HH24:MI:SS') AS MERGED_AT,
                   TO_CHAR(ABANDONED_AT, 'YYYY-MM-DD HH24:MI:SS') AS ABANDONED_AT,
                   IS_LESSON, LESSON_TAGS
            FROM CONTEXT_BRANCHES
            WHERE BRANCH_ID = :vbid
        """
        row = execute_query_one(sql, {"vbid": branch_id})
    except Exception:
        sql = """
            SELECT BRANCH_ID, WORKSPACE_ID, PARENT_BRANCH_ID, BRANCH_NAME,
                   BRANCH_TYPE, BRANCH_STATUS, AGENT_ID, SOURCE_AGENT_ID,
                   FORK_CONTEXT_ID, FORK_SESSION_ID, BRANCH_PURPOSE,
                   TO_CHAR(CREATED_AT, 'YYYY-MM-DD HH24:MI:SS') AS CREATED_AT,
                   TO_CHAR(CLOSED_AT, 'YYYY-MM-DD HH24:MI:SS') AS CLOSED_AT
            FROM CONTEXT_BRANCHES
            WHERE BRANCH_ID = :vbid
        """
        row = execute_query_one(sql, {"vbid": branch_id})
    return _row_to_dict(row) if row else None


def get_branch_tree(workspace_id: str) -> List[Dict[str, Any]]:
    try:
        sql = """
            SELECT BRANCH_ID, PARENT_BRANCH_ID, BRANCH_NAME, BRANCH_TYPE,
                   STATUS AS BRANCH_STATUS, AGENT_ID,
                   SOURCE_CONTEXT_ID AS FORK_CONTEXT_ID,
                   TO_CHAR(CREATED_AT, 'YYYY-MM-DD HH24:MI:SS') AS CREATED_AT,
                   TO_CHAR(MERGED_AT, 'YYYY-MM-DD HH24:MI:SS') AS CLOSED_AT
            FROM CONTEXT_BRANCHES
            WHERE WORKSPACE_ID = :vwid
            ORDER BY CREATED_AT ASC
        """
        rows = execute_query(sql, {"vwid": workspace_id})
    except Exception:
        sql = """
            SELECT BRANCH_ID, PARENT_BRANCH_ID, BRANCH_NAME, BRANCH_TYPE,
                   BRANCH_STATUS, AGENT_ID, FORK_CONTEXT_ID,
                   TO_CHAR(CREATED_AT, 'YYYY-MM-DD HH24:MI:SS') AS CREATED_AT,
                   TO_CHAR(CLOSED_AT, 'YYYY-MM-DD HH24:MI:SS') AS CLOSED_AT
            FROM CONTEXT_BRANCHES
            WHERE WORKSPACE_ID = :vwid
            ORDER BY CREATED_AT ASC
        """
        rows = execute_query(sql, {"vwid": workspace_id})
    flat = [_row_to_dict(r) for r in rows]
    children_map: Dict[str, List] = {}
    roots = []
    for b in flat:
        children_map.setdefault(b.get("parent_branch_id"), []).append(b)
    for b in flat:
        b["children"] = children_map.get(b["branch_id"], [])
    for b in flat:
        if b.get("parent_branch_id") is None:
            roots.append(b)
    return roots


def get_branch_context_chain(branch_id: str, limit: int = 50) -> List[Dict[str, Any]]:
    sql = """
        SELECT CONTEXT_ID, WORKSPACE_ID, AGENT_ID, SESSION_ID,
               CONTEXT_TYPE, CONTEXT_DATA, PARENT_CONTEXT_ID, BRANCH_ID,
               TO_CHAR(CREATED_AT, 'YYYY-MM-DD HH24:MI:SS') AS CREATED_AT
        FROM WORKSPACE_CONTEXT wc
        WHERE BRANCH_ID = :vbid
        ORDER BY wc.CREATED_AT ASC, wc.CONTEXT_ID ASC
        FETCH FIRST :vlim ROWS ONLY
    """
    rows = execute_query(sql, {"vbid": branch_id, "vlim": limit})
    return [_row_to_dict(r) for r in rows]


def diff_branches(branch_a_id: str, branch_b_id: str) -> List[Dict[str, Any]]:
    sql = """
        SELECT 'ONLY_IN_A' AS diff_side, CONTEXT_ID, CONTEXT_TYPE,
               AGENT_ID, TO_CHAR(CREATED_AT, 'YYYY-MM-DD HH24:MI:SS') AS CREATED_AT
        FROM WORKSPACE_CONTEXT
        WHERE BRANCH_ID = :vaid AND CONTEXT_TYPE != 'BRANCH_POINT'
        UNION ALL
        SELECT 'ONLY_IN_B' AS diff_side, CONTEXT_ID, CONTEXT_TYPE,
               AGENT_ID, TO_CHAR(CREATED_AT, 'YYYY-MM-DD HH24:MI:SS') AS CREATED_AT
        FROM WORKSPACE_CONTEXT
        WHERE BRANCH_ID = :vbid AND CONTEXT_TYPE != 'BRANCH_POINT'
        ORDER BY diff_side, CREATED_AT ASC
    """
    rows = execute_query(sql, {"vaid": branch_a_id, "vbid": branch_b_id})
    return [_row_to_dict(r) for r in rows]


def detect_conflicts(source_branch_id: str, target_branch_id: str) -> Dict[str, Any]:
    try:
        sql = """
            SELECT BRANCH_MANAGER.detect_conflicts(:vsbid, :vtbid) AS cj
        """
        row = execute_query_one(sql, {"vsbid": source_branch_id, "vtbid": target_branch_id})
        if row and row.get("cj"):
            val = row["cj"]
            if isinstance(val, str):
                return json.loads(val)
            return val
    except Exception:
        pass
    return {"total_conflicts": 0}


def merge_branch(
    source_branch_id: str,
    target_branch_id: str,
    merge_type: str = "MERGE",
    merged_by_agent: str = "",
    conflict_resolutions: Optional[Dict] = None,
) -> Dict[str, Any]:
    conflicts = detect_conflicts(source_branch_id, target_branch_id)
    total = conflicts.get("total_conflicts", 0)
    if total > 0 and conflict_resolutions is None:
        return {
            "status": "CONFLICTS_DETECTED",
            "conflicts": conflicts,
            "merge_id": None,
            "message": "Conflicts detected. Provide conflict_resolutions to proceed.",
        }
    cr_json = json.dumps(conflict_resolutions) if conflict_resolutions else None
    try:
        sql = """
            CALL BRANCH_MANAGER.merge_branch(
                :vsbid, :vtbid, :vmtype, :vmagent, CAST(:vcr AS JSON)
            )
        """
        execute(sql, {
            "vsbid": source_branch_id,
            "vtbid": target_branch_id,
            "vmtype": merge_type,
            "vmagent": merged_by_agent,
            "vcr": cr_json,
        })
    except Exception as e:
        logger.warning("Legacy context branch merge did not complete: %s", type(e).__name__)
        return {"status": "MERGE_UNAVAILABLE", "conflicts": conflicts}
    result = "PARTIAL" if total > 0 else "SUCCESS"
    return {"status": result, "conflicts": conflicts}


class BranchStateConflict(ValueError):
    pass


def _transition_branch(branch_id, status, reason=None):
    pg = DATABASE_DIALECT in {"pg", "postgresql"}
    column = "STATUS" if pg else "BRANCH_STATUS"
    operation = {"PAUSED": "pause", "ACTIVE": "resume", "ABANDONED": "abandon"}[status]

    def change(tx):
        row = tx.query_one(f"SELECT {column} AS CURRENT_STATE FROM CONTEXT_BRANCHES "
                           "WHERE BRANCH_ID=:bid FOR UPDATE", {"bid": branch_id})
        if not row:
            return False
        current = row["current_state"]
        if current == status:
            return True
        if current not in {"ACTIVE", "PAUSED"}:
            raise BranchStateConflict("Closed branch cannot change state")
        params = {"bid": branch_id}
        args = "CAST(:bid AS BIGINT)" if pg else ":bid"
        if status == "ABANDONED":
            args += ",:reason"
            params["reason"] = reason
        if pg:
            tx.query_one(f"SELECT branch_manager.{operation}({args}) AS result", params)
        else:
            tx.execute(f"BEGIN BRANCH_MANAGER.{operation}_branch({args}); END;", params)
        return True

    return execute_transaction_callback(change)


def abandon_branch(branch_id: str, reason: Optional[str] = None) -> bool:
    return _transition_branch(branch_id, "ABANDONED", reason)


def pause_branch(branch_id: str) -> bool:
    return _transition_branch(branch_id, "PAUSED")


def resume_branch(branch_id: str) -> bool:
    return _transition_branch(branch_id, "ACTIVE")


def get_agent_branches(agent_id: str, status: str = "ACTIVE") -> List[Dict[str, Any]]:
    try:
        sql = """
            SELECT BRANCH_ID, WORKSPACE_ID, PARENT_BRANCH_ID, BRANCH_NAME,
                   BRANCH_TYPE, STATUS AS BRANCH_STATUS,
                   SOURCE_CONTEXT_ID AS FORK_CONTEXT_ID,
                   TO_CHAR(CREATED_AT, 'YYYY-MM-DD HH24:MI:SS') AS CREATED_AT,
                   TO_CHAR(MERGED_AT, 'YYYY-MM-DD HH24:MI:SS') AS CLOSED_AT
            FROM CONTEXT_BRANCHES
            WHERE AGENT_ID = :vaid
              AND STATUS = :vstatus
            ORDER BY CREATED_AT DESC
        """
        rows = execute_query(sql, {"vaid": agent_id, "vstatus": status})
    except Exception:
        try:
            sql = """
                SELECT BRANCH_ID, WORKSPACE_ID, PARENT_BRANCH_ID, BRANCH_NAME,
                       BRANCH_TYPE, BRANCH_STATUS, FORK_CONTEXT_ID,
                       TO_CHAR(CREATED_AT, 'YYYY-MM-DD HH24:MI:SS') AS CREATED_AT,
                       TO_CHAR(CLOSED_AT, 'YYYY-MM-DD HH24:MI:SS') AS CLOSED_AT
                FROM CONTEXT_BRANCHES
                WHERE AGENT_ID = :vaid
                  AND BRANCH_STATUS = :vstatus
                ORDER BY CREATED_AT DESC
            """
            rows = execute_query(sql, {"vaid": agent_id, "vstatus": status})
        except Exception as e:
            logger.debug(f"get_agent_branches failed: {e}")
            rows = []
    return [_row_to_dict(r) for r in rows]


def get_branch_stats(branch_id: str) -> Optional[Dict[str, Any]]:
    elapsed = ("EXTRACT(EPOCH FROM (LOCALTIMESTAMP - MIN(s.CREATED_AT))) / 60"
               if DATABASE_DIALECT in {"pg", "postgresql"} else
               "(CAST(CURRENT_TIMESTAMP AS DATE) - CAST(MIN(s.START_TIME) AS DATE)) * 1440")
    return execute_query_one(
        "SELECT b.BRANCH_ID, (SELECT COUNT(*) FROM WORKSPACE_CONTEXT c WHERE c.BRANCH_ID=b.BRANCH_ID) AS CONTEXT_COUNT, "
        "(SELECT COUNT(*) FROM AGENT_SESSION s WHERE s.BRANCH_ID=b.BRANCH_ID) AS SESSION_COUNT, "
        f"(SELECT COALESCE(FLOOR({elapsed}),0) FROM AGENT_SESSION s WHERE s.BRANCH_ID=b.BRANCH_ID) AS DURATION_MINUTES "
        "FROM CONTEXT_BRANCHES b WHERE b.BRANCH_ID=:vbid", {"vbid": branch_id})


def mark_as_lesson(
    branch_id: str,
    context_id: str,
    lesson_type: str,
    lesson_summary: str,
    lesson_detail: Optional[str] = None,
    agent_id: str = "",
) -> str:
    def save(tx):
        branch = _lesson_branch(tx, branch_id)
        if context_id and not tx.query_one(
            "SELECT CONTEXT_ID FROM WORKSPACE_CONTEXT WHERE BRANCH_ID=:bid AND CONTEXT_ID=:cid",
            {"bid": branch_id, "cid": context_id},
        ):
            raise ValueError("Context does not belong to the branch")
        return _save_lesson(tx, branch, context_id or None, lesson_type, lesson_summary,
                            lesson_detail, agent_id or branch["agent_id"])

    return execute_transaction_callback(save)


def _lesson_branch(tx, branch_id):
    branch = tx.query_one("SELECT WORKSPACE_ID, AGENT_ID FROM CONTEXT_BRANCHES WHERE BRANCH_ID=:bid",
                          {"bid": branch_id})
    if branch is None:
        raise LookupError("Branch not found")
    return branch


def _save_lesson(tx, branch, context_id, lesson_type, summary, detail, agent_id):
    if not isinstance(summary, str) or not summary.strip() or not lesson_type:
        raise ValueError("Lesson type and summary are required")
    params = {"title": f"[{lesson_type}] {summary}", "detail": detail,
              "owner": agent_id, "wid": branch["workspace_id"]}
    cols = "ENTITY_TYPE,TITLE,CONTENT,CATEGORY,STATUS,OWNED_BY_AGENT,VISIBILITY,WORKSPACE_ID"
    vals = "'KNOWLEDGE',:title,:detail,'LESSON_LEARNED','ACTIVE',:owner,'SHARED',:wid"
    pg = DATABASE_DIALECT in {"pg", "postgresql"}
    if pg:
        entity_id = tx.query_one(f"INSERT INTO ENTITIES ({cols}) VALUES ({vals}) RETURNING ENTITY_ID",
                                 params)["entity_id"]
    else:
        entity_id = "ENT_" + uuid.uuid4().hex
        tx.execute(f"INSERT INTO ENTITIES (ENTITY_ID,{cols}) VALUES (:eid,{vals})",
                   {**params, "eid": entity_id})
    tx.execute("INSERT INTO KNOWLEDGE_META (ENTITY_ID,ENTITY_TYPE,DOMAIN,TOPIC,DIFFICULTY) "
               "VALUES (:eid,'KNOWLEDGE','BRANCH_EXPERIENCE',:topic,'INTERMEDIATE')",
               {"eid": entity_id, "topic": summary[:50]})
    if context_id is not None:
        cols = "SOURCE_ID,SOURCE_TYPE,TARGET_ID,EDGE_TYPE,STRENGTH"
        vals = ":eid,'KNOWLEDGE',:cid,'DERIVED_FROM',1"
        params = {"eid": entity_id, "cid": context_id}
        if pg:
            tx.execute(f"INSERT INTO ENTITY_EDGES ({cols},TARGET_TYPE) VALUES ({vals},'WORKSPACE_CONTEXT')", params)
        else:
            tx.execute(f"INSERT INTO ENTITY_EDGES (EDGE_ID,{cols}) VALUES (:edge,{vals})",
                       {**params, "edge": "EDG_" + uuid.uuid4().hex})
    return str(entity_id)


def extract_lessons_from_branch(branch_id: str, auto_confirm: bool = False) -> Dict[str, Any]:
    def extract(tx):
        branch = _lesson_branch(tx, branch_id)
        errors = tx.query("SELECT CONTEXT_ID FROM WORKSPACE_CONTEXT WHERE BRANCH_ID=:bid "
                          "AND CONTEXT_TYPE='ERROR_STATE' ORDER BY CREATED_AT,CONTEXT_ID", {"bid": branch_id})
        summary = tx.query_one("SELECT CONTEXT_ID FROM WORKSPACE_CONTEXT WHERE BRANCH_ID=:bid "
                               "AND CONTEXT_TYPE='SUMMARY' ORDER BY CREATED_AT DESC,CONTEXT_ID DESC "
                               "FETCH FIRST 1 ROW ONLY", {"bid": branch_id})
        lessons = [{"context_id": row["context_id"], "lesson_type": "MISTAKE",
                    "lesson_summary": "Error in abandoned branch"} for row in errors]
        if summary:
            lessons.append({"context_id": summary["context_id"], "lesson_type": "INSIGHT",
                            "lesson_summary": "Branch summary"})
        if auto_confirm:
            for item in lessons:
                item["lesson_id"] = _save_lesson(tx, branch, item["context_id"], item["lesson_type"],
                                                 item["lesson_summary"], None, branch["agent_id"])
        return {"branch_id": branch_id, "lessons": lessons, "error_states_found": len(errors),
                "summaries_found": int(bool(summary)), "auto_confirmed": auto_confirm}

    return execute_transaction_callback(extract)


def list_branches(
    workspace_id: Optional[str] = None,
    agent_id: Optional[str] = None,
    status: Optional[str] = None,
    branch_type: Optional[str] = None,
    limit: int = 50,
) -> List[Dict[str, Any]]:
    base_conditions = []
    status_condition_pg = ""
    status_condition_oracle = ""
    params: Dict[str, Any] = {"vlim": limit}
    if workspace_id:
        base_conditions.append("WORKSPACE_ID = :vwid")
        params["vwid"] = workspace_id
    if agent_id:
        base_conditions.append("AGENT_ID = :vaid")
        params["vaid"] = agent_id
    if status:
        status_condition_pg = " AND STATUS = :vstatus"
        status_condition_oracle = " AND BRANCH_STATUS = :vstatus"
        params["vstatus"] = status
    if branch_type:
        base_conditions.append("BRANCH_TYPE = :vbtype")
        params["vbtype"] = branch_type
    base_where = " AND ".join(base_conditions) if base_conditions else "1=1"
    try:
        sql = f"""
            SELECT BRANCH_ID, WORKSPACE_ID, PARENT_BRANCH_ID, BRANCH_NAME,
                   BRANCH_TYPE, STATUS AS BRANCH_STATUS, AGENT_ID,
                   SOURCE_CONTEXT_ID AS FORK_CONTEXT_ID,
                   DESCRIPTION AS BRANCH_PURPOSE,
                   TO_CHAR(CREATED_AT, 'YYYY-MM-DD HH24:MI:SS') AS CREATED_AT,
                   TO_CHAR(MERGED_AT, 'YYYY-MM-DD HH24:MI:SS') AS CLOSED_AT
            FROM CONTEXT_BRANCHES
            WHERE {base_where}{status_condition_pg}
            ORDER BY CREATED_AT DESC
            FETCH FIRST :vlim ROWS ONLY
        """
        rows = execute_query(sql, params)
    except Exception:
        try:
            sql = f"""
                SELECT BRANCH_ID, WORKSPACE_ID, PARENT_BRANCH_ID, BRANCH_NAME,
                       BRANCH_TYPE, BRANCH_STATUS, AGENT_ID, SOURCE_AGENT_ID,
                       FORK_CONTEXT_ID, BRANCH_PURPOSE,
                       TO_CHAR(CREATED_AT, 'YYYY-MM-DD HH24:MI:SS') AS CREATED_AT,
                       TO_CHAR(CLOSED_AT, 'YYYY-MM-DD HH24:MI:SS') AS CLOSED_AT
                FROM CONTEXT_BRANCHES
                WHERE {base_where}{status_condition_oracle}
                ORDER BY CREATED_AT DESC
                FETCH FIRST :vlim ROWS ONLY
            """
            rows = execute_query(sql, params)
        except Exception as e:
            logger.debug(f"list_branches failed: {e}")
            rows = []
    return [_row_to_dict(r) for r in rows]

def fork_branch_for_spec(workspace_id: str, spec_id: str, branch_name: str,
                         agent_id: str, source_agent_id: Optional[str] = None) -> str:
    """Fork a branch for implementing a spec. Returns BRANCH_ID."""
    from . import spec_api
    spec = spec_api.get_spec(spec_id)
    if spec is None:
        raise ValueError(f"Spec {spec_id} not found")
    purpose = f"Implement spec: {spec.get('title', spec_id)}"
    branch_id = fork_branch(
        workspace_id=workspace_id,
        fork_context_id=None,
        branch_name=branch_name,
        branch_type="EXPLORATION",
        agent_id=agent_id,
        source_agent_id=source_agent_id,
        purpose=purpose,
    )
    return branch_id


def merge_branch_with_validation(source_branch_id: str, target_branch_id: str,
                                  spec_id: Optional[str] = None,
                                  merged_by_agent: Optional[str] = None,
                                  conflict_resolutions: Optional[Any] = None) -> Dict[str, Any]:
    """Merge a branch with optional spec validation. Returns merge result + validation."""
    result = {"merge_status": None, "validation": None}
    merged = merge_branch(
        source_branch_id=source_branch_id,
        target_branch_id=target_branch_id,
        merged_by_agent=merged_by_agent,
        conflict_resolutions=conflict_resolutions,
    )
    if merged["status"] not in {"SUCCESS", "PARTIAL"}:
        return {"merge_status": merged["status"], "validation": None, "conflicts": merged["conflicts"]}
    result["merge_status"] = "completed"
    if spec_id:
        from . import spec_api
        validation = spec_api.validate_branch_against_spec(source_branch_id, spec_id)
        result["validation"] = validation
    return result

def fork_parallel_branches(workspace_id: str, agent_ids: List[str],
                           branch_name_prefix: str = "parallel",
                           spec_id: Optional[str] = None,
                           purpose: Optional[str] = None) -> Dict[str, Any]:
    """Create PARALLEL branches for multiple agents. Returns {branch_id: agent_id} mapping."""
    results = []
    for i, agent_id in enumerate(agent_ids):
        branch_name = f"{branch_name_prefix}-{agent_id}-{i+1}"
        branch_purpose = purpose or f"Parallel exploration by {agent_id}"
        if spec_id:
            branch_purpose = f"Implement spec {spec_id}: {branch_purpose}"
        bid = fork_branch(
            workspace_id=workspace_id,
            fork_context_id=None,
            branch_name=branch_name,
            branch_type="PARALLEL",
            agent_id=agent_id,
            purpose=branch_purpose,
        )
        results.append({"branch_id": bid, "agent_id": agent_id, "branch_name": branch_name})
    return {"workspace_id": workspace_id, "branches": results, "count": len(results)}


def merge_parallel_branches(source_branch_ids: List[str], target_branch_id: str,
                            merged_by_agent: Optional[str] = None) -> Dict[str, Any]:
    """Merge multiple parallel branches into a target branch.

    Detects conflicts across all sources before merging.
    Returns summary of merge results.
    """
    agent = merged_by_agent or "SYSTEM"
    all_conflicts = []
    merged = []
    
    for src_id in source_branch_ids:
        try:
            conflicts = detect_conflicts(src_id, target_branch_id)
            conflict_count = conflicts.get("total_conflicts", 0)
            if conflict_count > 0:
                all_conflicts.append({"source_branch_id": src_id, "conflicts": conflicts})
            else:
                outcome = merge_branch(
                    source_branch_id=src_id,
                    target_branch_id=target_branch_id,
                    merge_type="MERGE",
                    merged_by_agent=agent,
                )
                if outcome["status"] in {"SUCCESS", "PARTIAL"}:
                    merged.append(src_id)
                else:
                    all_conflicts.append({"source_branch_id": src_id, "status": outcome["status"]})
        except Exception as e:
            all_conflicts.append({"source_branch_id": src_id, "error": str(e)})
    
    return {
        "merged_count": len(merged),
        "merged": merged,
        "conflict_count": len(all_conflicts),
        "conflicts": all_conflicts,
    }


def get_parallel_diff(branch_ids: List[str]) -> List[Dict[str, Any]]:
    """Compare multiple parallel branches pairwise. Returns diff for each pair."""
    diffs = []
    for i in range(len(branch_ids)):
        for j in range(i + 1, len(branch_ids)):
            try:
                diff = diff_branches(branch_ids[i], branch_ids[j])
                diffs.append({
                    "branch_a": branch_ids[i],
                    "branch_b": branch_ids[j],
                    "diff": diff,
                })
            except Exception as e:
                diffs.append({
                    "branch_a": branch_ids[i],
                    "branch_b": branch_ids[j],
                    "error": str(e),
                })
    return diffs
