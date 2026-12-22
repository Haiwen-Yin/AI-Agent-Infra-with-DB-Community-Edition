from lib import model_usage_api as usage, monitor_api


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
