import base64
import json
import os
from pathlib import Path
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from unittest.mock import Mock

import pytest
from lib import connection_crypto as cc, graph_state as graph, model_governance_api as replay
from lib import crypto_rotation as rotation


def key():
    return base64.b64encode(os.urandom(32)).decode()


@pytest.fixture
def host(tmp_path, monkeypatch):
    monkeypatch.setenv("MASTER_DB_KEY", key())
    monkeypatch.delenv("CX_CRYPTO_POLICY_FILE", raising=False)
    path = tmp_path / "policy.json"
    doc = dict(schema="chuanxu-local-policy/v1", product="community", domain="local",
               subject="platform", active="1", versions={"1":dict(key=key(), policy_version=3)},
               writes=["config", "graph-state", "model-replay"])
    def install():
        cc.write_private_json(path, doc)
        monkeypatch.setenv("CX_CRYPTO_POLICY_FILE", str(path))
    return doc, install, path


def test_atomic_config_transition(host, tmp_path, monkeypatch):
    doc, install, path = host
    cfg = tmp_path / "config.json"
    clear = {s:{k:"secret-"+s for k in keys} for s,keys in cc.CONFIG_SECTIONS.items()}
    cc.write_private_json(cfg, clear)
    assert cc.auto_encrypt_config(cfg)
    old = cfg.read_bytes()
    install()
    assert len(cc.rewrap_config(cfg)["changed"]) == 5 and old == cfg.read_bytes()
    with monkeypatch.context() as patch:
        def fail(*_):
            raise OSError("simulated interruption")
        patch.setattr(os, "replace", fail)
        with pytest.raises(OSError):
            cc.rewrap_config(cfg, apply=True)
        assert old == cfg.read_bytes() and not list(tmp_path.glob(".cx-config-*"))
    assert cc.rewrap_config(cfg, apply=True)["applied"]
    saved = cfg.read_bytes()
    assert len(cc.rewrap_config(cfg, apply=True)["skipped"]) == 5 and cfg.read_bytes()==saved
    records = json.loads(saved)
    for name, values in clear.items():
        resolved = getattr(cc, "decrypt_"+name+"_section")(records[name])
        assert values.items() <= resolved.items()
    with pytest.raises(ValueError):
        cc.decrypt_embedding_section(records["llm"])
    doc["versions"]["2"] = dict(key=key(), policy_version=4)
    doc["active"] = "2"
    install()
    assert cc.rewrap_config(cfg, apply=True)["applied"]
    del doc["versions"]["1"]
    install()
    assert len(cc.rewrap_config(cfg)["skipped"]) == 5
    with pytest.raises(ValueError):
        cc.decrypt_database_section(records["database"])
    cli = Path(cc.__file__).parents[1]/"tools/encrypt_config.py"
    result = subprocess.run([sys.executable,str(cli),"verify","--config",str(cfg)],
                            capture_output=True, text=True, check=True)
    assert "secret-" not in result.stdout and result.stdout.count(": OK") == 5
    path.chmod(0o644)
    with pytest.raises(ValueError):
        cc.rewrap_config(cfg)


def test_legacy_and_current_graph_with_same_key_identifier(host):
    doc, install, _ = host
    old = graph.StateKeyring.for_run("r").encode({"a":1},aad="secret")
    install()
    ring = graph.StateKeyring.for_run("r")
    blob = ring.rotate(old, aad="secret")
    assert blob.startswith("aigstate:v2:")
    assert ring.decode(blob,aad="secret") == {"a":1}
    with pytest.raises(ValueError):
        graph.StateKeyring.for_run("another").decode(blob,aad="secret")
    doc["writes"] = []
    install()
    reader = graph.StateKeyring.for_run("r")
    assert reader.decode(blob,aad="secret") == {"a":1}
    with pytest.raises(ValueError):
        reader.rotate(blob,aad="secret")


