"""Deterministic embedding provider and independent worker processes."""
import multiprocessing
import os
import sqlite3
from types import SimpleNamespace

import pytest

from lib import embedding_api, embedding_governance as jobs


@pytest.fixture
def queue(monkeypatch, tmp_path):
    db = sqlite3.connect(tmp_path / "jobs.sqlite")
    db.row_factory = sqlite3.Row
    db.executescript("""
        CREATE TABLE CX_EMBEDDING_JOBS(JOB_ID TEXT, JOB_KIND TEXT, SOURCE_SPACE_ID TEXT,
            TARGET_SPACE_ID TEXT, INPUT_JSON TEXT DEFAULT '{}', RESULT_JSON TEXT DEFAULT '{}',
            FENCING_TOKEN INTEGER DEFAULT 1, WORKER_ID TEXT, STATUS TEXT DEFAULT 'PENDING',
            CREATED_AT TIMESTAMP DEFAULT CURRENT_TIMESTAMP, UPDATED_AT TIMESTAMP, COMPLETED_AT TIMESTAMP, LEASE_EXPIRES_AT TIMESTAMP);
        INSERT INTO CX_EMBEDDING_JOBS(JOB_ID, JOB_KIND, TARGET_SPACE_ID) VALUES ('job','INGEST','space');
        CREATE TABLE CX_EMBEDDING_SPACES(SPACE_ID TEXT, CONTRACT_ID TEXT, WRITE_ENABLED TEXT, VALIDATION_STATE TEXT);
        INSERT INTO CX_EMBEDDING_SPACES VALUES ('space','contract','Y','VERIFIED');
        CREATE TABLE CX_EMBEDDING_PROFILES(PROFILE_ID TEXT, VERSION INTEGER, STATUS TEXT);
        INSERT INTO CX_EMBEDDING_PROFILES VALUES ('profile',1,'ACTIVE');
        CREATE TABLE CX_EMBEDDING_CONTRACTS(CONTRACT_ID TEXT, PROFILE_ID TEXT, STATUS TEXT);
        INSERT INTO CX_EMBEDDING_CONTRACTS VALUES ('contract','profile','ACTIVE');
        CREATE TABLE ENTITIES(ENTITY_ID TEXT, ENTITY_TYPE TEXT, TITLE TEXT, CONTENT TEXT, CREATED_AT TIMESTAMP);
        INSERT INTO ENTITIES VALUES ('doc','MEMORY','Title','body',CURRENT_TIMESTAMP);
        CREATE TABLE WRITES(ENTITY_ID TEXT UNIQUE);
    """)

    install_adapter(db, monkeypatch)
    yield db
    db.close()


def install_adapter(db, monkeypatch):
    def query(sql, params):
        return [dict(row) for row in db.execute(sql.replace(" FOR UPDATE", ""), params)]

    def execute(sql, params):
        return db.execute(sql, params).rowcount

    def one(sql, params):
        return next(iter(query(sql, params)), None)

    def transaction(callback):
        with db:
            return callback(SimpleNamespace(query_one=one, execute=execute))

    monkeypatch.setattr(jobs.connection, "execute_query", query)
    monkeypatch.setattr(jobs.connection, "execute_query_one", one)
    monkeypatch.setattr(jobs.connection, "execute", lambda sql, params: transaction(lambda tx: tx.execute(sql, params)))
    monkeypatch.setattr(jobs.connection, "execute_transaction_callback", transaction)
    monkeypatch.setattr(jobs, "_dialect", lambda: "pg")
    monkeypatch.setattr(jobs, "_job_lease_sql", lambda: "datetime('now','+5 minutes')")
    monkeypatch.setattr(jobs, "_job_now", lambda: "CURRENT_TIMESTAMP")
    monkeypatch.setattr(jobs, "_audit", lambda *args: None)
    monkeypatch.setattr(jobs, "_space_row", lambda key: jobs._row(one("SELECT * FROM CX_EMBEDDING_SPACES", {})))
    monkeypatch.setattr(jobs, "_contract_row", lambda key: dict(contract_id=key, profile_id="profile", status="ACTIVE"))
    monkeypatch.setattr(jobs, "_profile_row", lambda key: dict(profile_id=key, execution_mode="PLATFORM_MANAGED",
                                                              version=1, status="ACTIVE"))
    monkeypatch.setattr(jobs, "_managed_write", lambda tx, *args: tx.execute("INSERT INTO WRITES VALUES ('doc')", {}))


