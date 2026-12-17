"""Exercise lease ownership with real SQL predicates and a bounded database."""
import sqlite3
from datetime import datetime
from types import SimpleNamespace
import pytest

try:
    from shared.lib import graph_scheduler as scheduler, platform_agent_pool as pool
except ModuleNotFoundError:
    from lib import graph_scheduler as scheduler, platform_agent_pool as pool


@pytest.fixture
def database(monkeypatch):
    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    db.executescript("""
        CREATE TABLE GRAPH_SCHEDULER_LEASES (lease_id TEXT PRIMARY KEY, group_id TEXT UNIQUE,
          scheduler_id TEXT, node_id TEXT, fencing_token INTEGER, status TEXT,
          expires_at TEXT, created_at TEXT, updated_at TEXT);
        CREATE TABLE CX_PLATFORM_MAINTENANCE_TASKS (task_id TEXT PRIMARY KEY, status TEXT,
          postflight_json TEXT, evidence_json TEXT, lease_expires_at TEXT, updated_at TEXT,
          lease_owner TEXT, fencing_token INTEGER);
    """)

    def query(sql, params):
        result = db.execute(sql, params).fetchone()
        if result is None:
            return None
        values = dict(result)
        if values.get("expires_at"):
            values["expires_at"] = datetime.fromisoformat(values["expires_at"])
        return values

    def execute(sql, params):
        return db.execute(sql, {k: v.isoformat(" ") if isinstance(v, datetime) else v
                                for k,v in params.items()}).rowcount

    tx = SimpleNamespace(query_one=query, execute=execute)
    monkeypatch.setattr(pool.connection, "DATABASE_DIALECT", "pg", raising=False)
    monkeypatch.setattr(pool.connection, "execute_transaction_callback", lambda fn: fn(tx))
    monkeypatch.setattr(pool.connection, "execute_query_one", query)
    monkeypatch.setattr(pool.connection, "execute", execute)
    monkeypatch.setattr(pool.identity_api, "_audit", lambda *a: None)
    yield db
    db.close()


@pytest.mark.parametrize("successor", ["first", "second"])
def test_reacquisition_after_expiry_invalidates_original(database, successor):
    a = scheduler.acquire_scheduler_lease("first", "test")
    assert scheduler.acquire_scheduler_lease("second", "test") is None
    renewed = scheduler.acquire_scheduler_lease("first", "test")
    assert renewed["fencing_token"] == a["fencing_token"]
    database.execute("UPDATE graph_scheduler_leases SET expires_at='2000-01-01 00:00:00'")
    b = scheduler.acquire_scheduler_lease(successor, "test")
    assert b["fencing_token"] > a["fencing_token"]
    assert not scheduler.verify_scheduler_lease(a["lease_id"], "first", a["fencing_token"])
    assert not scheduler.release_scheduler_lease(a["lease_id"], "first", a["fencing_token"])
    assert scheduler.verify_scheduler_lease(b["lease_id"], successor, b["fencing_token"])


def test_expired_maintenance_cannot_publish_before_takeover(database):
    database.execute("INSERT INTO cx_platform_maintenance_tasks(task_id,status,lease_owner,fencing_token,lease_expires_at) "
                     "VALUES('work','EXECUTING','old',7,'2000-01-01 00:00:00')")
    with pytest.raises(pool.AgentPoolError):
        pool.complete_maintenance_task("old","work",7,{"result":"late"})
    assert database.execute("SELECT postflight_json FROM cx_platform_maintenance_tasks").fetchone()[0] is None
    database.execute("UPDATE cx_platform_maintenance_tasks SET lease_owner='new',fencing_token=8,lease_expires_at='2099-01-01 00:00:00'")
    assert pool.complete_maintenance_task("new","work",8,{"result":"once"})["status"] == "COMPLETED"
    with pytest.raises(pool.AgentPoolError):
        pool.complete_maintenance_task("new","work",8,{"result":"duplicate"})
