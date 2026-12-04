import ast
from pathlib import Path
from typing import Any, Optional

import pytest

from lib import workspace_api
from lib.package_layout import adapter_file, databases


class Transaction:
    def __init__(self, branch):
        self.branch = branch
        self.queries = []
        self.executions = []

    def query_one(self, sql, params=None):
        self.queries.append((sql, params))
        if "FROM CONTEXT_BRANCHES" in sql:
            return self.branch
        if "INSERT INTO WORKSPACE_CONTEXT" in sql and "RETURNING CONTEXT_ID" in sql:
            return {"context_id": 513}
        raise AssertionError("unexpected query")

    def execute(self, sql, params=None):
        self.executions.append((sql, params))
        return 1


@pytest.mark.parametrize(
    ("dialect", "status_column"),
    [("postgresql", "STATUS"), ("oracle", "BRANCH_STATUS"), ("yashandb", "BRANCH_STATUS")],
)
def test_branch_context_insert_locks_active_branch_and_commits_in_same_transaction(
    monkeypatch, dialect, status_column,
):
    tx = Transaction({"workspace_id": "workspace-1", "status": "ACTIVE"})
    callbacks = []

    def run_transaction(callback):
        callbacks.append(callback)
        return callback(tx)

    monkeypatch.setattr(workspace_api, "DATABASE_DIALECT", dialect)
    monkeypatch.setattr(workspace_api.connection_module, "execute_transaction_callback", run_transaction)

    result = workspace_api.save_context(
        workspace_id="workspace-1",
        agent_id="agent-1",
        context_type="CHECKPOINT",
        context_data={"checkpoint": "saved"},
        branch_id="branch-1",
    )

    assert len(callbacks) == 1
    branch_sql, branch_params = tx.queries[0]
    assert f"{status_column} AS STATUS" in branch_sql
    assert "FOR UPDATE" in branch_sql
    assert branch_params == {"id": "branch-1"}
    if dialect == "postgresql":
        assert result == "513"
        assert "RETURNING CONTEXT_ID" in tx.queries[1][0]
        assert tx.queries[1][1]["branch"] == "branch-1"
    else:
        assert result.startswith("CTX_")
        assert len(tx.executions) == 1
        assert tx.executions[0][1]["branch"] == "branch-1"


@pytest.mark.parametrize(
    "branch",
    [None, {"workspace_id": "another-workspace", "status": "ACTIVE"},
     {"workspace_id": "workspace-1", "status": "MERGED"}],
)
def test_branch_context_insert_rejects_missing_mismatched_or_merged_branch(monkeypatch, branch):
    tx = Transaction(branch)
    monkeypatch.setattr(workspace_api, "DATABASE_DIALECT", "postgresql")
    monkeypatch.setattr(workspace_api.connection_module, "execute_transaction_callback", lambda callback: callback(tx))

    with pytest.raises(ValueError, match="branch is unavailable"):
        workspace_api.save_context(
            workspace_id="workspace-1",
            agent_id="agent-1",
            context_type="CHECKPOINT",
            context_data={"checkpoint": "saved"},
            branch_id="branch-1",
        )
    assert len(tx.queries) == 1
    assert tx.executions == []


def test_unbranched_context_keeps_existing_insert_entry_point(monkeypatch):
    calls = []
    monkeypatch.setattr(
        workspace_api,
        "execute_insert_returning_id",
        lambda sql, params, id_column: calls.append((sql, params, id_column)) or "CTX_existing",
    )

    result = workspace_api.save_context(
        workspace_id="workspace-1",
        agent_id="agent-1",
        context_type="CHAT_MESSAGE",
        context_data={"role": "user", "content": "hello"},
    )

    assert result == "CTX_existing"
    assert len(calls) == 1
    assert calls[0][2] == "CONTEXT_ID"


@pytest.mark.parametrize("adapter", databases(Path(__file__).resolve().parents[2]))
def test_session_checkpoint_returns_its_own_write(adapter, monkeypatch):
    path = adapter_file(Path(__file__).resolve().parents[2], adapter, "agent_api.py")
    tree = ast.parse(path.read_text(encoding="utf-8"))
    function = next(node for node in tree.body if isinstance(node, ast.FunctionDef)
                    and node.name == "checkpoint_session")
    def query(sql, _params):
        if "FROM AGENT_SESSION" in sql.upper():
            assert "BRANCH_ID" in sql.upper()
            return dict(workspace_id="W", agent_id="A", branch_id="B")
        # A second writer has already committed a newer checkpoint.
        return {"context_id": 99 if adapter == "pg" else "CTX_other"}

    def save(**kwargs):
        assert kwargs == dict(workspace_id="W", agent_id="A", branch_id="B", session_id="S",
                              context_type="CHECKPOINT", context_data={"stage": 1})
        return "37" if adapter == "pg" else "CTX_own"

    monkeypatch.setattr(workspace_api, "save_context", save)
    scope = dict(__package__=workspace_api.__package__, Any=Any, Optional=Optional, execute_query_one=query)
    exec(compile(ast.Module(body=[function], type_ignores=[]), str(path), "exec"), scope)
    assert scope["checkpoint_session"]("S", {"stage": 1}) == (37 if adapter == "pg" else "CTX_own")
    scope["execute_query_one"] = lambda *_: None
    assert scope["checkpoint_session"]("missing", {}) is None
