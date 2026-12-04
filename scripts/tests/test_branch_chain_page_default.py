"""Drive the page handler through the packaged library down to its SELECT."""
from unittest.mock import Mock

import pytest

from lib import branch_api
from visualization.server import VisHandler


@pytest.mark.parametrize("query, limit", [
    ({}, 50), ({"limit": [""]}, 50), ({"limit": ["50"]}, 50),
    ({"limit": ["1"]}, 1), ({"limit": ["0"]}, 0),
])
def test_branch_chain_reads_the_requested_prefix(monkeypatch, query, limit):
    rows = [{"context_id": f"context-{i}"} for i in range(52)]
    def read(sql, params):
        assert "ORDER BY wc.CREATED_AT ASC, wc.CONTEXT_ID ASC" in sql
        assert params == {"vbid": "branch-one", "vlim": limit}
        return rows[:params["vlim"]]
    monkeypatch.setattr(branch_api, "execute_query", read)
    handler = Mock()
    VisHandler._api_branch_chain(handler, "/api/branch/branch-one/chain", query)
    handler._send_json.assert_called_once_with({"chain": rows[:limit]})


@pytest.mark.parametrize("value", ["bad", "-1"])
def test_invalid_branch_limit_has_a_client_error(monkeypatch, value):
    read = Mock()
    monkeypatch.setattr(branch_api, "execute_query", read)
    handler = Mock()
    VisHandler._api_branch_chain(handler, "/api/branch/branch-one/chain", {"limit": [value]})
    assert handler._send_error.call_args.args[0] == 422
    read.assert_not_called()


def test_lesson_response_names_the_persisted_entity(monkeypatch):
    save = Mock(return_value="ENT_1")
    monkeypatch.setattr(branch_api, "mark_as_lesson", save)
    handler = Mock()
    handler._read_body.return_value = b'{"lesson_type":"INSIGHT","lesson_summary":"handoff"}'
    VisHandler._api_branch_lesson(handler, "/api/branch/br/lesson")
    save.assert_called_once_with("br", None, "INSIGHT", "handoff", None, None)
    handler._send_json.assert_called_once_with({"branch_id": "br", "success": True, "lesson_id": "ENT_1"})


def test_lesson_preview_returns_candidates(monkeypatch):
    result = {"lessons": [{"context_id": "ctx", "lesson_type": "INSIGHT"}], "auto_confirmed": False}
    extract = Mock(return_value=result)
    monkeypatch.setattr(branch_api, "extract_lessons_from_branch", extract)
    handler = Mock()
    handler._read_body.return_value = b"{}"
    VisHandler._api_branch_extract_lessons(handler, "/api/branch/br/extract-lessons")
    extract.assert_called_once_with("br", auto_confirm=False)
    handler._send_json.assert_called_once_with(result)


def test_lesson_confirmation_requires_boolean(monkeypatch):
    extract = Mock()
    monkeypatch.setattr(branch_api, "extract_lessons_from_branch", extract)
    handler = Mock()
    handler._read_body.return_value = b'{"auto_confirm":"false"}'
    VisHandler._api_branch_extract_lessons(handler, "/api/branch/br/extract-lessons")
    assert handler._send_error.call_args.args[0] == 422
    extract.assert_not_called()
