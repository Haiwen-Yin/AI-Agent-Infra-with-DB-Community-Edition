import pytest

from lib import lineage_api


class Transaction:
    def __init__(self, row):
        self.row = row
        self.statement = None
        self.params = None

    def query_one(self, statement, params):
        self.statement = statement
        self.params = params
        return self.row


@pytest.mark.parametrize("plan_id", ["task-17", 17])
def test_task_authority_projects_only_dispatch_linked_to_exact_task(monkeypatch, plan_id):
    task = {"plan_id": plan_id, "agent_id": "agent-2"}
    dispatch = {
        "dispatch_id": "dispatch-9",
        "sender_principal_id": "agent-1",
        "receiver_agent_id": "agent-2",
        "context_ref": "ctx-5",
        "snapshot_digest": "sha256:abc",
        "expected_version": "v3",
        "branch_policy": "FORK",
        "transport": "DB_MEDIATED",
        "status": "DELIVERED",
        "created_at": "2026-12-02T10:00:00Z",
    }
    transaction = Transaction(dispatch)
    required = []
    monkeypatch.setattr(lineage_api.identity_api, "_require", lambda actor, permission: required.append((actor, permission)))
    def read_task(tx, actor, identifier):
        required.append((actor, "task-authority-rechecked"))
        assert identifier == str(plan_id)
        return task

    monkeypatch.setattr(lineage_api, "_read_task", read_task)

    result = lineage_api._read_task_linked_dispatch(transaction, "reviewer", str(plan_id), "dispatch-9")

    assert result is dispatch
    assert required == [("reviewer", "tasks.read"), ("reviewer", "task-authority-rechecked")]
    assert "c.CANONICAL_TASK_ID=:task" in transaction.statement
    assert "c.LINK_KIND='DB4A2A'" in transaction.statement
    assert transaction.params == {"task": str(plan_id), "dispatch": "dispatch-9"}


def test_task_authority_does_not_project_unlinked_dispatch(monkeypatch):
    transaction = Transaction(None)
    monkeypatch.setattr(lineage_api.identity_api, "_require", lambda *_: None)
    monkeypatch.setattr(lineage_api, "_read_task", lambda *_: {"plan_id": "task-17"})

    try:
        lineage_api._read_task_linked_dispatch(transaction, "reviewer", "task-17", "dispatch-9")
    except PermissionError as error:
        assert "not linked" in str(error)
    else:
        raise AssertionError("unlinked dispatch must remain unavailable")


def test_dispatch_projection_marks_reference_only_and_exposes_audit_fields():
    row = {
        "dispatch_id": "dispatch-9",
        "sender_principal_id": "agent-1",
        "receiver_agent_id": "agent-2",
        "context_ref": "ctx-5",
        "snapshot_digest": "sha256:abc",
        "expected_version": "v3",
        "branch_policy": "FORK",
        "transport": "DB_MEDIATED",
        "status": "DELIVERED",
        "created_at": "2026-12-02T10:00:00Z",
    }

    node = lineage_api._dispatch_node(lineage_api.Ref("DB4A2A", "dispatch-9"), row, access_basis="TASK_LINK")

    assert node["access_basis"] == "TASK_LINK"
    assert node["context_access"] == "REFERENCE_ONLY"
    assert node["sender_principal_id"] == "agent-1"
    assert node["receiver_agent_id"] == "agent-2"
    assert node["snapshot_digest"] == "sha256:abc"
