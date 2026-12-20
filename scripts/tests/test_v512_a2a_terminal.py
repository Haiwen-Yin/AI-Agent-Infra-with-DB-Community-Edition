"""Keep cancellation distinguishable from execution failure on both A2A surfaces."""
from datetime import datetime, timezone
from unittest.mock import Mock

import pytest

from lib import a2a_gateway as gateway, a2a_http_binding as binding


@pytest.mark.parametrize("run_status,expected", [
    ("CANCELLED", "canceled"), ("FAILED", "failed"), ("REVIEW_REQUIRED", "failed"),
    ("SUCCEEDED", "completed"), ("RUNNING", "working"),
])
def test_a2a_projections(monkeypatch, run_status, expected):
    value = dict(protocol_task_id="task1", run_id="run1", run_status=run_status,
                 context_id="ctx1", status="WORKING", has_attempt=1,
                 current_checkpoint_id="before-cancellation", updated_at=datetime.now(timezone.utc))
    monkeypatch.setattr(gateway, "require_enabled", lambda actor: None)
    monkeypatch.setattr(gateway.connection, "execute_query_one", lambda *_: value)
    legacy = gateway.get_task("task1", "actor")
    assert legacy["status"] == expected
    assert binding._task_state(run_status, True) == "TASK_STATE_" + expected.upper()
    if run_status == "CANCELLED":
        monkeypatch.setattr(binding, "_task", lambda *_: value)
        tx = Mock()
        task = binding.get("actor", "endpoint", "task1", transaction=tx)
        assert task["status"]["state"] == "TASK_STATE_CANCELED"
        assert "artifacts" not in task
        tx.query_one.assert_not_called()
