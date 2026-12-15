from pathlib import Path

import pytest

try:
    from shared.lib import model_usage_api, monitor_api, task_plan_api
except ModuleNotFoundError:  # generated edition
    from lib import model_usage_api, monitor_api, task_plan_api


def _definition():
    return {
        "definition_id": "OPS",
        "version": 3,
        "config": {"widgets": ["agent_overview", "runtime", "model_usage"]},
        "scope": {"organization_id": "ORG_A", "security_domain_id": "DOM_A"},
    }


def test_native_overview_counts_apply_agent_population(monkeypatch):
    calls = []
    monkeypatch.setattr(monitor_api, "execute_query_one",
                        lambda sql, params: calls.append((sql, params)) or {"cnt": 0})
    monkeypatch.setattr(model_usage_api.identity_api,
                        "effective_access", lambda *_: {"decision": "ALLOW"})
    monitor_api.get_system_overview("VIEWER", _definition()["scope"])
    native = [(sql, params) for sql, params in calls if "CX_NATIVE_AGENTS" in sql]
    assert len(native) == 3
    for sql, params in native:
        assert "wdm.PRINCIPAL_ID=n.AGENT_ID" in sql and "war.AGENT_ID=n.AGENT_ID" in sql
        assert params == {"wallboard_org": "ORG_A", "wallboard_domain": "DOM_A"}


@pytest.mark.parametrize("section,condition", [
    ("knowledge", "CONTEXT_RETRIEVAL_OBSERVED"),
    ("compliance", "e.OUTCOME IN ('DENY','DENIED')"),
    ("graph_runs", "GRAPH_RUNS"),
])
def test_activity_population_agrees_and_rechecks_grants(monkeypatch, section, condition):
    definition = _definition()
    calls = []
    denied = set()
    monkeypatch.setattr(model_usage_api.identity_api, "effective_access",
                        lambda _, action: {"decision": "DENY" if action in denied else "ALLOW"})
    monkeypatch.setattr(model_usage_api.model_governance_api, "resolve_wallboard_definition",
                        lambda *_: definition)
    monkeypatch.setattr(model_usage_api.connection, "execute_query_one",
                        lambda sql, params: calls.append((sql, params)) or {"cnt": 1})
    monkeypatch.setattr(model_usage_api.connection, "execute_query",
                        lambda sql, params: calls.append((sql, params)) or [{"record_id": "K1"}])
    with pytest.raises(PermissionError):
        model_usage_api.wallboard_drilldown("VIEWER", section)
    definition["config"]["widgets"].append(section)
    assert model_usage_api._activity("VIEWER", definition, section) == 1
    assert model_usage_api.wallboard_drilldown("VIEWER", section)["items"] == [{"record_id": "K1"}]
    assert calls[0][0].split(" FROM ", 1)[1] == calls[1][0].split(" FROM ", 1)[1].split(" ORDER BY ")[0]
    for sql, params in calls:
        assert condition in sql and "DETAIL_JSON" not in sql and "REASON" not in sql
        assert params["wallboard_org"] == "ORG_A" and params["wallboard_domain"] == "DOM_A"
    denied.add(model_usage_api._ACTIVITY_ACTIONS[section][0])
    with pytest.raises(PermissionError):
        model_usage_api.wallboard_drilldown("VIEWER", section)
    assert len(calls) == 2


@pytest.mark.parametrize(
    ("section", "action", "module", "function"),
    [
        ("agents", "agents.read", monitor_api, "get_agent_health_cursor"),
        ("tasks", "tasks.read", task_plan_api, "list_plans_cursor"),
        ("model_usage", "model_usage.read", model_usage_api, "usage_summary"),
    ],
)
def test_wallboard_drilldown_requires_source_permission_and_keeps_scope(
    monkeypatch, section, action, module, function,
):
    calls = []
    decisions = {"wallboard.read": "ALLOW", action: "ALLOW"}
    monkeypatch.setattr(
        model_usage_api.identity_api,
        "effective_access",
        lambda _actor, capability: {"decision": decisions.get(capability, "DENY")},
    )
    monkeypatch.setattr(
        model_usage_api.model_governance_api,
        "resolve_wallboard_definition",
        lambda *_args: _definition(),
    )
    monkeypatch.setattr(
        module,
        function,
        lambda *args, **kwargs: calls.append((args, kwargs)) or {"items": []},
    )

    result = model_usage_api.wallboard_drilldown(
        "VIEWER", section, definition_id="OPS", page_size=50, cursor="CUR_NEXT",
    )

    assert result["scope"] == "authorized"
    assert result["definition_version"] == 3
    assert len(calls) == 1
    kwargs = calls[0][1]
    assert kwargs["resource_scope"] == _definition()["scope"]
    if section != "model_usage":
        assert kwargs["page_size"] == 50
        assert kwargs["cursor"] == "CUR_NEXT"


