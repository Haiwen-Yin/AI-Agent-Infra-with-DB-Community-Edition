"""Keep the Portal browser and desktop admission contracts distinct."""
import json

import pytest
from fastapi import HTTPException, Request, Response

import web_app


@pytest.mark.parametrize("state", ["ASSIGNED", "NO_ELIGIBLE_AGENT", "ASSIGNMENT_ERROR", "SETUP", "DENIED"])
def test_browser_session_admission(monkeypatch, state):
    headers = [(b"host", b"localhost:8156"), (b"x-cx-client-instance", b"client"),
               (b"x-cx-page-instance", b"page"), (b"content-length", b"1")]
    request = Request(dict(type="http", scheme="https", method="POST", headers=headers,
                           path="/portal/api/login", query_string=b""))
    body = web_app.LoginBody(username="员工", password="fixture")
    response = Response()

    def dispatch(method, path, query, forwarded, raw):
        assert (method, path, query) == ("POST", "/portal/api/login", "")
        assert forwarded["x-cx-page-instance"] == "page"
        assert int(forwarded["content-length"]) == len(raw)
        assert json.loads(raw) == body.model_dump()
        if state == "DENIED":
            return web_app.JSONResponse({"error":"internal"}, status_code=409)
        answer = dict(success=True, session_id="fixture-session", csrf_token="csrf",
                      mfa_setup_required=state == "SETUP")
        if state != "SETUP":
            answer.update(has_agent=state == "ASSIGNED", agent_assignment_state=state)
        return web_app.JSONResponse(answer)

    monkeypatch.setattr(web_app, "_legacy_dispatch", dispatch)
    monkeypatch.setattr(web_app, "_session_policy", lambda scope: {"absolute_timeout_seconds": 3600})
    monkeypatch.setenv("CX_WEB_SECURE_COOKIE", "1")
    if state == "DENIED":
        with pytest.raises(HTTPException) as rejected:
            web_app.login(body, response, request)
        assert rejected.value.status_code == 409 and "set-cookie" not in response.headers
        return
    result = web_app.login(body, response, request)
    assert "session_id" not in result and result["csrf_token"] == "csrf"
    cookie = response.headers["set-cookie"]
    assert all(value in cookie for value in ("portal_session_id_8156=", "HttpOnly", "Secure"))
    if state == "SETUP":
        assert result["mfa_setup_required"] and "has_agent" not in result
    else:
        assert result["agent_assignment_state"] == state
        assert result["has_agent"] == (state == "ASSIGNED")
