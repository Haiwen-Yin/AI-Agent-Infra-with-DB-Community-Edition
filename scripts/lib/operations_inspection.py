"""Bounded, read-only operator checks. No secrets, bodies, or generation requests."""
from datetime import datetime, timezone
import socket
import threading
import time
from urllib.parse import urlsplit

from . import connection, site_tls
from .config import get_config

_PG_INDEX = """SELECT count(*) AS indexes_found,
 count(*) FILTER (WHERE NOT i.indisvalid OR NOT i.indisready) AS invalid_count
 FROM pg_index i JOIN pg_class c ON i.indexrelid=c.oid
 JOIN pg_am am ON c.relam=am.oid JOIN pg_namespace n ON n.oid=c.relnamespace
 WHERE n.nspname='public' AND """
_NATIVE_INDEX = """SELECT COUNT(*) AS indexes_found,
 SUM(CASE WHEN STATUS IN ('INVALID','UNUSABLE','FAILED') THEN 1 ELSE 0 END) AS invalid_count
 FROM USER_INDEXES WHERE """
_QUERIES = {
    "pg": {
        "identity": "SELECT current_database() AS db_name,current_user AS db_user",
        "capacity": "SELECT pg_database_size(current_database()) AS size_bytes",
        "objects": "SELECT COUNT(*) AS invalid_count FROM pg_index i JOIN pg_class c ON c.oid=i.indexrelid "
                   "JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='public' AND NOT i.indisvalid",
        "vector": _PG_INDEX + "am.amname IN ('ivfflat','hnsw')",
        "text": _PG_INDEX + "am.amname IN ('gin','gist') AND strpos(pg_get_indexdef(i.indexrelid),'search_vector')>0",
    },
    "native": {
        "identity": "SELECT SYS_CONTEXT('USERENV','CON_NAME') AS db_name, USER AS db_user FROM DUAL",
        "capacity": "SELECT SUM(BYTES) AS size_bytes FROM USER_SEGMENTS",
        "quota": "SELECT MAX(CASE WHEN MAX_BYTES>0 THEN 100*BYTES/MAX_BYTES END) AS peak_pct FROM USER_TS_QUOTAS",
        "objects": "SELECT COUNT(*) AS invalid_count FROM USER_OBJECTS WHERE STATUS='INVALID'",
        "vector": _NATIVE_INDEX + "(INDEX_TYPE LIKE '%VECTOR%' OR INDEX_TYPE LIKE '%HNSW%')",
        "text": _NATIVE_INDEX + "INDEX_TYPE='SEARCH'",
    },
}
_MIGRATION = """SELECT COUNT(*) AS step_count,
 SUM(CASE WHEN STATUS IN ('FAILED','RUNNING') THEN 1 ELSE 0 END) AS unfinished,
 SUM(CASE WHEN STEP_NAME=:terminal AND STATUS='APPLIED' THEN 1 ELSE 0 END) AS terminal_count
 FROM AI_SCHEMA_MIGRATION_STEPS"""
_lock = threading.Lock()
_cached = None
_checked = 0.0
_sample = None


def failure(exc):
    sqlstate = str(getattr(exc, "pgcode", ""))
    code = getattr(exc.args[0], "code", None) if exc.args else None
    if sqlstate == "42501" or code == 1031 or isinstance(exc, PermissionError):
        return "denied"
    if sqlstate.startswith("28") or code in (1017, 28000):
        return "authentication"
    if isinstance(exc, (TimeoutError, socket.timeout)):
        return "timeout"
    if isinstance(exc, ConnectionRefusedError):
        return "refused"
    if isinstance(exc, socket.gaierror):
        return "dns"
    if "pool is busy" in str(exc).lower() or "DPY-4005" in str(exc):
        return "busy"
    return "unknown"


def transport(address):
    if not address:
        return "unconfigured"
    try:
        url = urlsplit(address)
        if url.scheme not in ("http", "https") or not url.hostname:
            return "unknown"
        with socket.create_connection((url.hostname, url.port or (443 if url.scheme == "https" else 80)), timeout=1):
            return "tcp_only"
    except (ValueError, OSError) as exc:
        return failure(exc)


def pool_state(pool, engine):
    if pool is None:
        return {"state": "unobserved"}
    if getattr(pool, "closed", False):
        return {"state": "closed"}
    if engine == "pg":
        used, limit = len(pool._used), pool.maxconn
    elif engine == "oracle":
        used, limit = pool.busy, pool.max
    else:
        used, limit = pool.total - len(pool), pool.max
    return {"state": "busy" if used >= limit else "ok", "used": used, "limit": limit}


