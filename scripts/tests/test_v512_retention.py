"""Backup holds remain scoped to a writer epoch even after rotation."""
import sqlite3
from unittest.mock import Mock

import pytest
from lib import crypto_cluster as cluster, crypto_rotation


@pytest.fixture
def ledger(monkeypatch):
    monkeypatch.setattr(cluster.connection,"DATABASE_DIALECT","pg")
    db=sqlite3.connect(":memory:")
    db.row_factory=lambda cur,row:{c[0].lower():v for c,v in zip(cur.description,row)}
    db.executescript("""
        CREATE TABLE cx_crypto_policies(scope_id,policy_version,key_version,provider_id,policy_status,purpose);
        INSERT INTO cx_crypto_policies VALUES ('a',1,'old','local','HISTORICAL','model-replay'),
            ('a',2,'new','local','ACTIVE','model-replay'),('b',1,'other','local','HISTORICAL','model-replay');
        CREATE TABLE cx_crypto_evidence(evidence_id TEXT PRIMARY KEY,scope_id,policy_version,actor_id,
            correlation_id,operation_name,decision_code,object_digest,observed_at);
        CREATE TABLE cx_model_replay_snapshots(key_reference);
        INSERT INTO cx_model_replay_snapshots VALUES('local:aigcm:v2:new');
    """)
    class Tx:
        def query_one(self,sql,params):
            return db.execute(sql.replace(" FOR UPDATE",""),params).fetchone()

        def execute(self,sql,params):
            return db.execute(sql,params).rowcount
    try:
        yield Tx()
    finally:
        db.close()


def test_hold_does_not_cross_epochs_or_subjects(ledger):
    def check(scope,version,backup=None):
        return cluster._retention(ledger,{"scope_id":scope},"owner",version,backup)
    hold=check("a",1,"a"*64)
    assert check("a",1,"a"*64)==hold
    assert ledger.query_one("SELECT COUNT(*) AS n FROM cx_crypto_evidence",{})["n"]==1
    assert check("b",1)["reasons"]==["OFFLINE_INVENTORY_UNVERIFIED"]
    assert check("a",2)["reasons"]==["ACTIVE_WRITER","SNAPSHOT_RETAINED"]
    result=check("a",1)
    assert result["status"]=="BLOCKED" and result["reasons"]==["BACKUP_RETAINED"]
    assert ledger.query_one("SELECT decision_code FROM cx_crypto_evidence WHERE correlation_id=:ref",
                            {"ref":result["reference"]})["decision_code"]=="BACKUP_RETAINED"
    with pytest.raises(cluster.Blocked):
        check("a",3)


def test_unauthorized_and_malformed_requests_cannot_write(monkeypatch):
    transaction=Mock()
    monkeypatch.setattr(cluster.connection,"execute_transaction_callback",transaction)
    monkeypatch.setattr(crypto_rotation.edition_features,"EDITION","Community")
    with pytest.raises(PermissionError):
        cluster.retention("owner",1)
    monkeypatch.setattr(crypto_rotation.edition_features,"EDITION","Enterprise")
    monkeypatch.setattr(crypto_rotation.identity_api,"_require",Mock())
    for version,backup in [(True,None),(0,None),(1,"invalid"),(1,"a"*64+"\n")]:
        with pytest.raises(ValueError):
            cluster.retention("owner",version,backup)
    transaction.assert_not_called()
