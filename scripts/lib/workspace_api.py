"""AI Agent Infra v5.0.7 - Community Edition - Workspace API

Workspace lifecycle management, context chains, agent handoff sessions,
workspace recovery, and task linking.
"""

import json
import uuid
import logging
from typing import Any, Dict, List, Optional

from .connection import (
    DATABASE_DIALECT, execute, execute_query, execute_query_one,
    execute_insert_returning_id,
)
from . import connection as connection_module

logger = logging.getLogger(__name__)

_JSON_COLUMNS = {"metadata", "context_data"}

_ALLOWED_UPDATE_FIELDS = frozenset({
    "workspace_name", "status", "isolation_mode",
    "current_agent_id", "current_session_id", "summary", "metadata",
})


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


def create_workspace(
    owner_user_id: Optional[str] = None,
    name: Optional[str] = None,
    workspace_type: str = "CONVERSATION",
    isolation_mode: str = "SHARED",
    metadata: Optional[Any] = None,
) -> str:
    """Create a new workspace and return its ID."""
    ws_id_sql = "'WS_' || AI_NEW_ID()"
    meta_val = json.dumps(metadata) if isinstance(metadata, (dict, list)) else metadata
    sql = f"""
        INSERT INTO WORKSPACES (WORKSPACE_ID, OWNER_USER_ID, WORKSPACE_NAME,
                                WORKSPACE_TYPE, ISOLATION_MODE, METADATA,
                                STATUS, CREATED_AT, UPDATED_AT)
        VALUES ({ws_id_sql}, :owner, :name, :wtype, :iso, :meta,
                'ACTIVE', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
        RETURNING WORKSPACE_ID INTO :ret_id
    """
    return execute_insert_returning_id(sql, {
        "owner": owner_user_id,
        "name": name,
        "wtype": workspace_type,
        "iso": isolation_mode,
        "meta": meta_val,
    }, id_column="WORKSPACE_ID")


def get_workspace(workspace_id: str) -> Optional[Dict[str, Any]]:
    """Retrieve a workspace by ID."""
    sql = """
        SELECT WORKSPACE_ID, OWNER_USER_ID, WORKSPACE_NAME, WORKSPACE_TYPE,
               ISOLATION_MODE, CURRENT_AGENT_ID, CURRENT_SESSION_ID,
               SUMMARY, METADATA, STATUS,
               TO_CHAR(CREATED_AT, 'YYYY-MM-DD HH24:MI:SS') AS CREATED_AT,
               TO_CHAR(UPDATED_AT, 'YYYY-MM-DD HH24:MI:SS') AS UPDATED_AT
        FROM WORKSPACES
        WHERE WORKSPACE_ID = :wid
    """
    row = execute_query_one(sql, {"wid": workspace_id})
    return _row_to_dict(row) if row else None


