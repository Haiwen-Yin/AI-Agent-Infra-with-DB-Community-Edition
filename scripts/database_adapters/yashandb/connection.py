"""AI Agent Infra v5.1.3 - Community Edition - Database Connection Pool Manager

Unified yaspy connection pool with bind-variable support.
Replaces all deploy_yashandb.py subprocess calls with direct yaspy access.
Includes Deep Data Security context management.
Supports Admin/Agent separation modes (standalone, admin, agent).
"""

import json
import hashlib
import yaspy
DATABASE_DIALECT = "yashandb"
# Migration 101 preserves the initial attempt deadline. Renew only the live lease.
TASK_ATTEMPT_LEASE_IMMUTABLE = True


def utc_wall_clock_expression() -> str:
    """A fresh UTC wall clock after row-lock waits."""
    return "SYS_EXTRACT_UTC(SYSTIMESTAMP)"


def session_timestamp_utc_expression(timestamp_sql: str) -> str:
    """Attach the session timezone before projecting a naive TIMESTAMP."""
    return "SYS_EXTRACT_UTC(FROM_TZ(CAST(" + timestamp_sql + " AS TIMESTAMP), SESSIONTIMEZONE))"


def scalar_select_suffix() -> str:
    return " FROM " + "DU" + "AL"


def database_version_observation() -> str:
    # Some deployments deliberately hide this view from application users.
    # The diagnostics service reports unavailable metadata without widening SQL grants.
    try:
        row = execute_query_one('SELECT BANNER AS VERSION FROM V$VERSION', {})
    except yaspy.DatabaseError:
        row = execute_query_one('SELECT VERSION FROM V$INSTANCE', {})
    return str(row['version']) if row else ''


def merge_scalar_suffix() -> str:
    """Return the YashanDB-compatible suffix for a dialect-neutral MERGE source."""
    return " FROM " + "DU" + "AL"
import threading
from contextvars import ContextVar
import logging
from contextlib import contextmanager
from decimal import Decimal
from pathlib import Path
from typing import Any, Dict, List, Optional

from .config import get_config, DatabaseConfig, AgentModeConfig
from lib.transaction_reads import TransactionReads, connection_identity

_logger = logging.getLogger(__name__)

logger = logging.getLogger(__name__)

# yaspy handles LOBs natively

class _YashanPool(list):
    """Bound both live sessions and idle sessions, including concurrent growth."""

    def __init__(self, min_size: int, max_size: int):
        super().__init__()
        if not 0 <= min_size <= max_size or max_size < 1:
            raise ValueError("Connection pool requires 0 <= min <= max and max >= 1")
        self.min = min_size
        self.max = max_size
        self.condition = threading.Condition()
        self.total = 0
        self.closed = False
        self.borrowers = {}

    def acquire(self, connect):
        owner = threading.get_ident()
        with self.condition:
            if not self and self.total >= self.max and self.borrowers.get(owner):
                # Nested transaction reads already reuse their bound connection.
                # Other nested scopes need independent transactions: never share
                # their session or wait for a slot this thread itself must return.
                raise RuntimeError("Nested YashanDB connection request exhausted the pool")
            if not self.condition.wait_for(
                lambda: self.closed or bool(self) or self.total < self.max, timeout=30
            ):
                raise TimeoutError("Timed out waiting for a YashanDB connection")
            if self.closed:
                raise RuntimeError("YashanDB connection pool is closed")
            if self:
                conn = self.pop()
            else:
                # Creation is serialized so failures cannot leave phantom slots.
                conn = connect()
                self.total += 1
            self.borrowers[owner] = self.borrowers.get(owner, 0) + 1
            return conn, owner

    def release(self, conn, owner):
        reusable = True
        try:
            # Committed writes stay committed; unfinished/error transactions must
            # never become visible to the next borrower of this session.
            conn.rollback()
        except Exception:
            reusable = False
        with self.condition:
            self.borrowers[owner] -= 1
            if not self.borrowers[owner]:
                del self.borrowers[owner]
            if reusable and not self.closed:
                self.append(conn)
            else:
                self.total -= 1
                _close_connection(conn)
            self.condition.notify_all()

    def close(self):
        with self.condition:
            self.closed = True
            while self:
                _close_connection(self.pop())
                self.total -= 1
            # Checked-out sessions are closed on return, never under an active
            # cursor. Waiters wake and fail against this retired pool generation.
            self.condition.notify_all()


def _close_connection(conn):
    try:
        conn.close()
    except Exception:
        pass


_pool: Optional[_YashanPool] = None
_lock = threading.Lock()


def _init_pool(cfg: DatabaseConfig) -> _YashanPool:
    pool = _YashanPool(cfg.pool_min, cfg.pool_max)
    # Bind new sessions to this pool's configuration, even if config is reloaded.
    pool.connect = lambda: yaspy.Connection(user=cfg.user, password=cfg.password, dsn=cfg.dsn)
    try:
        for _ in range(cfg.pool_min):
            pool.append(pool.connect())
            pool.total += 1
    except BaseException:
        pool.close()
        raise
    return pool


def get_pool() -> list:
    global _pool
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
    conn, owner = pool.acquire(pool.connect)
    try:
        yield conn
    finally:
        pool.release(conn, owner)