def _measurement(name, row, key):
    global _sample
    item = {"state": "ok"}
    if name == "capacity":
        size = int(row["size_bytes"])
        item.update(size_bytes=size)
        now = time.monotonic()
        if _sample and _sample[0] == key:
            item.update(delta_bytes=size-_sample[1], interval_seconds=int(now-_sample[2]))
        _sample = key, size, now
    elif name == "quota":
        if row["peak_pct"] is None:
            item["state"] = "unobserved"
        else:
            pct = round(float(row["peak_pct"]), 2)
            item.update(state="warning" if pct >= 85 else "ok", peak_pct=pct)
    elif name == "migration":
        if not row["terminal_count"] or row["unfinished"]:
            item["state"] = "check_ledger"
        item.update(steps=int(row["step_count"]))
    else:
        invalid = int(row["invalid_count"] or 0)
        item.update(invalid=invalid)
        if name in ("text", "vector"):
            item.update(found=int(row["indexes_found"]))
            if not item["found"]:
                item["state"] = "unobserved"
        if invalid:
            item["state"] = "warning"
    return item


def database_checks(cfg, engine, query):
    pg = engine == "pg"
    sql = dict(_QUERIES["pg" if pg else "native"])
    if engine == "yashandb":
        sql.pop("quota")
    if engine == "oracle":
        sql["text"] = _NATIVE_INDEX + "INDEX_TYPE='DOMAIN' AND ITYP_NAME IN ('CONTEXT','CTXCAT')"
    checks = {}
    expected = cfg.dbname if pg else cfg.dsn.rsplit("/", 1)[-1]
    try:
        identity = query(sql["identity"], {})
    except Exception as exc:
        return {"identity": {"state": failure(exc)}}
    if not expected or not identity or str(identity["db_name"]).casefold() != expected.casefold():
        return {"identity": {"state": "wrong_target"}}
    if str(identity["db_user"]).casefold() != cfg.user.casefold():
        return {"identity": {"state": "wrong_account"}}
    checks["identity"] = {"state": "ok"}
    terminal = ("134" if pg else "132") + "_v5_1_4_channel_reads"
    for name, statement in dict(sql, migration=_MIGRATION).items():
        if name == "identity":
            continue
        try:
            row = query(statement, {"terminal": terminal} if name == "migration" else {})
            checks[name] = _measurement(name, row, (engine, expected, cfg.user))
        except Exception as exc:
            checks[name] = {"state": failure(exc)}
    if pg or engine == "yashandb":
        checks["quota"] = {"state": "not_applicable"}
    return checks


def collect():
    cfg = get_config()
    engine = "pg" if connection.DATABASE_DIALECT == "postgresql" else connection.DATABASE_DIALECT
    if engine not in ("pg", "oracle", "yashandb"):
        raise ValueError("Unknown database adapter")
    checks = {}
    try:
        tls = site_tls.check(site_tls.config())
        state = {"unconfigured": "unconfigured", "proxy": "proxy"}.get(tls["mode"], "ok")
        checks["certificate"] = {"state": "warning" if tls.get("renew_soon") else state,
                                 "expires": tls.get("expires")}
    except Exception:
        checks["certificate"] = {"state": "invalid"}
    try:
        checks["pool"] = pool_state(getattr(connection, "_pool", None), engine)
    except Exception as exc:
        checks["pool"] = {"state": failure(exc)}
    checks.update(database_checks(cfg.database, engine, connection.execute_query_one))
    if checks["identity"]["state"] == "ok":
        checks["listener"] = {"state": "ok"}
    else:
        db = cfg.database
        endpoint = f"{db.host}:{db.port}" if engine == "pg" else db.dsn.split("/", 1)[0]
        checks["listener"] = {"state": transport("http://" + endpoint)}
    checks["llm"] = {"state": transport(cfg.llm.api_url)}
    checks["embedding"] = {"state": transport(cfg.embedding.api_url)}
    retention = getattr(getattr(cfg, "enterprise", None), "audit_log_retention_days", None)
    checks["audit"] = {"state": "configured" if retention else "unconfigured", "days": retention}
    checks["tasks"] = {"state": "unobserved"}
    return dict(engine=engine, checked_at=datetime.now(timezone.utc).isoformat(), checks=checks)


def snapshot():
    """One in-flight observation per process. Never start a retry behind a hung driver."""
    global _cached, _checked
    if not _lock.acquire(blocking=False):
        return {"state": "busy"}
    if _cached and time.monotonic() - _checked < 30:
        _lock.release()
        return _cached
    result = {}
    def run():
        global _cached, _checked
        try:
            result.update(collect())
            _cached, _checked = result, time.monotonic()
        except Exception:
            result.update(state="unknown")
        finally:
            _lock.release()

    worker = threading.Thread(target=run, daemon=True, name="operator-inspection")
    try:
        worker.start()
    except RuntimeError:
        _lock.release()
        raise
    worker.join(8)
    return {"state": "timeout"} if worker.is_alive() else result