def get_user_workspaces(
    user_id: str,
    status: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """Return workspaces owned by a user, optionally filtered by status."""
    if status:
        sql = """
            SELECT WORKSPACE_ID, OWNER_USER_ID, WORKSPACE_NAME, WORKSPACE_TYPE,
                   ISOLATION_MODE, CURRENT_AGENT_ID, CURRENT_SESSION_ID,
                   SUMMARY, METADATA, STATUS,
                   TO_CHAR(CREATED_AT, 'YYYY-MM-DD HH24:MI:SS') AS CREATED_AT,
                   TO_CHAR(UPDATED_AT, 'YYYY-MM-DD HH24:MI:SS') AS UPDATED_AT
            FROM WORKSPACES
            WHERE OWNER_USER_ID = :owner_id AND STATUS = :stat
            ORDER BY UPDATED_AT DESC
        """
        rows = execute_query(sql, {"owner_id": user_id, "stat": status})
    else:
        sql = """
            SELECT WORKSPACE_ID, OWNER_USER_ID, WORKSPACE_NAME, WORKSPACE_TYPE,
                   ISOLATION_MODE, CURRENT_AGENT_ID, CURRENT_SESSION_ID,
                   SUMMARY, METADATA, STATUS,
                   TO_CHAR(CREATED_AT, 'YYYY-MM-DD HH24:MI:SS') AS CREATED_AT,
                   TO_CHAR(UPDATED_AT, 'YYYY-MM-DD HH24:MI:SS') AS UPDATED_AT
            FROM WORKSPACES
            WHERE OWNER_USER_ID = :owner_id
            ORDER BY UPDATED_AT DESC
        """
        rows = execute_query(sql, {"owner_id": user_id})
    return [_row_to_dict(r) for r in rows]


def update_workspace(workspace_id: str, **kwargs: Any) -> bool:
    """Update allowed fields on a workspace. JSON fields are auto-serialized."""
    updates: Dict[str, str] = {}
    params: Dict[str, Any] = {"wid": workspace_id}
    for key, value in kwargs.items():
        col = key.lower()
        if col not in _ALLOWED_UPDATE_FIELDS:
            continue
        db_col = col.upper()
        if col in ("metadata",) and isinstance(value, (dict, list)):
            updates[db_col] = f":{col}"
            params[col] = json.dumps(value)
        else:
            updates[db_col] = f":{col}"
            params[col] = value
    if not updates:
        return False
    updates["UPDATED_AT"] = "CURRENT_TIMESTAMP"
    set_clause = ", ".join(f"{k} = {v}" for k, v in updates.items())
    sql = f"UPDATE WORKSPACES SET {set_clause} WHERE WORKSPACE_ID = :wid"
    return execute(sql, params) > 0


def _sanitize_context_data(data: Any) -> Any:
    if isinstance(data, list):
        return [_sanitize_context_data(item) for item in data]
    if not isinstance(data, dict):
        return data
    sensitive_keys = {
        'password', 'passwd', 'secret', 'credential', 'token',
        'api_key', 'apikey', 'private_key', 'access_key',
        'dsn', 'connection_string', 'db_url', 'database_url',
        'master_key', 'encryption_key', 'auth_header',
    }
    sanitized = {}
    for k, v in data.items():
        kl = k.lower()
        if any(sk in kl for sk in sensitive_keys):
            sanitized[k] = '[REDACTED]'
        else:
            sanitized[k] = _sanitize_context_data(v)
    return sanitized


def save_context(
    workspace_id: str,
    agent_id: str,
    context_type: str,
    context_data: Any,
    session_id: Optional[str] = None,
    parent_context_id: Optional[str] = None,
    branch_id: Optional[str] = None,
    visibility: str = "SHARED",
) -> str:
    """Save a context entry to the workspace context chain.

    Sensitive fields in context_data (password, token, credential, dsn, etc.)
    are automatically redacted to prevent credential leakage into the database.

    visibility: 'PRIVATE' (only creating agent can see) or 'SHARED' (collab group members can see)
    """
    context_data = _sanitize_context_data(context_data)
    data_val = json.dumps(context_data) if isinstance(context_data, (dict, list)) else context_data
    if branch_id is not None:
        return _save_branch_context(
            workspace_id, agent_id, context_type, data_val, session_id,
            parent_context_id, branch_id, visibility,
        )

    ctx_id_sql = "'CTX_' || AI_NEW_ID()"
    sql = f"""
        INSERT INTO WORKSPACE_CONTEXT (CONTEXT_ID, WORKSPACE_ID, AGENT_ID,
                                       SESSION_ID, CONTEXT_TYPE, CONTEXT_DATA,
                                       PARENT_CONTEXT_ID, BRANCH_ID, VISIBILITY, CREATED_AT)
        VALUES ({ctx_id_sql}, :wid, :aid, :sid, :ctype, :cdata, :pcid, :vbrid, :vis, CURRENT_TIMESTAMP)
        RETURNING CONTEXT_ID INTO :ret_id
    """
    return execute_insert_returning_id(sql, {
        "wid": workspace_id,
        "aid": agent_id,
        "sid": session_id,
        "ctype": context_type,
        "cdata": data_val,
        "pcid": parent_context_id,
        "vbrid": branch_id,
        "vis": visibility,
    }, id_column="CONTEXT_ID")


def _save_branch_context(
    workspace_id: str,
    agent_id: str,
    context_type: str,
    context_data: Any,
    session_id: Optional[str],
    parent_context_id: Optional[str],
    branch_id: str,
    visibility: str,
    *,
    tx=None,
) -> str:
    """Serialize branch context writes with merge commits on the branch row."""
    pg = DATABASE_DIALECT in {"pg", "postgresql"}
    status_column = "STATUS" if pg else "BRANCH_STATUS"
    branch_key = str(branch_id)

    def save(tx):
        branch = tx.query_one(
            f"SELECT WORKSPACE_ID, {status_column} AS STATUS FROM CONTEXT_BRANCHES "
            "WHERE BRANCH_ID=:id FOR UPDATE",
            {"id": branch_key},
        )
        if (not branch or str(branch["workspace_id"]) != str(workspace_id)
                or str(branch["status"]).upper() != "ACTIVE"):
            raise ValueError("context branch is unavailable for writes")

        params = {
            "workspace": workspace_id,
            "agent": agent_id,
            "session_id": session_id,
            "context_type": context_type,
            "context_data": context_data,
            "parent": parent_context_id,
            "branch": branch_key,
            "visibility": visibility,
        }
        if pg:
            row = tx.query_one(
                "INSERT INTO WORKSPACE_CONTEXT (WORKSPACE_ID, AGENT_ID, SESSION_ID, CONTEXT_TYPE, "
                "CONTEXT_DATA, PARENT_CONTEXT_ID, BRANCH_ID, VISIBILITY, CREATED_AT) "
                "VALUES (:workspace,:agent,:session_id,:context_type,:context_data,:parent,:branch,:visibility,CURRENT_TIMESTAMP) "
                "RETURNING CONTEXT_ID",
                params,
            )
            if not row or row.get("context_id") is None:
                raise RuntimeError("branch context insert did not return an identifier")
            return str(row["context_id"])

        context_id = "CTX_" + uuid.uuid4().hex
        changed = tx.execute(
            "INSERT INTO WORKSPACE_CONTEXT (CONTEXT_ID, WORKSPACE_ID, AGENT_ID, SESSION_ID, CONTEXT_TYPE, "
            "CONTEXT_DATA, PARENT_CONTEXT_ID, BRANCH_ID, VISIBILITY, CREATED_AT) "
            "VALUES (:id,:workspace,:agent,:session_id,:context_type,:context_data,:parent,:branch,:visibility,CURRENT_TIMESTAMP)",
            {**params, "id": context_id},
        )
        if changed != 1:
            raise RuntimeError("branch context insert did not persist one row")
        return context_id

    return save(tx) if tx is not None else connection_module.execute_transaction_callback(save)


def get_context_chain(
    workspace_id: str,
    limit: int = 10,
    branch_id: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """Return the latest context entries for a workspace."""
    table = _context_read_table()
    if branch_id:
        sql = f"""
            SELECT CONTEXT_ID, WORKSPACE_ID, AGENT_ID, SESSION_ID,
                   CONTEXT_TYPE, CONTEXT_DATA, PARENT_CONTEXT_ID,
                   TO_CHAR(CREATED_AT, 'YYYY-MM-DD HH24:MI:SS') AS CREATED_AT
            FROM {table} wc
            WHERE WORKSPACE_ID = :wid AND BRANCH_ID = :vbrid
            ORDER BY wc.CREATED_AT DESC, wc.CONTEXT_ID DESC
            FETCH FIRST :lim ROWS ONLY
        """
        rows = execute_query(sql, {"wid": workspace_id, "lim": limit, "vbrid": branch_id})
    else:
        sql = f"""
            SELECT CONTEXT_ID, WORKSPACE_ID, AGENT_ID, SESSION_ID,
                   CONTEXT_TYPE, CONTEXT_DATA, PARENT_CONTEXT_ID,
                   TO_CHAR(CREATED_AT, 'YYYY-MM-DD HH24:MI:SS') AS CREATED_AT
            FROM {table} wc
            WHERE WORKSPACE_ID = :wid
            ORDER BY wc.CREATED_AT DESC, wc.CONTEXT_ID DESC
            FETCH FIRST :lim ROWS ONLY
        """
        rows = execute_query(sql, {"wid": workspace_id, "lim": limit})
    return [_row_to_dict(r) for r in rows]


def _context_read_table() -> str:
    from .connection import get_current_agent_id
    if DATABASE_DIALECT in {"yashandb", "yashan", "pg", "postgresql"} and get_current_agent_id():
        return "CX_AGENT_CONTEXT_READ"
    return "WORKSPACE_CONTEXT"


def get_latest_context(workspace_id: str, *, session_id: Optional[str] = None) -> Optional[Dict[str, Any]]:
    """Return the latest workspace entry, optionally constrained to a session and its branch."""
    params = {"wid": workspace_id}
    scope = ""
    if session_id is not None:
        params["sid"] = session_id
        scope = """AND EXISTS (
            SELECT 1 FROM AGENT_SESSION s
            WHERE s.SESSION_ID=:sid AND s.WORKSPACE_ID=wc.WORKSPACE_ID
              AND (wc.SESSION_ID=s.SESSION_ID OR wc.BRANCH_ID=s.BRANCH_ID)
              AND (wc.SESSION_ID IS NULL OR wc.SESSION_ID=s.SESSION_ID)
              AND (wc.BRANCH_ID IS NULL OR wc.BRANCH_ID=s.BRANCH_ID)
        )"""
    sql = f"""
        SELECT CONTEXT_ID, WORKSPACE_ID, AGENT_ID, SESSION_ID,
               CONTEXT_TYPE, CONTEXT_DATA, PARENT_CONTEXT_ID,
               TO_CHAR(CREATED_AT, 'YYYY-MM-DD HH24:MI:SS') AS CREATED_AT
        FROM {_context_read_table()} wc
        WHERE wc.WORKSPACE_ID = :wid {scope}
        ORDER BY wc.CREATED_AT DESC, wc.CONTEXT_ID DESC
        FETCH FIRST 1 ROWS ONLY
    """
    row = execute_query_one(sql, params)
    return _row_to_dict(row) if row else None


_ANY_PREDECESSOR = object()


def create_handoff_session(
    workspace_id: str,
    new_agent_id: str,
    handoff_data: Optional[Any] = None,
    *,
    expected_session_id=_ANY_PREDECESSOR,
) -> str:
    """Transfer atomically. Pass the observed predecessor (None for an empty workspace)
    to prevent a retry after a lost response from creating a second handoff.
    On a stale predecessor, reconcile the session chain before issuing a new command.
    """
    from .branch_api import fork_branch_tx

    def handoff(tx):
        workspace = tx.query_one(
            "SELECT OWNER_USER_ID,CURRENT_SESSION_ID,CURRENT_AGENT_ID FROM WORKSPACES "
            "WHERE WORKSPACE_ID=:wid FOR UPDATE", {"wid": workspace_id})
        if workspace is None:
            raise ValueError(f"Workspace not found: {workspace_id}")
        predecessor = workspace["current_session_id"]
        if expected_session_id is not _ANY_PREDECESSOR and (
            (predecessor is None) != (expected_session_id is None)
            or str(predecessor) != str(expected_session_id)
        ):
            raise ValueError("workspace current session changed; reconcile the handoff before retrying")
        # The adapter binds ordinary reads to this transaction and Agent identity.
        latest = get_latest_context(workspace_id, session_id=predecessor)
        fork_context = latest["context_id"] if latest else None
        branch = fork_branch_tx(tx, workspace_id=workspace_id, fork_context_id=fork_context,
            branch_name=f"handoff-to-{new_agent_id}", branch_type="HANDOFF", agent_id=new_agent_id,
            source_agent_id=workspace["current_agent_id"], fork_session_id=predecessor,
            purpose=f"Handoff from {workspace['current_agent_id']} to {new_agent_id}")
        params = dict(agent=new_agent_id, wid=workspace_id, pred=predecessor, owner=workspace["owner_user_id"],
                      data=json.dumps(handoff_data) if isinstance(handoff_data, (dict, list)) else handoff_data,
                      branch=branch)
        if DATABASE_DIALECT in {"postgresql", "pg"}:
            session = tx.query_one(
                "INSERT INTO AGENT_SESSION (AGENT_ID,WORKSPACE_ID,PREDECESSOR_SESSION_ID,OWNER_USER_ID,"
                "IS_ACTIVE,CREATED_AT,CONTEXT,BRANCH_ID) VALUES "
                "(:agent,:wid,:pred,:owner,TRUE,CURRENT_TIMESTAMP,:data,:branch) RETURNING SESSION_ID",
                params)["session_id"]
        else:
            session = "SES_" + uuid.uuid4().hex.upper()
            tx.execute(
                "INSERT INTO AGENT_SESSION (SESSION_ID,AGENT_ID,WORKSPACE_ID,PREDECESSOR_SESSION_ID,OWNER_USER_ID,"
                "IS_ACTIVE,START_TIME,CONTEXT,BRANCH_ID) VALUES "
                "(:sid,:agent,:wid,:pred,:owner,'Y',CURRENT_TIMESTAMP,:data,:branch)", dict(params, sid=session))
        data = _sanitize_context_data(handoff_data or {})
        _save_branch_context(workspace_id, new_agent_id, "HANDOFF",
            json.dumps(data) if isinstance(data, (dict, list)) else data, session, fork_context, branch, "SHARED", tx=tx)
        changed = tx.execute(
            "UPDATE WORKSPACES SET CURRENT_AGENT_ID=:agent,CURRENT_SESSION_ID=:sid,UPDATED_AT=CURRENT_TIMESTAMP "
            "WHERE WORKSPACE_ID=:wid", dict(agent=new_agent_id, sid=session, wid=workspace_id))
        if changed != 1:
            raise RuntimeError("workspace handoff did not update the current session")
        return session

    return connection_module.execute_transaction_callback(handoff)


def recover_workspace(workspace_id: str) -> Dict[str, Any]:
    """Return the complete recoverable state of a workspace."""
    ws = get_workspace(workspace_id)
    if ws is None:
        raise ValueError(f"Workspace not found: {workspace_id}")

    context_chain = get_context_chain(workspace_id, limit=5)

    active_tasks_sql = """
        SELECT tp.PLAN_ID, tp.GOAL, tp.STATUS,
               tp.PRIORITY, tp.STRATEGY,
               TO_CHAR(tp.CREATED_AT, 'YYYY-MM-DD HH24:MI:SS') AS CREATED_AT,
               TO_CHAR(tp.UPDATED_AT, 'YYYY-MM-DD HH24:MI:SS') AS UPDATED_AT
        FROM TASK_PLANS tp
        JOIN WORKSPACE_TASKS wt ON tp.PLAN_ID = wt.PLAN_ID
        WHERE wt.WORKSPACE_ID = :wid
          AND tp.STATUS IN ('PENDING', 'RUNNING', 'BLOCKED')
        ORDER BY tp.UPDATED_AT DESC
    """
    active_tasks = execute_query(active_tasks_sql, {"wid": workspace_id})

    if DATABASE_DIALECT == "postgresql":
        recent_sessions_sql = """
        SELECT SESSION_ID, AGENT_ID, WORKSPACE_ID, PREDECESSOR_SESSION_ID,
               OWNER_USER_ID, IS_ACTIVE,
               TO_CHAR(CREATED_AT, 'YYYY-MM-DD HH24:MI:SS') AS START_TIME,
               CASE WHEN IS_ACTIVE THEN NULL
                    ELSE TO_CHAR(LAST_ACTIVE_AT, 'YYYY-MM-DD HH24:MI:SS') END AS END_TIME,
               CONTEXT
        FROM AGENT_SESSION
        WHERE WORKSPACE_ID = :wid
        ORDER BY CREATED_AT DESC
        FETCH FIRST 5 ROWS ONLY
        """
    else:
        recent_sessions_sql = """
        SELECT SESSION_ID, AGENT_ID, WORKSPACE_ID, PREDECESSOR_SESSION_ID,
               OWNER_USER_ID, IS_ACTIVE,
               TO_CHAR(START_TIME, 'YYYY-MM-DD HH24:MI:SS') AS START_TIME,
               TO_CHAR(END_TIME, 'YYYY-MM-DD HH24:MI:SS') AS END_TIME,
               CONTEXT
        FROM AGENT_SESSION
        WHERE WORKSPACE_ID = :wid
        ORDER BY START_TIME DESC
        FETCH FIRST 5 ROWS ONLY
        """
    recent_sessions = [_row_to_dict(r) for r in execute_query(recent_sessions_sql, {"wid": workspace_id})]

    recent_entities: List[Dict[str, Any]] = []
    if ws.get("isolation_mode") == "ISOLATED":
        recent_entities_sql = """
            SELECT ENTITY_ID, ENTITY_TYPE, TITLE, CATEGORY, STATUS,
                   TO_CHAR(CREATED_AT, 'YYYY-MM-DD HH24:MI:SS') AS CREATED_AT,
                   TO_CHAR(UPDATED_AT, 'YYYY-MM-DD HH24:MI:SS') AS UPDATED_AT
            FROM ENTITIES
            WHERE WORKSPACE_ID = :wid
            ORDER BY UPDATED_AT DESC
            FETCH FIRST 10 ROWS ONLY
        """
        recent_entities = [_row_to_dict(r) for r in execute_query(recent_entities_sql, {"wid": workspace_id})]

    return {
        "workspace": ws,
        "context_chain": context_chain,
        "active_tasks": active_tasks,
        "recent_sessions": recent_sessions,
        "recent_entities": recent_entities,
    }


def link_task_to_workspace(workspace_id: str, plan_id: str) -> bool:
    """Link a task plan to a workspace."""
    if DATABASE_DIALECT == "postgresql":
        sql = "INSERT INTO WORKSPACE_TASKS (WORKSPACE_ID, PLAN_ID) VALUES (:wid, :pid)"
    else:
        sql = """
        INSERT INTO WORKSPACE_TASKS (WORKSPACE_ID, PLAN_ID, ASSIGNED_AT)
        VALUES (:wid, :pid, CURRENT_TIMESTAMP)
        """
    return execute(sql, {"wid": workspace_id, "pid": plan_id}) > 0


def get_workspace_tasks(workspace_id: str) -> List[Dict[str, Any]]:
    """Return all tasks linked to a workspace."""
    assigned_at = (
        "TO_CHAR(tp.CREATED_AT, 'YYYY-MM-DD HH24:MI:SS')"
        if DATABASE_DIALECT == "postgresql"
        else "TO_CHAR(wt.ASSIGNED_AT, 'YYYY-MM-DD HH24:MI:SS')"
    )
    sql = f"""
        SELECT tp.PLAN_ID, tp.GOAL, tp.STATUS,
               tp.PRIORITY, tp.STRATEGY, tp.AGENT_ID,
               TO_CHAR(tp.CREATED_AT, 'YYYY-MM-DD HH24:MI:SS') AS CREATED_AT,
               TO_CHAR(tp.UPDATED_AT, 'YYYY-MM-DD HH24:MI:SS') AS UPDATED_AT,
               wt.WORKSPACE_ID,
               {assigned_at} AS ASSIGNED_AT
        FROM TASK_PLANS tp
        JOIN WORKSPACE_TASKS wt ON tp.PLAN_ID = wt.PLAN_ID
        WHERE wt.WORKSPACE_ID = :wid
        ORDER BY tp.UPDATED_AT DESC
    """
    return execute_query(sql, {"wid": workspace_id})
