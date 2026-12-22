"""AI Agent Infra v5.1.3 - Community Edition - Database Connection Pool Manager

Unified oracledb connection pool with bind-variable support.
Replaces all SQLcl subprocess calls with direct oracledb access.
Includes Deep Data Security context management.
Supports Admin/Agent separation modes (standalone, admin, agent).
"""

import json
import oracledb
DATABASE_DIALECT = "oracle"
# Migration 101 preserves the initial attempt deadline. Renew only the live lease.
TASK_ATTEMPT_LEASE_IMMUTABLE = True


def utc_wall_clock_expression() -> str:
    """A fresh UTC wall clock after row-lock waits."""
    return "SYS_EXTRACT_UTC(SYSTIMESTAMP)"


def session_timestamp_utc_expression(timestamp_sql: str) -> str:
    """Attach the session timezone before projecting a naive TIMESTAMP."""
    return "SYS_EXTRACT_UTC(FROM_TZ(CAST(" + timestamp_sql + " AS TIMESTAMP), SESSIONTIMEZONE))"


def scalar_select_suffix() -> str:
    return ""


def merge_scalar_suffix() -> str:
    """Return the Oracle-only suffix for a dialect-neutral MERGE source."""
    return " FROM " + "DU" + "AL"


def database_version_observation() -> str:
    with get_connection_for_agent() as conn:
        return str(conn.version)
import threading
from contextvars import ContextVar
import logging
from contextlib import contextmanager
from decimal import Decimal
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from .config import get_config, DatabaseConfig, AgentModeConfig
from lib.transaction_reads import TransactionReads, connection_identity

_logger = logging.getLogger(__name__)

logger = logging.getLogger(__name__)

oracledb.defaults.fetch_lobs = False

_pool: Optional[oracledb.ConnectionPool] = None
_lock = threading.Lock()


def _timestamp_input_type_handler(cursor, value, arraysize):
    # python-oracledb otherwise binds datetime as DATE and discards fractions,
    # even when the destination column is TIMESTAMP. Exact revision digests and
    # UTC lease instants must retain their original microsecond precision.
    if isinstance(value, datetime) and value.tzinfo is None:
        return cursor.var(oracledb.DB_TYPE_TIMESTAMP, arraysize=arraysize)
    return None


def _init_pool(cfg: DatabaseConfig) -> oracledb.ConnectionPool:
    # Portal and Dashboard pages issue several guarded reads during one
    # browser transition.  A short timed wait absorbs that legitimate burst;
    # NOWAIT turned transient pool contention into a misleading login failure.
    return oracledb.create_pool(
        user=cfg.user,
        password=cfg.password,
        dsn=cfg.dsn,
        min=cfg.pool_min,
        max=cfg.pool_max,
        increment=cfg.pool_increment,
        getmode=oracledb.POOL_GETMODE_TIMEDWAIT,
        wait_timeout=5000,
    )


def get_pool() -> oracledb.ConnectionPool:
    global _pool
    if _pool is None:
        with _lock:
            if _pool is None:
                cfg = get_config()
                if cfg.agent.mode == "agent":
                    raise RuntimeError("Schema owner pool not available in agent mode")
                db_cfg = cfg.database
                logger.info("Initializing connection pool: %s@%s (min=%d, max=%d)",
                            db_cfg.user, db_cfg.dsn, db_cfg.pool_min, db_cfg.pool_max)
                _pool = _init_pool(db_cfg)
    return _pool


@contextmanager
def get_connection():
    pool = get_pool()
    conn = pool.acquire()
    had_agent_context = get_current_agent_id() is not None
    try:
        conn.inputtypehandler = _timestamp_input_type_handler
        apply_agent_context(conn)
        yield conn
    finally:
        # Context cleanup must never prevent the connection from returning to
        # the pool, otherwise the next authenticated request can starve.
        if had_agent_context:
            try:
                clear_agent_context(conn)
            finally:
                pool.release(conn)
        else:
            pool.release(conn)


_current_agent_id: ContextVar[Optional[str]] = ContextVar("cx_oracle_agent_id", default=None)

_end_user_connections: Dict[tuple[int, str], oracledb.Connection] = {}
_end_user_lock = threading.Lock()
_end_user_generations: Dict[str, int] = {}
_revoked_end_users: set[str] = set()

_agent_eu_creds: Optional[Dict[str, str]] = None
_agent_eu_lock = threading.Lock()


def _load_agent_eu_creds() -> Dict[str, str]:
    global _agent_eu_creds
    with _agent_eu_lock:
        if _agent_eu_creds is not None:
            return _agent_eu_creds
        cfg = get_config()
        config_path = cfg.project_root / "agent_config.json"
        if not config_path.exists():
            raise FileNotFoundError(f"agent_config.json not found at {config_path}")
        from .connection_crypto import load_agent_config
        creds = load_agent_config(config_path)
        _agent_eu_creds = creds
        return _agent_eu_creds


