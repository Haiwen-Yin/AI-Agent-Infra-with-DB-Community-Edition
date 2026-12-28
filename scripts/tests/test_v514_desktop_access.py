"""Exercise the real session, policy and MFA route dependencies with fixture identities."""
import pytest
from fastapi.testclient import TestClient

import web_app as web
from lib import employee_chat


@pytest.fixture
def desktop(monkeypatch):
    state = dict(PORTAL=True, APP=False, mfa_level="NONE", active=True, role="MEMBER")
    def session(request, scope):
        if scope != "PORTAL" or not state["active"]:
            return None
        return {"principal_id": "employee", "mfa_level": state["mfa_level"]}
    monkeypatch.setattr(web, "_session_from_request", session)
    monkeypatch.setattr(web.identity_api, "entry_allowed", lambda actor, entry: state[entry])
    monkeypatch.setattr(web.platform_capabilities, "is_enabled", lambda name: True)
    monkeypatch.setattr(web.identity_api, "effective_access", lambda *args: {"decision": "ALLOW"})
    monkeypatch.setattr(employee_chat, "list_agents", lambda actor, **kw: [{"agent_id": "private"}])
    monkeypatch.setattr(employee_chat, "channels", lambda actor: [{"channel_id": "members", "member_role": state["role"]}])
    monkeypatch.setattr(web.identity_api, "verify_csrf", lambda session, token: token == "fixture")
    monkeypatch.setattr(web.identity_api, "is_global_read_only_principal", lambda actor: False)
    return TestClient(web.app, client=("127.0.0.1", 43100)), state


def test_desktop_negotiation_before_login(desktop, monkeypatch):
    client, state = desktop
    state["active"] = False
    url = "/desktop/connect?protocol=1"
    response = client.get(url, follow_redirects=False)
    assert response.status_code == 303 and response.headers["location"] == "/portal/login?desktop=1"
    assert "set-cookie" not in response.headers
    assert client.get("/desktop/connect?protocol=2", follow_redirects=False).status_code == 409
    monkeypatch.setattr(web.platform_capabilities, "is_enabled", lambda name: False)
    assert client.get(url, follow_redirects=False).status_code == 409
    monkeypatch.setattr(web.platform_capabilities, "is_enabled", lambda name: True)
    monkeypatch.setattr(web, "_edition_features", lambda: None)
    assert client.get(url, follow_redirects=False).status_code == 409


def test_portal_only_cannot_request_app_data(desktop, monkeypatch):
    client, state = desktop
    def unexpected(*args):
        pytest.fail("Portal-only session reached business data")
    monkeypatch.setattr(employee_chat, "list_agents", unexpected)
    monkeypatch.setattr(employee_chat, "channels", unexpected)
    assert client.get("/portal/api/desktop/access").json() == {
        "portal": True, "channels": False, "direct": False, "version": web.VERSION}
    for name in ("channels", "agents", "channels/members/messages"):
        assert client.get("/portal/api/desktop/" + name + "?app_enabled=true").status_code == 403
    assert client.get("/api/employee-chat/agents").status_code == 401


def test_all_employee_conversation_routes_require_dashboard():
    routes = [route for route in web.app.routes if route.path.startswith("/portal/api/desktop/")
              and route.path != "/portal/api/desktop/access"]
    assert routes
    for route in routes:
        assert web._desktop_app in [dep.call for dep in route.dependant.dependencies], route.path


def test_channel_receipts_bind_session_and_require_csrf(desktop, monkeypatch):
    client,state=desktop
    calls=[]
    def reads(actor, channels, **kwargs):
        calls.append((actor,channels,kwargs))
        return {"members":{"reader":"a"*64,"unread":1}}
    monkeypatch.setattr(employee_chat,"channel_reads",reads)
    url="/portal/api/desktop/channel-reads"
    headers={"X-CSRF-Token":"fixture"}
    data={"channel_ids":["members"]}
    assert client.post(url,json=data,headers=headers).status_code==403
    state["APP"]=True
    assert client.post(url,json=data).status_code==403
    assert client.post(url,json=dict(data,actor="other"),headers=headers).status_code==422
    assert client.post(url,json=dict(data,message_ids=["m"]*101),headers=headers).status_code==422
    assert not calls
    assert client.post(url,json=data,headers=headers).json()["members"]["unread"]==1
    assert calls==[("employee",["members"],dict(reader="",message_ids=[]))]


