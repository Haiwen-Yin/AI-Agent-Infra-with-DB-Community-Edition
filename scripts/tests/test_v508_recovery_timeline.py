"""Recovery facts and presentation pages must be independent."""
import sqlite3

import pytest

from lib import task_attempt_evidence as timeline


@pytest.fixture
def evidence(monkeypatch):
    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    db.executescript("""
        CREATE TABLE CX_TASK_CONTINUITY_ATTEMPTS(ATTEMPT_ID, CONTINUITY_ID, STATUS, STARTED_AT, COMPLETED_AT);
        INSERT INTO CX_TASK_CONTINUITY_ATTEMPTS VALUES ('a','c','FAILED',1,2);
        CREATE TABLE CX_TASK_CONTINUITY_LINKS(CONTINUITY_ID, CANONICAL_TASK_ID, LINK_KIND);
        INSERT INTO CX_TASK_CONTINUITY_LINKS VALUES ('c','task','GRAPH');
        CREATE TABLE CX_PROCESSING_BLOCKS(BLOCK_ID,ATTEMPT_ID,REASON_CODE,CATEGORY,RETRIEVAL_PATH,MATCH_STATE,CREATED_AT);
        CREATE TABLE CX_PROCESSING_RECOVERIES(RECOVERY_ID,BLOCK_ID,ORIGINAL_ATTEMPT_ID,CREATED_AT);
        CREATE TABLE CX_PROCESSING_RECOVERY_STATES(RECOVERY_ID,STATUS);
    """)

    class Tx:
        def query(self, sql, params):
            sql = sql.replace("OFFSET :off ROWS FETCH NEXT :lim ROWS ONLY", "LIMIT :lim OFFSET :off")
            return [{k.lower(): r[k] for k in r.keys()} for r in db.execute(sql, params)]

        def query_one(self, sql, params):
            return next(iter(self.query(sql, params)), None)

    denied = set()

    def read(tx, actor, kind, identifier, **kwargs):
        if kind == "ATTEMPT":
            return {"attempt_id": identifier}, None
        assert kind == "RECOVERY_BLOCK"
        if identifier in denied:
            raise PermissionError
        return {"block_id": identifier}, None

    monkeypatch.setattr(timeline.identity_api, "_dialect", lambda: "pg")
    monkeypatch.setattr(timeline.connection, "execute_transaction_callback", lambda cb: cb(Tx()))
    monkeypatch.setattr(timeline.lineage_api, "_read_task", lambda tx, actor, key: {"plan_id": key})
    monkeypatch.setattr(timeline.lineage_execution, "read", read)

    def seed(n, recover):
        for i in range(1, n + 1):
            block = f"b{i:03}"
            db.execute("INSERT INTO CX_PROCESSING_BLOCKS VALUES (?,'a','NO','GRAPH','NOT_APPLICABLE',NULL,1)", (block,))
            if i in recover:
                db.execute("INSERT INTO CX_PROCESSING_RECOVERIES VALUES (?,?,'a',1)", ("r"+block, block))
                db.execute("INSERT INTO CX_PROCESSING_RECOVERY_STATES VALUES (?,'ACCEPTED')", ("r"+block,))

    yield seed, denied
    db.close()


@pytest.mark.parametrize("count", [24, 25, 26, 51])
def test_late_recovery(evidence, count):
    seed, denied = evidence
    seed(count, {count})
    stage = timeline.read_timeline("reader", "task", "a")["stages"]["recovery"]
    assert stage["status"] == "OBSERVED"
    assert [row["block_id"] for row in stage["records"]] == [f"b{count:03}"]
    assert not stage["limit_reached"]
    denied.add(f"b{count:03}")
    stage = timeline.read_timeline("reader", "task", "a")["stages"]["recovery"]
    assert stage["records"] == [] and not stage["limit_reached"]


def test_independent_recovery_pages_skip_unreadable(evidence):
    seed, denied = evidence
    seed(52, range(1, 53))
    denied.update(f"b{i:03}" for i in range(1, 27))
    first = timeline.read_timeline("reader", "task", "a")["stages"]["recovery"]
    assert [row["block_id"] for row in first["records"]] == [f"b{i:03}" for i in range(27, 52)]
    assert first["limit_reached"] and first["next_cursor"] == "rb051"
    second = timeline.read_timeline("reader", "task", "a", recovery_after=first["next_cursor"])["stages"]["recovery"]
    assert [row["block_id"] for row in second["records"]] == ["b052"]
    assert not second["limit_reached"] and second["next_cursor"] is None