def set_agent_context(agent_id: Optional[str]) -> None:
    _current_agent_id.set(agent_id)

def get_current_agent_id() -> Optional[str]:
    return _current_agent_id.get()


def _transaction_read_identity():
    cfg = get_config()
    credentials = _load_agent_eu_creds() if cfg.agent.mode == "agent" else None
    return connection_identity(cfg, get_current_agent_id(), credentials)


_transaction_reads = TransactionReads(_transaction_read_identity)

def _agent_id_to_end_user_name(agent_id: str) -> str:
    return agent_id.replace('-', '_').upper()

def _get_end_user_password(agent_id: str) -> Optional[str]:
    try:
        with get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT config_value FROM system_config WHERE config_key = :key",
                    {"key": f"end_user_pwd.{agent_id}"},
                )
                row = cur.fetchone()
                return row[0] if row else None
    except Exception:
        return None

def get_end_user_connection(agent_id: str) -> Optional[oracledb.Connection]:
    key = (threading.get_ident(), agent_id)
    cfg = get_config()
    if cfg.agent.mode == "agent":
        return _get_agent_mode_end_user_connection(agent_id)

    with _end_user_lock:
        if agent_id in _revoked_end_users:
            return None
        generation = _end_user_generations.setdefault(agent_id, 0)
        existing = _end_user_connections.get(key)
        if existing:
            try:
                with existing.cursor() as cur:
                    cur.execute("SELECT 1 FROM DUAL")
                return existing
            except Exception:
                try:
                    existing.close()
                except Exception:
                    pass
                _end_user_connections.pop(key, None)

    pwd = _get_end_user_password(agent_id)
    if not pwd:
        _logger.debug("No end user password for %s; denying independent connection", agent_id)
        return None

    eu_name = _agent_id_to_end_user_name(agent_id)
    db_cfg = cfg.database
    conn = None
    try:
        conn = oracledb.connect(user=eu_name, password=pwd, dsn=db_cfg.dsn)
        conn.inputtypehandler = _timestamp_input_type_handler
        with conn.cursor() as cur:
            cur.execute(f"ALTER SESSION SET CURRENT_SCHEMA = {cfg.database.user}")
        with _end_user_lock:
            if agent_id in _revoked_end_users or _end_user_generations.get(agent_id, 0) != generation:
                conn.close()
                return None
            _end_user_connections[key] = conn
        _logger.info("Created Deep Sec End User connection for %s (EU: %s)", agent_id, eu_name)
        return conn
    except oracledb.Error as e:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass
        _logger.debug("End User connection failed for %s (EU: %s): %s", agent_id, eu_name, e)
        return None


def _get_agent_mode_end_user_connection(agent_id: str) -> Optional[oracledb.Connection]:
    key = (threading.get_ident(), agent_id)
    with _end_user_lock:
        if agent_id in _revoked_end_users:
            return None
        generation = _end_user_generations.setdefault(agent_id, 0)
        existing = _end_user_connections.get(key)
        if existing:
            try:
                with existing.cursor() as cur:
                    cur.execute("SELECT 1 FROM DUAL")
                return existing
            except Exception:
                try:
                    existing.close()
                except Exception:
                    pass
                _end_user_connections.pop(key, None)

    try:
        cfg = get_config()
        creds = _load_agent_eu_creds()
        conn = oracledb.connect(
            user=creds["username"],
            password=creds["password"],
            dsn=creds["dsn"],
        )
        conn.inputtypehandler = _timestamp_input_type_handler
        with conn.cursor() as cur:
            cur.execute(f"ALTER SESSION SET CURRENT_SCHEMA = {cfg.database.user}")
        with _end_user_lock:
            if agent_id in _revoked_end_users or _end_user_generations.get(agent_id, 0) != generation:
                conn.close()
                return None
            _end_user_connections[key] = conn
        _logger.info("Created Agent-mode End User connection for %s (EU: %s)", agent_id, creds["username"])
        return conn
    except Exception as e:
        _logger.error("Agent-mode End User connection failed for %s: %s", agent_id, e)
        return None


def evict_agent_connections(agent_id: str, *, revoke: bool = False) -> dict:
    """Retire only this Agent's local connections, including in-flight installs.

    This does not claim to terminate other processes or external DB sessions.
    """
    with _end_user_lock:
        _end_user_generations[agent_id] = _end_user_generations.get(agent_id, 0) + 1
        if revoke:
            _revoked_end_users.add(agent_id)
        keys = [key for key in _end_user_connections if key[1] == agent_id]
        retired = [(key, _end_user_connections.pop(key)) for key in keys]
    closed = failed = 0
    for key, conn in retired:
        try:
            conn.close()
            closed += 1
        except Exception:
            failed += 1
            # Keep failed closes retryable, but never return them from the
            # normal (thread, Agent) cache lookup or overwrite a new connection.
            with _end_user_lock:
                _end_user_connections[(key[0], agent_id, "retired", id(conn))] = conn
    return {"closed": closed, "failed": failed}


