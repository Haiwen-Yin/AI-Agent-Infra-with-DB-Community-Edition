from pathlib import Path
from types import SimpleNamespace as NS

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

import web_app
from lib import operations_inspection as inspect


def test_certificate_check_matches_restart_requirements(tmp_path, monkeypatch):
    tls = inspect.site_tls
    monkeypatch.setenv("CX_SITE_TLS_DIR", str(tmp_path / "tls"))
    monkeypatch.setattr(inspect.connection, "DATABASE_DIALECT", "pg")
    monkeypatch.setattr(inspect.connection, "_pool", None, raising=False)
    monkeypatch.setattr(inspect, "database_checks", lambda *_: {"identity": {"state": "ok"}})
    offline = NS(api_url="")
    monkeypatch.setattr(inspect, "get_config", lambda: NS(database=None, llm=offline, embedding=offline))

    def certificate():
        return inspect.collect()["checks"]["certificate"]

    assert certificate()["state"] == "unconfigured"
    info = tls.configure("auto", "agent.example.org", 8443, days=7)
    assert certificate() == {"state": "warning", "expires": info["expires"]}
    key = Path(tls.config()["key"])
    key.chmod(0o644)
    assert certificate() == {"state": "invalid"}
    key.chmod(0o600)
    assert certificate()["state"] == "warning"
    key.rename(key.with_suffix(".saved"))
    assert certificate() == {"state": "invalid"}
    assert not key.exists()
    tls.configure("auto", "agent.example.org", 8443, replace=True)
    assert certificate()["state"] == "ok"


def test_access_is_checked_before_inspection(monkeypatch):
    app = FastAPI()
    app.add_api_route("/inspect", web_app.platform_inspection)
    calls = []
    monkeypatch.setattr(inspect, "snapshot", lambda: calls.append(True) or {"checks": {}})
    app.dependency_overrides[web_app.require_csrf] = lambda: {"principal_id": "viewer"}
    monkeypatch.setattr(web_app.identity_api, "effective_access", lambda *_: {"decision": "DENY"})
    with TestClient(app) as client:
        assert client.get("/inspect").status_code == 403
        assert not calls
        monkeypatch.setattr(web_app.identity_api, "effective_access", lambda *_: {"decision": "ALLOW"})
        r = client.get("/inspect")
        assert r.headers["cache-control"] == "private, no-store" and len(calls) == 1


def test_anonymous_never_collects(monkeypatch):
    app = FastAPI()
    app.add_api_route("/inspect", web_app.platform_inspection)
    monkeypatch.setattr(inspect, "snapshot", lambda: pytest.fail("anonymous request ran inspection"))
    with TestClient(app) as client:
        assert client.get("/inspect").status_code in (401, 403)


def test_recovery_after_failed_probe(monkeypatch):
    monkeypatch.setattr(inspect, "_cached", None)
    monkeypatch.setattr(inspect, "_checked", 0.0)
    def failed():
        raise RuntimeError("secret")
    monkeypatch.setattr(inspect, "collect", failed)
    assert inspect.snapshot() == {"state": "unknown"}
    monkeypatch.setattr(inspect, "collect", lambda: {"checks": {"identity": {"state": "ok"}}})
    assert inspect.snapshot()["checks"]["identity"]["state"] == "ok"


def test_diagnostic_layers(monkeypatch):
    cfg = NS(dbname="expected", user="owner")
    def wrong_target(sql, params):
        assert "db_name" in sql
        return dict(db_name="other", db_user="owner")
    assert inspect.database_checks(cfg, "pg", wrong_target) == {"identity": {"state":"wrong_target"}}
    def rejected(sql, params):
        error = RuntimeError("secret")
        error.pgcode = "28P01"
        raise error
    assert inspect.database_checks(cfg, "pg", rejected) == {"identity": {"state":"authentication"}}
    def timeout(endpoint, timeout):
        assert endpoint == ("example.invalid", 443) and timeout == 1
        raise TimeoutError()
    monkeypatch.setattr(inspect.socket, "create_connection", timeout)
    assert inspect.transport("https://example.invalid/model") == "timeout"
    assert inspect.transport("") == "unconfigured"


@pytest.mark.parametrize("engine", ["pg","oracle","yashandb"])
def test_read_only_scope_and_growth(engine, monkeypatch):
    monkeypatch.setattr(inspect,"_sample",None)
    cfg = NS(dbname="selected", dsn="host:123/selected", user="owner")
    size = 100
    def query(sql, params):
        assert sql.startswith("SELECT ")
        if "db_name" in sql:
            return dict(db_name="selected",db_user="owner")
        if "size_bytes" in sql:
            return dict(size_bytes=size)
        if "peak_pct" in sql:
            return dict(peak_pct=90)
        if "terminal_count" in sql:
            return dict(step_count=10,terminal_count=0,unfinished=0)
        if "indexes_found" in sql:
            return dict(indexes_found=2,invalid_count=1)
        raise PermissionError("private")
    result = inspect.database_checks(cfg, engine, query)
    assert "delta_bytes" not in result["capacity"]
    assert result["objects"] == {"state":"denied"}
    assert result["migration"]["state"] == "check_ledger"
    assert result["vector"]["state"] == "warning"
    assert result["quota"]["state"] == ("warning" if engine=="oracle" else "not_applicable")
    size = 120
    assert inspect.database_checks(cfg, engine, query)["capacity"]["delta_bytes"] == 20
    cfg.user = "other"
    assert inspect.database_checks(cfg, engine, query) == {"identity":{"state":"wrong_account"}}


def test_failure_and_pool_pressure():
    assert inspect.failure(ConnectionRefusedError()) == "refused"
    assert inspect.failure(TimeoutError()) == "timeout"
    assert inspect.failure(RuntimeError("secret")) == "unknown"
    assert inspect.pool_state(NS(busy=2,max=2),"oracle")["state"] == "busy"
    assert inspect.pool_state(NS(closed=True),"pg")["state"] == "closed"


def test_single_flight_and_reuse(monkeypatch):
    calls = []
    monkeypatch.setattr(inspect, "_cached", None)
    monkeypatch.setattr(inspect, "_checked", 0.0)
    monkeypatch.setattr(inspect, "collect", lambda: calls.append(1) or {"checks":{}})
    with inspect._lock:
        assert inspect.snapshot() == {"state":"busy"}
    assert inspect.snapshot() == inspect.snapshot() == {"checks":{}}
    assert calls == [1]