_current_agent_id: ContextVar[Optional[str]] = ContextVar("cx_yashandb_agent_id", default=None)

_end_user_connections: Dict[tuple[int, str], yaspy.Connection] = {}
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
    return "AIA_" + hashlib.sha256(agent_id.encode("utf-8")).hexdigest()[:24].upper()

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

def get_end_user_connection(agent_id: str) -> Optional[yaspy.Connection]:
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
        conn = yaspy.Connection(user=eu_name, password=pwd, dsn=db_cfg.dsn)
        with conn.cursor() as cur:
            cur.execute(f"ALTER SESSION SET CURRENT_SCHEMA = {cfg.database.user}")
        with _end_user_lock:
            if agent_id in _revoked_end_users or _end_user_generations.get(agent_id, 0) != generation:
                conn.close()
                return None
            _end_user_connections[key] = conn
        _logger.info("Created Deep Sec End User connection for %s (EU: %s)", agent_id, eu_name)
        return conn
    except Exception as e:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass
        _logger.debug("End User connection failed for %s (EU: %s): %s", agent_id, eu_name, e)
        return None


def _get_agent_mode_end_user_connection(agent_id: str) -> Optional[yaspy.Connection]:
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
        conn = yaspy.Connection(
            user=creds["username"],
            password=creds["password"],
            dsn=creds["dsn"],
        )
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
    """Retire this Agent locally; no claim about external database sessions."""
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

def apply_agent_context(conn: yaspy.Connection, agent_id: Optional[str] = None) -> None:
    aid = agent_id or get_current_agent_id()
    if aid:
        try:
            with conn.cursor() as cur:
                cur.execute(f"BEGIN {get_config().database.user}.SET_AGENT_CONTEXT.set_agent_id(:aid); END;", {"aid": aid})
        except Exception as e:
            _logger.debug("SET_AGENT_CONTEXT.set_agent_id failed (Deep Sec not deployed?): %s", e)

def clear_agent_context(conn: yaspy.Connection) -> None:
    try:
        with conn.cursor() as cur:
            cur.execute(f"BEGIN {get_config().database.user}.SET_AGENT_CONTEXT.clear_context(); END;")
    except Exception as e:
        _logger.debug("SET_AGENT_CONTEXT.clear_context failed (Deep Sec not deployed?): %s", e)

def close_pool():
    global _pool
    close_end_user_connections()
    with _lock:
        pool, _pool = _pool, None
        if pool is not None:
            pool.close()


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
            new_id = cur.var(yaspy.CHAR)
            params_with_return = dict(params or {})
            params_with_return["ret_id"] = new_id
            cur.execute(sql, params_with_return)
            conn.commit()
            val = new_id.getvalue()
            return val[0] if isinstance(val, list) else val


_BATCH_SIZE = 100
# Application routing ceiling, not a claim about yaspy's maximum bind size.
# Mixed arrays with a large text value have lost both text and NULL indicators
# in native validation. Send those rows individually before attempting any DML.
_ARRAY_TEXT_BYTES = 32767


def _array_dml_segments(chunk):
    start = 0
    for index, row in enumerate(chunk):
        if any(isinstance(value, str) and len(value.encode('utf-8')) > _ARRAY_TEXT_BYTES
               for value in row.values()):
            if start < index:
                for segment in _null_safe_array_segments(chunk[start:index]):
                    yield True, segment
            yield False, row
            start = index + 1
    if start < len(chunk):
        for segment in _null_safe_array_segments(chunk[start:]):
            yield True, segment


def _null_safe_array_segments(chunk):
    """Avoid yaspy inferring a later type over a segment's initial NULL bind."""
    start = 0
    first_nulls = {name for name, value in chunk[0].items() if value is None}
    for index, row in enumerate(chunk[1:], 1):
        if any(row.get(name) is not None for name in first_nulls):
            yield chunk[start:index]
            start = index
            first_nulls = {name for name, value in row.items() if value is None}
    yield chunk[start:]


def _execute_many_cursor(cur, sql, params_list) -> int:
    sql = sql.replace("AI_NEW_ID()", "RAWTOHEX(SYS_GUID())")
    total = 0
    native = callable(getattr(cur, 'executemany', None))
    for start in range(0, len(params_list), _BATCH_SIZE):
        chunk = params_list[start:start + _BATCH_SIZE]
        if native:
            for array, segment in _array_dml_segments(chunk):
                if array:
                    cur.executemany(sql, segment)
                    logger.debug("batch_dml method=yaspy_array_dml rows=%d", len(segment))
                else:
                    # Native checks found array-to-scalar failure with the
                    # identical statement object. Preserve the exact SQL text
                    # but supply a fresh string for the scalar operation.
                    cur.execute(sql.encode('utf-8').decode('utf-8'), segment)
                    logger.debug("batch_dml method=serial_large_text rows=1")
                total += max(cur.rowcount, 0)
        else:
            # Older drivers may lack array DML. Never call this a native batch.
            logger.warning("batch_dml method=serial_fallback reason=driver_missing_executemany rows=%d", len(chunk))
            for params in chunk:
                cur.execute(sql, params)
                total += max(cur.rowcount, 0)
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