def close_end_user_connections():
    with _end_user_lock:
        agents = set(_end_user_generations) | {key[1] for key in _end_user_connections}
    for agent_id in agents:
        evict_agent_connections(agent_id)

@contextmanager
def get_connection_for_agent(agent_id: Optional[str] = None):
    aid = agent_id or get_current_agent_id()
    cfg = get_config()
    if cfg.agent.mode == "agent":
        creds = _load_agent_eu_creds()
        configured_agent_id = creds.get("agent_id")
        if aid and configured_agent_id and aid != configured_agent_id:
            raise RuntimeError("Agent identity does not match agent_config.json")
        eu_conn = get_end_user_connection(configured_agent_id or aid or "agent")
        if not eu_conn:
            raise RuntimeError("No End User connection available in agent mode")
        try:
            yield eu_conn
        finally:
            pass
        return
    if aid:
        eu_conn = get_end_user_connection(aid)
        if not eu_conn:
            raise RuntimeError(f"End User connection unavailable for agent {aid}")
        try:
            yield eu_conn
        finally:
            pass
        return
    with get_connection() as conn:
        yield conn

def apply_agent_context(conn: oracledb.Connection, agent_id: Optional[str] = None) -> None:
    aid = agent_id or get_current_agent_id()
    if aid:
        try:
            with conn.cursor() as cur:
                cur.execute(f"BEGIN {get_config().database.user}.SET_AGENT_CONTEXT.set_agent_id(:aid); END;", {"aid": aid})
        except oracledb.Error as e:
            _logger.debug("SET_AGENT_CONTEXT.set_agent_id failed (Deep Sec not deployed?): %s", e)

def clear_agent_context(conn: oracledb.Connection) -> None:
    try:
        with conn.cursor() as cur:
            cur.execute(f"BEGIN {get_config().database.user}.SET_AGENT_CONTEXT.clear_context(); END;")
    except oracledb.Error as e:
        _logger.debug("SET_AGENT_CONTEXT.clear_context failed (Deep Sec not deployed?): %s", e)

def close_pool():
    global _pool
    close_end_user_connections()
    if _pool is not None:
        with _lock:
            if _pool is not None:
                _pool.close()
                _pool = None


def execute(sql: str, params: Optional[Dict[str, Any]] = None) -> int:
    sql = sql.replace("AI_NEW_ID()", "RAWTOHEX(SYS_GUID())")
    with get_connection_for_agent() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, params or {})
            conn.commit()
            return cur.rowcount


def execute_query(sql: str, params: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
    sql = sql.replace("AI_NEW_ID()", "RAWTOHEX(SYS_GUID())")
    with _transaction_reads.connection(get_connection_for_agent) as conn:
        with conn.cursor() as cur:
            cur.execute(sql, params or {})
            columns = [col[0].lower() for col in cur.description]
            return [dict(zip(columns, row)) for row in cur.fetchall()]


def execute_query_one(sql: str, params: Optional[Dict[str, Any]] = None) -> Optional[Dict[str, Any]]:
    rows = execute_query(sql, params)
    return rows[0] if rows else None


def execute_insert(sql: str, params: Optional[Dict[str, Any]] = None) -> str:
    sql = sql.replace("AI_NEW_ID()", "RAWTOHEX(SYS_GUID())")
    with get_connection_for_agent() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, params or {})
            conn.commit()
            return "ok"


def execute_insert_returning_id(sql: str, params: Optional[Dict[str, Any]] = None,
                                 id_column: str = "ENTITY_ID") -> str:
    sql = sql.replace("AI_NEW_ID()", "RAWTOHEX(SYS_GUID())")
    with get_connection_for_agent() as conn:
        with conn.cursor() as cur:
            new_id = cur.var(oracledb.STRING)
            params_with_return = dict(params or {})
            params_with_return["ret_id"] = new_id
            cur.execute(sql, params_with_return)
            conn.commit()
            val = new_id.getvalue()
            return val[0] if isinstance(val, list) else val


_BATCH_SIZE = 100


