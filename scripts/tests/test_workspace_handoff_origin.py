"""A handoff follows the predecessor's evidence even while sibling branches advance."""
import sqlite3

from lib import workspace_api


def test_handoff_origin_and_workspace_history(monkeypatch):
    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    db.create_function("TO_CHAR", 2, lambda value, _: value[:19])
    db.executescript("""
        CREATE TABLE agent_session (session_id TEXT, workspace_id TEXT, branch_id TEXT);
        CREATE TABLE workspace_context (context_id TEXT, workspace_id TEXT, agent_id TEXT,
          session_id TEXT, context_type TEXT, context_data TEXT, parent_context_id TEXT,
          branch_id TEXT, created_at TEXT);
        INSERT INTO agent_session VALUES ('current','W','main'), ('legacy','W',NULL),
          ('empty','W',NULL);
    """)
    rows = [
        ("Z", "current", "main"), ("Y", None, "main"), ("X", "legacy", None),
        ("U", "other", "main"), ("V", "current", "sibling"), ("A", None, "sibling"),
    ]
    for i, (identifier, session, branch) in enumerate(rows):
        db.execute("INSERT INTO workspace_context VALUES (?,'W','agent',?,'CHECKPOINT','{}',NULL,?,?)",
                   (identifier, session, branch, f"2026-12-04 10:00:00.{i}"))

    def query(sql, params):
        sql = sql.replace("FETCH FIRST 1 ROWS ONLY", "LIMIT 1").replace("FETCH FIRST :lim ROWS ONLY", "LIMIT :lim")
        return [{key.lower(): row[key] for key in row.keys()} for row in db.execute(sql, params)]

    monkeypatch.setattr(workspace_api, "_context_read_table", lambda: "workspace_context")
    monkeypatch.setattr(workspace_api, "execute_query", query)
    monkeypatch.setattr(workspace_api, "execute_query_one", lambda sql, params: next(iter(query(sql, params)), None))
    try:
        assert workspace_api.get_latest_context("W")["context_id"] == "A"
        assert workspace_api.get_latest_context("W", session_id="current")["context_id"] == "Y"
        assert workspace_api.get_latest_context("W", session_id="legacy")["context_id"] == "X"
        assert workspace_api.get_latest_context("W", session_id="empty") is None
        assert [r["context_id"] for r in workspace_api.get_context_chain("W")] == list("AVUXYZ")
        assert [r["context_id"] for r in workspace_api.get_context_chain("W", branch_id="main")] == list("UYZ")
    finally:
        db.close()