def contend(path, worker, barrier, dispatch):
    # Force all workers to observe the same token before competing for the row.
    db = sqlite3.connect(path, timeout=10)
    db.row_factory = sqlite3.Row
    with pytest.MonkeyPatch.context() as patch:
        install_adapter(db, patch)
        query = jobs.connection.execute_query

        def simultaneous(sql, params):
            rows = query(sql, params)
            assert len(rows) == 1
            barrier.wait(timeout=20)
            return rows

        patch.setattr(jobs.connection, "execute_query", simultaneous)
        claims = jobs.claim_jobs(worker)
        if claims:
            if dispatch:
                jobs._start_dispatch(worker, claims[0])
            os._exit(17)  # Abrupt death after the durable transition.
    db.close()


@pytest.mark.parametrize("dispatch", [False, True])
def test_three_process_collision_and_exit(queue, tmp_path, monkeypatch, dispatch):
    ctx = multiprocessing.get_context("spawn")
    barrier = ctx.Barrier(3)
    workers = [ctx.Process(target=contend, args=(tmp_path / "jobs.sqlite", f"worker-{i}", barrier, dispatch))
               for i in range(3)]
    try:
        for process in workers:
            process.start()
        for process in workers:
            process.join(timeout=35)
            assert not process.is_alive()
        assert sorted(p.exitcode for p in workers) == [0, 0, 17]
    finally:
        for process in workers:
            if process.is_alive():
                process.kill()
                process.join()
    actor, token, status = queue.execute(
        "SELECT WORKER_ID,FENCING_TOKEN,STATUS FROM CX_EMBEDDING_JOBS").fetchone()
    assert token == 2 and status == ("DISPATCHING" if dispatch else "CLAIMED")
    assert not jobs.claim_jobs("replacement")
    expire(queue)
    if dispatch:
        assert not jobs.claim_jobs("replacement")
        assert jobs.queue_metrics()["counts"] == {"DISPATCHING": 1}
        assert not queue.execute("SELECT * FROM WRITES").fetchall()
        return
    new, = jobs.claim_jobs("replacement")
    assert new["fencing_token"] == token + 1
    with pytest.raises(jobs.EmbeddingConflict):
        jobs.complete_job(actor, "job", token)
    sent = []
    monkeypatch.setattr(embedding_api, "generate_embedding", lambda content, **kwargs: sent.append(content))
    jobs._run_managed_job("replacement", new)
    jobs.complete_job("replacement", "job", new["fencing_token"])
    assert jobs.queue_metrics() == {"pending": 0, "counts": {"COMPLETED": 1}}
    assert sent == ["Title body"] and queue.execute("SELECT COUNT(*) FROM WRITES").fetchone()[0] == 1


def expire(db):
    db.execute("UPDATE CX_EMBEDDING_JOBS SET LEASE_EXPIRES_AT=CURRENT_TIMESTAMP")
    db.commit()