def _execute_many_cursor(cur, sql, params_list) -> int:
    """Use bounded array DML, retaining exact timestamps and large text binds."""
    sql = sql.replace("AI_NEW_ID()", "RAWTOHEX(SYS_GUID())")
    total = 0
    for start in range(0, len(params_list), _BATCH_SIZE):
        chunk = params_list[start:start + _BATCH_SIZE]
        sizes = {}
        for params in chunk:
            for name, value in params.items():
                if isinstance(value, datetime) and value.tzinfo is None:
                    sizes[name] = oracledb.DB_TYPE_TIMESTAMP
                elif isinstance(value, str):
                    if len(value.encode('utf-8')) > 32767:
                        sizes[name] = oracledb.DB_TYPE_CLOB
                    elif sizes.get(name) != oracledb.DB_TYPE_CLOB:
                        sizes[name] = max(sizes.get(name, 1), len(value), 1)
        if sizes:
            cur.setinputsizes(**sizes)
        # Default batcherrors=False makes a partial error fail the transaction.
        cur.executemany(sql, chunk)
        total += max(cur.rowcount, 0)
        logger.debug("batch_dml method=oracle_array_dml rows=%d", len(chunk))
    return total


def execute_many(sql: str, params_list: List[Dict[str, Any]]) -> int:
    if not params_list:
        return 0
    with get_connection_for_agent() as conn:
        try:
            with conn.cursor() as cur:
                total = _execute_many_cursor(cur, sql, params_list)
            conn.commit()
            return total
        except Exception:
            conn.rollback()
            raise


def execute_transaction(statements: List[tuple[str, Optional[Dict[str, Any]]]]) -> int:
    """Execute a group of statements atomically on one schema-owner session."""
    return sum(execute_transaction_result(statements))


def execute_transaction_result(statements: List[tuple[str, Optional[Dict[str, Any]]]]) -> List[int]:
    """Execute statements atomically and return each statement row count."""
    with get_connection_for_agent() as conn:
        try:
            with conn.cursor() as cur:
                counts = []
                for sql, params in statements:
                    sql = sql.replace("AI_NEW_ID()", "RAWTOHEX(SYS_GUID())")
                    cur.execute(sql, params or {})
                    counts.append(max(cur.rowcount, 0))
            conn.commit()
            return counts
        except Exception:
            conn.rollback()
            raise


class _Transaction:
    """Small DB-API transaction facade shared by Graph Runtime."""

    def __init__(self, conn):
        self.conn = conn
        self.cursor = conn.cursor()

    def execute(self, sql: str, params: Optional[Dict[str, Any]] = None) -> int:
        self.cursor.execute(sql.replace("AI_NEW_ID()", "RAWTOHEX(SYS_GUID())"), params or {})
        return max(self.cursor.rowcount, 0)

    def execute_many(self, sql: str, params_list: List[Dict[str, Any]]) -> int:
        if not params_list:
            return 0
        # Isolate explicit bind sizing from later reads on the transaction cursor.
        with self.conn.cursor() as cur:
            return _execute_many_cursor(cur, sql, params_list)

    def query(self, sql: str, params: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
        self.cursor.execute(sql.replace("AI_NEW_ID()", "RAWTOHEX(SYS_GUID())"), params or {})
        columns = [col[0].lower() for col in self.cursor.description]
        return [dict(zip(columns, row)) for row in self.cursor.fetchall()]

    def query_one(self, sql: str, params: Optional[Dict[str, Any]] = None) -> Optional[Dict[str, Any]]:
        rows = self.query(sql, params)
        return rows[0] if rows else None

    def close(self) -> None:
        self.cursor.close()


def execute_transaction_callback(callback):
    """Run a callback with query and write access on one atomic connection."""
    with get_connection_for_agent() as conn:
        tx = _Transaction(conn)
        try:
            with _transaction_reads.bind(conn):
                result = callback(tx)
                conn.commit()
                return result
        except Exception:
            conn.rollback()
            raise
        finally:
            tx.close()


def execute_plsql(plsql: str, params: Optional[Dict[str, Any]] = None) -> Any:
    with get_connection_for_agent() as conn:
        with conn.cursor() as cur:
            cur.execute(plsql, params or {})
            conn.commit()
            if cur.description:
                columns = [col[0].lower() for col in cur.description]
                rows = cur.fetchall()
                if len(rows) == 1 and len(columns) == 1:
                    return rows[0][0]
                return [dict(zip(columns, row)) for row in rows]
            return None


def _sanitize_json(obj):
    if isinstance(obj, dict):
        return {k: _sanitize_json(v) for k, v in obj.items()}
    elif isinstance(obj, list):
        return [_sanitize_json(i) for i in obj]
    elif isinstance(obj, Decimal):
        return int(obj) if obj == obj.to_integral_value() else float(obj)
    return obj


def sanitize_row(d):
    if not isinstance(d, dict):
        return d
    result = {}
    for k, v in d.items():
        if isinstance(v, dict):
            result[k] = _sanitize_json(v)
        elif isinstance(v, list):
            result[k] = [_sanitize_json(i) for i in v]
        else:
            result[k] = v
    return result
