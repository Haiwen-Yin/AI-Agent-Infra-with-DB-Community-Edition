"""The workspace lineage window counts visible nodes across candidate pages."""
import pytest

from lib import lineage_api


@pytest.mark.parametrize("dialect", ["oracle", "yashandb", "postgresql"])
def test_task_step_projection_uses_stored_creation_time(monkeypatch, dialect):
    import sqlite3
    from contextlib import closing
    from lib import lineage_execution

    monkeypatch.setattr(lineage_execution.connection, "DATABASE_DIALECT", dialect)
    monkeypatch.setattr(lineage_execution.context_merge, "native_id", lambda value: value)
    with closing(sqlite3.connect(":memory:")) as db:
        db.row_factory = sqlite3.Row
        db.execute("CREATE TABLE TASK_STEPS (STEP_ID INTEGER, PLAN_ID INTEGER, DESCRIPTION TEXT, STATUS TEXT)")
        db.execute("INSERT INTO TASK_STEPS VALUES (1, 2, 'review', 'PENDING')")
        if dialect == "postgresql":
            db.execute("ALTER TABLE TASK_STEPS ADD CREATED_AT TEXT")
            db.execute("UPDATE TASK_STEPS SET CREATED_AT='2026-11-30'")

        class Transaction:
            def query_one(self, sql, params):
                row = db.execute(sql, params).fetchone()
                return {key.lower(): row[key] for key in row.keys()}

        plans = []
        _, properties = lineage_execution.read(Transaction(), "agent", "STEP", "1",
            read_task=lambda tx, actor, plan: plans.append((actor, plan)))
        assert plans == [("agent", "2")]
        assert properties["label"] == "review"
        assert properties["created_at"] == ("2026-11-30" if dialect == "postgresql" else None)


@pytest.mark.parametrize(("visible_tasks", "limit", "expected", "truncated"), [
    ({"4"}, 2, ["4"], False),
    ({"4", "5"}, 2, ["4"], True),
    ({"4", "5"}, 3, ["4", "5"], False),
    (set(), 2, [], False),
])
def test_workspace_visible_window(monkeypatch, visible_tasks, limit, expected, truncated):
    class Transaction:
        def query(self, sql, params):
            if "FROM WORKSPACE_TASKS" not in sql:
                return []
            assert "ORDER BY PLAN_ID OFFSET :off ROWS FETCH NEXT :lim ROWS ONLY" in sql
            tasks = [{"plan_id": i} for i in range(1, 7)]
            return tasks[params["off"]:params["off"] + params["lim"]]

    def read(tx, actor, ref):
        assert actor == "reader"
        if ref.kind == "WORKSPACE":
            return {"workspace_id": ref.identifier}, {"id": ref.key}
        if ref.identifier not in visible_tasks:
            raise PermissionError
        return {}, {"id": ref.key}

    monkeypatch.setattr(lineage_api, "_read", read)
    monkeypatch.setattr(lineage_api.connection, "execute_transaction_callback", lambda run: run(Transaction()))
    graph = lineage_api.inspect("reader", "WORKSPACE", "W", depth=1, limit=limit)
    children = ["TASK:" + task for task in expected]
    assert [node["id"] for node in graph["nodes"]] == ["WORKSPACE:W", *children]
    assert [edge["to"] for edge in graph["edges"]] == children
    assert graph["limit_reached"] is truncated