def test_direct_endpoints_never_borrow_dashboard_rights(desktop, monkeypatch):
    client, state = desktop
    path = "/portal/api/desktop/agents/one/turns"
    message = dict(body="hello", language="en", request_id="1"*20, conversation="a"*64)
    headers = {"X-CSRF-Token":"fixture"}
    delivered = []
    def send(*args):
        delivered.append(args)
        return {"execution_id":"one"}
    monkeypatch.setattr(employee_chat, "send", send)
    for allowed in (False, True, False):
        state["APP"] = allowed
        response = client.post(path, headers=headers, json=message)
        assert response.status_code == (200 if allowed else 403)
    assert delivered == [("employee","one","a"*64,"1"*20,"hello","en")]
    assert client.post(path+"/one/read", headers=headers).status_code == 403
    assert client.get(path).status_code == 403
    assert client.get("/api/employee-chat/agents/one/turns").status_code == 401


def test_channel_post_requires_dashboard_and_business_grants(desktop, monkeypatch):
    client, state = desktop
    sent = []
    def post(actor, channel, body, **kwargs):
        sent.append((actor, channel, body, kwargs["references"]))
        return {"message_id": "one"}
    monkeypatch.setattr(web.identity_api, "post_channel_message", post)
    url = "/portal/api/desktop/channels/members/messages"
    def send(**fields):
        return client.post(url, headers={"X-CSRF-Token": "fixture"}, json={"body": "hello", **fields})
    assert send().status_code == 403
    state["APP"] = True
    assert client.post(url, json={"body": "hello"}).status_code == 403
    assert send(principal_id="other").status_code == 422
    assert send(body="/platform HEALTH_READ").status_code == 400
    state["role"] = "REVIEWER"
    assert send().status_code == 403
    state["role"] = "MEMBER"
    assert send(mentions=["a"]).status_code == 200
    state["APP"] = False
    denied = send()
    assert denied.status_code == 403
    assert "no-store" in denied.headers["cache-control"]
    assert sent == [("employee", "members", "hello", {"mentions": ["a"]})]


def test_channel_history_requires_current_membership(desktop, monkeypatch):
    client, state = desktop
    state["APP"] = True
    monkeypatch.setattr(web.identity_api, "list_channel_messages",
                        lambda actor, channel, **kwargs: [{"message_id": "one"}])
    url = "/portal/api/desktop/channels/members/messages"
    assert client.get(url).json()["items"] == [{"message_id": "one"}]
    assert client.get(url.replace("members", "another")).status_code == 403
    monkeypatch.setattr(employee_chat, "channels", lambda actor: [])
    assert client.get(url).status_code == 403


def test_composer_rechecks_role_and_minimizes_metadata(desktop, monkeypatch):
    client, state = desktop
    state["APP"] = True
    monkeypatch.setattr(web.identity_api, "list_channel_messages", lambda *a, **kw: [])
    monkeypatch.setattr(web.identity_api, "list_channel_members", lambda *a: [
        dict(principal_type="AGENT", principal_id="a", display_name="A", member_role="OWNER"),
        dict(principal_type="HUMAN", principal_id="b", display_name="B")])
    monkeypatch.setattr(web.identity_api, "list_channel_threads", lambda *a: [
        dict(thread_id="one", thread_type="TASK", status="ACTIVE", policy_json="private"),
        dict(thread_id="two", thread_type="TASK", status="CLOSED")])
    url = "/portal/api/desktop/channels/members/messages?composer=true"
    result = client.get(url).json()
    assert result["threads"] == [dict(thread_id="one", thread_type="TASK")]
    assert result["agents"] == [dict(principal_id="a", display_name="A")]
    state["role"] = "REVIEWER"
    assert client.get(url).json() == dict(items=[], count=0, can_write=False)


def test_entry_revocation_and_session_recheck(desktop):
    client, state = desktop
    state["APP"] = True
    for name in ("channels", "agents"):
        assert client.get("/portal/api/desktop/" + name).status_code == 200
    state["APP"] = False
    assert client.get("/portal/api/desktop/agents").status_code == 403
    for key, value, expected in (("mfa_level", "SETUP", 403), ("PORTAL", False, 403), ("active", False, 401)):
        state[key] = value
        for name in ("access", "channels", "agents"):
            assert client.get("/portal/api/desktop/" + name).status_code == expected
        state[key] = "NONE" if key == "mfa_level" else True


def test_private_inbox_does_not_grant_channel_reader(desktop, monkeypatch):
    monkeypatch.setattr(web.platform_capabilities, "page_states", lambda: {"channels": True, "agents": True})
    monkeypatch.setattr(web.identity_api, "effective_access_many", lambda actor, actions: {
        action: {"decision": "ALLOW" if action in {"agents.read", "agents.operate"} else "DENY"}
        for action in actions})
    session = {"principal_id": "employee"}
    result = web.capabilities(session)
    assert "channels" in result["pages"]
    assert result["actions"]["channels.read"]["decision"] == "DENY"
    assert "collab" not in result["pages"]
    monkeypatch.setattr(employee_chat, "list_agents", lambda actor: [])
    assert "channels" not in web.capabilities(session)["pages"]
