import asyncio
import json
from contextlib import contextmanager

import pytest

from lib import portal_grounding as portal


SESSION = dict(principal_id="person", agent_id="agent", workspace_id="ws")
PROFILE = dict(profile_id="m")
FILE = dict(name="项目.txt", text="private text", profile_id="m")
RULE = dict(mode="KNOWLEDGE_FIRST", allow_model_supplement="Y", disclosure_profiles=["m"], version=1)
FLAG = "CX_PORTAL_TEXT_FILE_PROFILES"


def test_oversized_stream_stops_before_dispatch(monkeypatch):
    import web_app

    class Request:
        method = "POST"

        async def stream(self):
            yield b"a" * portal.MAX_CHAT_BYTES
            yield b"b"
            pytest.fail("Oversized body continued reading")

    monkeypatch.setattr(web_app, "_legacy_gate", lambda *args: None)
    reply = asyncio.run(web_app.legacy_compatibility("portal/api/chat/send", Request()))
    assert reply.status_code == 413


@pytest.fixture
def allowed(monkeypatch):
    monkeypatch.setenv(FLAG, "m other")
    monkeypatch.setattr(portal, "policy", lambda **kw: RULE)
    monkeypatch.setattr(portal.knowledge_grounding, "require_reader", lambda a, b: None)
    checked = []
    monkeypatch.setattr(portal.content_security, "enforce", lambda text, kind: checked.append((text, kind)))
    return checked


def test_default_and_disclosure_intersection(allowed, monkeypatch):
    assert portal.file_profiles() == {"m"}
    assert not portal.file_profiles(dict(RULE, mode="KNOWLEDGE_ONLY"))
    assert not portal.file_profiles(dict(RULE, allow_model_supplement="N"))
    assert portal.validate_file(SESSION, PROFILE, "ask", FILE, "ws") == FILE["text"]
    assert allowed == [("ask", "USER_INPUT"), (FILE["text"], "USER_INPUT")]
    monkeypatch.delenv(FLAG)
    assert not portal.file_profiles()
    with pytest.raises(PermissionError):
        portal.validate_file(SESSION, PROFILE, "ask", FILE, "ws")


@pytest.mark.parametrize("changes", [
    {"name": "../file.txt"}, {"name": "x.exe"}, {"name": "x.txt\n"}, {"text": "\0"},
    {"text": "\ud800"}, {"text": []}, {"text": " "}, {"text": "中"*1366}, {"text": "a"*1998},
    {"profile_id": "other"}, {"path": "/file"},
])
def test_file_bounds(allowed, changes):
    with pytest.raises(PermissionError):
        portal.validate_file(SESSION, PROFILE, "ask", dict(FILE, **changes), "ws")
    assert not allowed


@pytest.mark.parametrize("workspace", [None, "", "another"])
def test_workspace_required(allowed, workspace):
    with pytest.raises(PermissionError):
        portal.validate_file(SESSION, PROFILE, "ask", FILE, workspace)


def test_budget_and_disclosure_recheck(allowed, monkeypatch):
    expert = dict(key="writing-v1", guidance="short")
    monkeypatch.setattr(portal, "workspace_expert", lambda *args: expert)
    retrieval = dict(status="NO_MATCH", items=[])
    queries = []
    def retrieve(actor, agent, question, **kwargs):
        queries.append(question)
        return retrieval
    monkeypatch.setattr(portal.answer_planning, "retrieve", retrieve)
    plan = portal.answer_planning.prepare("ask", "m", RULE, retrieval, expert_guidance="short",
                                          attachment_text=FILE["text"])
    assert json.loads(plan["messages"][1]["content"]) == dict(question="ask", user_file=FILE["text"],
                                                               expert_preferences="short")
    assert FILE["text"] not in json.dumps(plan["answer_metadata"])
    assert plan["context_selection"]["budget"]["input_bytes"] > len(plan["messages"][0]["content"])
    monkeypatch.setattr(portal.model_credentials, "capture", lambda *args, **kw: object())
    @contextmanager
    def dispatch(*args, **kwargs):
        monkeypatch.delenv(FLAG)
        kwargs["reauthorize"](None, None)
        pytest.fail("Revoked upload was dispatched")
        yield
    monkeypatch.setattr(portal.model_credentials, "dispatch_context", dispatch)
    with pytest.raises(PermissionError, match="File disclosure changed"):
        portal.answer(SESSION, "ask", PROFILE, attachment=FILE, workspace_id="ws", supplement=True, expert=expert)
    assert queries == ["ask"]
