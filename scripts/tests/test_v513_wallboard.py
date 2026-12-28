from lib import model_usage_api as usage, monitor_api


def test_background_health_is_global_admin_only_and_reports_recovery(monkeypatch):
    from datetime import datetime, timedelta

    now = datetime(2026, 12, 25, 9)
    grants = {"decision": "ALLOW", "scopes": ["SELF"]}
    monkeypatch.setattr(usage.identity_api, "effective_access", lambda *args: grants)
    calls = []
    row = dict(pending=3, expired=1, reclaimed=1, unresolved=1, missing_space=0,
               observed_at=now, oldest=now - timedelta(seconds=87))

    def read(sql, params):
        calls.append(sql)
        return row

    monkeypatch.setattr(monitor_api, "execute_query_one", read)
    monkeypatch.setattr(monitor_api, "execute_query", lambda sql, params: [
        dict(action_name="CONTEXT_PREPARATION_OBSERVED", detail_json='{"state":"REUSED"}'),
        dict(action_name="CONTEXT_RETRIEVAL_OBSERVED", detail_json='{"search_ms":4.5}'),
        dict(action_name="MODEL_TOOL_LOCAL_FAILURE", detail_json="{}"),
    ])
    assert not monitor_api._background_health("viewer", {})
    grants["scopes"] = ["ALL"]
    assert not monitor_api._background_health("viewer", {"security_domain_id": "domain"})
    assert not monitor_api._background_health("viewer", {"organization_id": "org"})
    assert not calls
    assert monitor_api._background_health("viewer", {})["background"] == dict(
        pending=3, expired=1, reclaimed=1, unresolved=1, missing_space=0, state="DEGRADED", oldest_seconds=87,
        reuse_hits=1, last_search_ms=4.5, budget_rejections=1, samples=3,
    )
    row.update(expired=0, oldest=None, unresolved=0, missing_space=1)
    assert monitor_api._background_health("viewer", {})["background"]["state"] == "DEGRADED"
    row.update(missing_space=0)
    assert monitor_api._background_health("viewer", {})["background"]["state"] == "AVAILABLE"
    row.clear()
    monkeypatch.setattr(monitor_api, "execute_query", lambda *args: None)
    assert monitor_api._background_health("viewer", {})["background"] == {"state": "UNKNOWN", "samples": None}


def test_no_usage_reads_or_nested_agent_data_for_runtime_only(monkeypatch):
    def denied(*args, **kwargs):
        raise AssertionError('Unexpected query')
    definition = dict(definition_id='runtime', version=1, display_name='Runtime', scope={},
                      config=dict(refresh_seconds=30, widgets=['runtime','coverage','usage_trend','budget_risk','model_usage']))
    monkeypatch.setattr(usage.model_governance_api, 'resolve_wallboard_definition', lambda *_:definition)
    monkeypatch.setattr(usage.identity_api, 'effective_access',
                        lambda actor, action: dict(decision='ALLOW' if action=='wallboard.read' else 'DENY'))
    monkeypatch.setattr(usage, 'usage_summary', denied)
    monkeypatch.setattr(usage.connection, 'execute_query', denied)
    monkeypatch.setattr(usage.connection, 'execute_query_one', denied)
    monkeypatch.setattr(monitor_api, 'get_system_overview', lambda *_:dict(agents={'total':9},stalled_count=2))
    result = usage.wallboard('viewer')
    assert result['runtime'] == {'stalled_count':2}
    assert result['widgets'] == ['runtime']
    assert len(definition['config']['widgets'])==5
    assert not result['partial']
    assert set(result['sources']) == {'runtime'}
    assert not {'agents','usage_trend','budget','coverage','model_usage'}.intersection(result)
