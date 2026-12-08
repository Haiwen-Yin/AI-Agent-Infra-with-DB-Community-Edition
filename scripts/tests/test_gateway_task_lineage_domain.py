"""Agent task graphs expose collaboration evidence within task and domain bounds."""

import pytest

from lib import lineage_api


class Transaction:
    def __init__(self, workspace_ids, branches=None):
        self.workspace_ids = workspace_ids
        self.branches = branches or {}

    def query(self, sql, params):
        return [{"workspace_id": value} for value in self.workspace_ids]

    def query_one(self, sql, params):
        return self.branches.get(params["id"])


def test_agent_domain_workspace_evidence_is_task_and_domain_scoped(monkeypatch):
    tx = Transaction(["W1"], {"B1": {"workspace_id": "W1"}})
    task = {"plan_id": "T1", "branch_id": "B1"}
    monkeypatch.setattr(lineage_api.context_merge, "native_id", str)
    monkeypatch.setattr(lineage_api.task_origins, "_domain_member",
                        lambda _tx, agent, domain: (agent, domain) in {("A", "D"), ("B", "D")})

    task_ref = lineage_api.Ref("TASK", "T1")
    assert lineage_api._agent_evidence_in_domain(
        tx, "A", lineage_api.Ref("WORKSPACE", "W1"), {"workspace_id": "W1"}, "D", task_ref, task,
    )
    assert lineage_api._agent_evidence_in_domain(
        tx, "A", lineage_api.Ref("BRANCH", "B1"),
        {"workspace_id": "W1", "agent_id": "B"}, "D", task_ref, task,
    )
    assert not lineage_api._agent_evidence_in_domain(
        tx, "A", lineage_api.Ref("WORKSPACE", "W2"), {"workspace_id": "W2"}, "D", task_ref, task,
    )
    assert not lineage_api._agent_evidence_in_domain(
        tx, "A", lineage_api.Ref("SESSION", "S1"),
        {"workspace_id": "W1", "agent_id": "OUTSIDE"}, "D", task_ref, task,
    )


def test_agent_domain_merge_requires_both_branches_in_task_workspace_and_domain(monkeypatch):
    tx = Transaction([], {
        "B1": {"workspace_id": "W1", "agent_id": "A"},
        "B2": {"workspace_id": "W1", "agent_id": "B"},
        "B3": {"workspace_id": "W2", "agent_id": "B"},
    })
    task = {"plan_id": "T1", "branch_id": "B1"}
    monkeypatch.setattr(lineage_api.context_merge, "native_id", str)
    monkeypatch.setattr(lineage_api.task_origins, "_domain_member",
                        lambda _tx, agent, domain: (agent, domain) in {("A", "D"), ("B", "D")})
    monkeypatch.setattr(lineage_api, "_agent_workspace_ids", lambda *_: {"W1"})
    merge = {"source_branch_id": "B1", "target_branch_id": "B2"}
    merge_ref = lineage_api.Ref("MERGE", "M1")

    assert lineage_api._agent_evidence_in_domain(
        tx, "A", merge_ref, merge, "D", lineage_api.Ref("TASK", "T1"), task,
    )
    merge["target_branch_id"] = "B3"
    assert not lineage_api._agent_evidence_in_domain(
        tx, "A", merge_ref, merge, "D", lineage_api.Ref("TASK", "T1"), task,
    )


def test_task_graph_branch_uses_workspace_access_and_agent_visibility(monkeypatch):
    tx = object()
    calls = []
    branch = {"branch_id": "B1", "workspace_id": "W1", "branch_name": "main",
              "agent_id": "A", "status": "ACTIVE"}
    monkeypatch.setattr(lineage_api.context_merge, "branch_row", lambda *_: branch)
    monkeypatch.setattr(lineage_api.context_merge, "authorize_workspace",
                        lambda _tx, actor, workspace, *, operation:
                        calls.append(("workspace", actor, workspace, operation)))
    monkeypatch.setattr(lineage_api.context_merge, "authorize_agent",
                        lambda _tx, actor, agent: calls.append(("agent", actor, agent)))
    monkeypatch.setattr(lineage_api.context_merge, "authorize_branch",
                        lambda *_args, **_kwargs: (_ for _ in ()).throw(AssertionError("broad branch permission used")))
    monkeypatch.setattr(lineage_api, "_authorize_task_workspace",
                        lambda _tx, actor, workspace, _domain, _ids:
                        calls.append(("workspace", actor, workspace, "workspaces.read")))

    row, node = lineage_api._read(
        tx, "A", lineage_api.Ref("BRANCH", "B1"), task_graph_domain="D",
        task_workspace_ids={"W1"},
    )
    assert row is branch
    assert node["id"] == "BRANCH:B1"
    assert calls == [("workspace", "A", "W1", "workspaces.read"), ("agent", "A", "A")]


def test_task_workspace_read_is_authorized_by_exact_task_link_and_domain(monkeypatch):
    workspace = {"workspace_id": "W1", "workspace_name": "research", "status": "ACTIVE",
                 "current_agent_id": "B"}
    tx = Transaction([], {"W1": workspace})
    calls = []
    monkeypatch.setattr(lineage_api.identity_api, "_require",
                        lambda actor, action: calls.append((actor, action)))
    monkeypatch.setattr(lineage_api.context_merge, "native_id", str)
    monkeypatch.setattr(lineage_api.task_origins, "_domain_member",
                        lambda _tx, agent, domain: (agent, domain) in {("A", "D"), ("B", "D")})
    row, _ = lineage_api._read(
        tx, "A", lineage_api.Ref("WORKSPACE", "W1"), task_graph_domain="D",
        task_workspace_ids={"W1"},
    )
    assert row is workspace
    assert calls == [("A", "workspaces.read")]

    with pytest.raises(PermissionError):
        lineage_api._read(
            tx, "A", lineage_api.Ref("WORKSPACE", "W2"), task_graph_domain="D",
            task_workspace_ids={"W1"},
        )

    monkeypatch.setattr(lineage_api.task_origins, "_domain_member", lambda *_: False)
    with pytest.raises(PermissionError):
        lineage_api._read(
            tx, "A", lineage_api.Ref("WORKSPACE", "W1"), task_graph_domain="D",
            task_workspace_ids={"W1"},
        )


def test_task_graph_keeps_foreign_private_context_hidden(monkeypatch):
    tx = object()
    context = {"context_id": "C1", "workspace_id": "W1", "agent_id": "B",
               "visibility": "PRIVATE", "context_type": "CHECKPOINT", "context_data": "{}",
               "created_at": None}
    monkeypatch.setattr(lineage_api.context_merge, "context_row", lambda *_: context)
    monkeypatch.setattr(lineage_api, "_authorize_task_workspace", lambda *_: {})
    monkeypatch.setattr(lineage_api.context_merge, "authorize_agent", lambda *_: None)

    with pytest.raises(PermissionError, match="private context"):
        lineage_api._read(
            tx, "A", lineage_api.Ref("CONTEXT", "C1"), task_graph_domain="D",
            task_workspace_ids={"W1"},
        )
