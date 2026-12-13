"""Dispatch and acceptance use the same two application identity paths."""
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient


@pytest.mark.parametrize("gateway", [True, False])
def test_branch_route_uses_operator(monkeypatch, gateway):
    import web_app as web

    session = {"principal_id": "operator"}
    login = Mock(return_value=session)
    csrf = Mock(return_value=session)
    gateway_context = Mock(return_value={"agent_id": "receiver", "security_domain_id": "D"})
    branch = Mock(return_value={"branch_id": "B"})
    monkeypatch.setattr(web, "principal", login)
    monkeypatch.setattr(web, "require_csrf", csrf)
    monkeypatch.setattr(web, "_gateway_context", gateway_context)
    monkeypatch.setattr(web.identity_api, "effective_access", lambda *_: {"decision": "ALLOW"})
    monkeypatch.setattr(web.db4a2a, "create_dispatch_branch", branch)
    client = TestClient(web.app, base_url="http://127.0.0.1", client=("127.0.0.1", 43007))
    try:
        response = client.post("/api/db4a2a/dispatches/D1/branch",
                               headers={"Authorization": "Bearer fixture"} if gateway else {},
                               json={"branch_name": "work", "purpose": "review"})
        assert response.status_code == 200
        branch.assert_called_once_with("receiver" if gateway else "operator", "D1", "work", "review",
                                       gateway_domain="D" if gateway else None)
        if gateway:
            assert gateway_context.call_args.args[1] == "agents.operate"
            assert gateway_context.call_args.kwargs["operation"] == "agents.operate"
            login.assert_not_called()
        else:
            csrf.assert_called_once()
            gateway_context.assert_not_called()
    finally:
        client.close()