def test_replay_is_bound_to_request(host, monkeypatch):
    doc, install, _ = host
    install()
    row = replay._replay_snapshot_params("r1", {"result":"example"})
    assert row["key_reference"] == "local:aigcm:v2:1"
    monkeypatch.setattr(replay.connection, "execute_query_one",
                        lambda *_:dict(response_cipher=row["cipher"],response_digest=row["digest"]))
    assert replay.replay_snapshot("r1")["result"] == "example"
    with pytest.raises(replay.ReplayUnavailable):
        replay.replay_snapshot("r2")
    doc["writes"] = []
    install()
    assert replay.replay_snapshot("r1")["replayed"]


@pytest.fixture
def approved(host, monkeypatch):
    doc, install, _ = host
    install()
    binding = rotation._binding(cc.local_policy(), ["A","B"])
    payload = dict(binding=binding, binding_digest=rotation.governed_approval.digest(binding),
                   requested_by="sender", expires_at=(datetime.now(timezone.utc)+timedelta(minutes=5)).isoformat())
    card = dict(action_id="card",action_type=rotation.ACTION,channel_id="CH_PLATFORM_ADMINISTRATION",
                proposed_by="sender",decided_by="reviewer",status="CONFIRMED",payload_json=payload)
    rows = {}
    for request in ["A","B"]:
        obj = {"response":{"text":"private-"+request}}
        rows[request] = dict(response_cipher=cc.encrypt_section(obj),
                             response_digest=replay._digest(obj["response"]),key_reference="master:aigcm:v1")
    def read(sql, args):
        if "CX_ACTION_CARDS" in sql:
            return card
        if "CX_PRINCIPALS" in sql:
            return dict(status="ACTIVE",principal_type="HUMAN")
        return rows[args["rid"]]
    def execute(sql, args):
        if sql.startswith("UPDATE"):
            rows[args["rid"]].update(response_cipher=args["blob_value"],key_reference=args["ref_value"])
        return 1
    tx = Mock(query_one=Mock(side_effect=read),execute=Mock(side_effect=execute))
    monkeypatch.setattr(rotation.connection,"execute_transaction_callback",lambda cb:cb(tx))
    monkeypatch.setattr(rotation.identity_api,"effective_access",lambda *_:{"decision":"ALLOW"})
    monkeypatch.setattr(rotation.identity_api,"_assert_channel_member",Mock())
    monkeypatch.setattr(rotation.edition_features,"EDITION","Enterprise")
    return card, rows, tx


def test_rewrap_stops_and_resumes_without_rewriting_current_rows(approved):
    card, rows, tx = approved
    original = rows["B"]["response_cipher"]
    rows["B"]["response_cipher"] = "unreadable"
    first = rotation.apply_rewrap("sender", ["B","A"], "card")
    assert not first["complete"] and first["items"][1]["decision"]=="UNREADABLE"
    assert rows["B"]["response_cipher"]=="unreadable"
    saved = rows["A"]["response_cipher"]
    rows["B"]["response_cipher"] = original
    second = rotation.apply_rewrap("sender", ["A","B"], "card")
    assert second["complete"] and second["items"][0]["decision"]=="CURRENT"
    assert rows["A"]["response_cipher"]==saved
    events = [call.args[1] for call in tx.execute.call_args_list if "EVIDENCE" in call.args[0]]
    assert len(events)==4 and "private-" not in json.dumps([events,first,second])


@pytest.mark.parametrize("case",["self","changed","expired","unapproved","community","different_actor"])
def test_rewrap_requires_exact_live_approval(approved,monkeypatch,case):
    card, rows, tx = approved
    if case=="self":
        card["decided_by"]="sender"
    if case=="expired":
        card["payload_json"]["expires_at"]="2020-01-01T00:00:00+00:00"
    if case=="unapproved":
        card["status"]="PROPOSED"
    if case=="community":
        monkeypatch.setattr(rotation.edition_features,"EDITION","Community")
    with pytest.raises(PermissionError):
        rotation.apply_rewrap("other" if case=="different_actor" else "sender",
                              ["A"] if case=="changed" else ["A","B"],"card")
    tx.execute.assert_not_called()