def test_space_order_and_independent_progress(queue):
    queue.executescript("""
        INSERT INTO CX_EMBEDDING_JOBS(JOB_ID,JOB_KIND,TARGET_SPACE_ID) VALUES ('absent','INGEST','missing');
        INSERT INTO CX_EMBEDDING_SPACES VALUES ('other','contract','Y','VERIFIED');
        INSERT INTO CX_EMBEDDING_JOBS(JOB_ID,JOB_KIND,TARGET_SPACE_ID) VALUES ('second','INGEST','space');
        INSERT INTO CX_EMBEDDING_JOBS(JOB_ID,JOB_KIND,TARGET_SPACE_ID) VALUES ('third','INGEST','other');
    """)
    first, = jobs.claim_jobs("one",limit=1)
    assert first["job_id"] == "job"
    jobs._start_dispatch("one",first)
    expire(queue)
    independent, = jobs.claim_jobs("two",limit=1)
    assert independent["job_id"] == "third"
    jobs.complete_job("two","third",independent["fencing_token"])
    assert not jobs.claim_jobs("three")
    jobs.reconcile_dispatch("one","job",first["fencing_token"],"FINISHED_WITHOUT_COMMIT","Provider confirmed")
    next_job, = jobs.claim_jobs("three")
    assert next_job["job_id"] == "second"


def test_expired_claim_is_reclaimed_and_completed_items_survive_takeover(queue, monkeypatch):
    sends = []
    monkeypatch.setattr(embedding_api, "generate_embedding", lambda content, **kwargs: sends.append(content))
    first, = jobs.claim_jobs("one")
    expire(queue)
    with pytest.raises(jobs.EmbeddingConflict):
        jobs.complete_job("one", "job", first["fencing_token"])
    second, = jobs.claim_jobs("two")
    with pytest.raises(jobs.EmbeddingConflict):
        jobs._start_dispatch("one", first)
    with pytest.raises(jobs.EmbeddingConflict):
        jobs.complete_job("one", "job", second["fencing_token"])
    jobs._run_managed_job("two", second)
    expire(queue)
    result = jobs.run_managed_worker("three")
    assert result["completed"] == 1
    assert sends == ["Title body"]
    assert queue.execute("SELECT COUNT(*) FROM WRITES").fetchone()[0] == 1


@pytest.mark.parametrize("failure", ["timeout", "expired", "changed", "during_write", "profile"])
def test_unresolved_dispatch_never_requeues_or_publishes_stale_results(queue, monkeypatch, failure):
    def generate(*args, **kwargs):
        queue.commit()
        if failure == "timeout":
            raise TimeoutError()
        if failure == "expired":
            expire(queue)
        if failure == "changed":
            queue.execute("UPDATE ENTITIES SET CONTENT='edited'")
            queue.commit()
        if failure == "profile":
            queue.execute("UPDATE CX_EMBEDDING_PROFILES SET VERSION=2")
            queue.commit()
        return [1.0]

    if failure == "during_write":
        queue.execute("""CREATE TRIGGER expire_write AFTER INSERT ON WRITES BEGIN
            UPDATE CX_EMBEDDING_JOBS SET LEASE_EXPIRES_AT=CURRENT_TIMESTAMP;
        END""")
    monkeypatch.setattr(embedding_api, "generate_embedding", generate)
    result = jobs.run_managed_worker("one")
    assert result["details"][0]["status"] == "RECONCILIATION_REQUIRED"
    expire(queue)
    assert not jobs.claim_jobs("two")
    assert queue.execute("SELECT COUNT(*) FROM WRITES").fetchone()[0] == 0
    assert jobs.queue_metrics()["pending"] == 1
    token = result["details"][0]["fencing_token"]
    with pytest.raises(jobs.EmbeddingConflict):
        jobs.reconcile_dispatch("two", "job", token, "NOT_SENT", "Other worker")
    with pytest.raises(jobs.EmbeddingGovernanceError):
        jobs.reconcile_dispatch("one", "job", token, "UNKNOWN", "Awaiting observation")
    jobs.reconcile_dispatch("one", "job", token, "FINISHED_WITHOUT_COMMIT", "Provider confirmed completion")
    assert not jobs.claim_jobs("three")
    assert jobs.queue_metrics()["counts"] == {"FAILED": 1}