def test_hidden_widget_has_no_drilldown(monkeypatch):
    definition = _definition()
    definition["config"]["widgets"] = ["runtime"]
    monkeypatch.setattr(model_usage_api.identity_api, "effective_access", lambda *_: {"decision": "ALLOW"})
    monkeypatch.setattr(model_usage_api.model_governance_api, "resolve_wallboard_definition", lambda *_: definition)
    with pytest.raises(PermissionError, match="outside the published wallboard"):
        model_usage_api.wallboard_drilldown("VIEWER", "agents")


def test_wallboard_permission_alone_does_not_grant_row_detail(monkeypatch):
    monkeypatch.setattr(
        model_usage_api.identity_api,
        "effective_access",
        lambda _actor, action: {"decision": "ALLOW" if action == "wallboard.read" else "DENY"},
    )
    monkeypatch.setattr(
        model_usage_api.model_governance_api,
        "resolve_wallboard_definition",
        lambda *_args: _definition(),
    )
    called = []
    monkeypatch.setattr(monitor_api, "get_agent_health_cursor", lambda *_args, **_kwargs: called.append(True))

    with pytest.raises(PermissionError):
        model_usage_api.wallboard_drilldown("VIEWER", "agents", definition_id="OPS")
    assert called == []


def test_wallboard_permission_is_required_before_definition_lookup(monkeypatch):
    monkeypatch.setattr(model_usage_api.identity_api, "effective_access", lambda *_: {"decision": "DENY"})
    looked_up = []
    monkeypatch.setattr(
        model_usage_api.model_governance_api,
        "resolve_wallboard_definition",
        lambda *_args: looked_up.append(True),
    )

    with pytest.raises(PermissionError):
        model_usage_api.wallboard_drilldown("VIEWER", "agents")
    assert looked_up == []


def test_scoped_agent_inventory_cursor_binds_scope_and_filters_rows(monkeypatch):
    captured = {}
    monkeypatch.setattr(
        monitor_api.cursor_pagination,
        "resolve",
        lambda _actor, _resource, filters, _sort, size, _cursor: captured.update(filters=filters, size=size)
        or {"page_size": size, "position": {}},
    )
    monkeypatch.setattr(monitor_api.cursor_pagination, "page", lambda items, _context, _position: {"items": items})
    monkeypatch.setattr(
        monitor_api,
        "_overview_agent_scope",
        lambda *_args, **_kwargs: ("a.AGENT_ID IN ('A1')", {"scope_actor": "VIEWER"}),
    )
    queries = []
    monkeypatch.setattr(monitor_api, "execute_query", lambda sql, params: queries.append((sql, params)) or [])
    monkeypatch.setattr(monitor_api, "execute_query_one", lambda *_args, **_kwargs: {"cnt": 0})

    monitor_api.get_agent_health_cursor(
        "VIEWER", page_size=20, resource_scope={"security_domain_id": "DOM_A"},
    )

    assert captured["filters"]["resource_scope"] == {"security_domain_id": "DOM_A"}
    assert "a.AGENT_ID IN ('A1')" in queries[0][0]
    assert queries[0][1]["scope_actor"] == "VIEWER"


def test_scoped_task_cursor_binds_scope_and_filters_rows(monkeypatch):
    captured = {}
    monkeypatch.setattr(
        task_plan_api.cursor_pagination,
        "resolve",
        lambda _actor, _resource, filters, _sort, size, _cursor: captured.update(filters=filters, size=size)
        or {"page_size": size, "position": {}},
    )
    monkeypatch.setattr(task_plan_api.cursor_pagination, "page", lambda items, _context, _position: {"items": items})
    monkeypatch.setattr(
        monitor_api,
        "_overview_agent_scope",
        lambda *_args, **_kwargs: ("a.AGENT_ID IN ('A1')", {"scope_actor": "VIEWER"}),
    )
    monkeypatch.setattr(task_plan_api, "execute_query", lambda *_args, **_kwargs: [])
    monkeypatch.setattr(task_plan_api, "execute_query_one", lambda *_args, **_kwargs: {"cnt": 0})
    queries = []
    monkeypatch.setattr(task_plan_api, "execute_query", lambda sql, params: queries.append((sql, params)) or [])

    task_plan_api.list_plans_cursor(
        "VIEWER", page_size=20, resource_scope={"security_domain_id": "DOM_A"},
    )

    assert captured["filters"]["resource_scope"] == {"security_domain_id": "DOM_A"}
    assert "a.AGENT_ID IN ('A1')" in queries[0][0]
    assert queries[0][1]["scope_actor"] == "VIEWER"


def test_wallboard_drilldown_route_requires_wallboard_read():
    root = Path(__file__).resolve().parents[2]
    repository_source = root / "shared" / "web_app.py"
    packaged_source = Path(__file__).resolve().parents[1] / "web_app.py"
    source_path = repository_source if repository_source.is_file() else packaged_source
    source = source_path.read_text(encoding="utf-8")
    route = source.split('@app.get("/api/wallboard/drilldown")', 1)[1].split("\n\n", 1)[0]
    assert 'Depends(require_action("wallboard.read"))' in route
    assert "wallboard_drilldown(" in route
