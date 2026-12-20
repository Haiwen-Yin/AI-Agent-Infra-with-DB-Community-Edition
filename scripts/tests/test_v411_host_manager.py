import json
from pathlib import Path

import pytest

try:
    from shared.lib import host_manager, host_provisioning
except ModuleNotFoundError:  # generated edition package
    from lib import host_manager, host_provisioning


def request(action, **values):
    return {
        "protocol": host_manager.HOST_MANAGER_PROTOCOL,
        "action": action,
        "request_id": "request-123",
        "idempotency_key": "idempotency-123",
        **values,
    }


def test_host_manager_rejects_shell_and_unknown_actions(tmp_path):
    manager = host_manager.HostManager(host_manager.HostManagerConfig(tmp_path, 200000, 200999))
    with pytest.raises(host_manager.HostManagerError, match="unsupported"):
        manager.execute(request("shell", command="rm -rf /"))
    with pytest.raises(host_manager.HostManagerError, match="agent_id"):
        manager._instance_dir("../../root", "instance-1")


def test_provision_derives_paths_and_enforces_reserved_identity(tmp_path, monkeypatch):
    monkeypatch.setattr(host_manager.os, "geteuid", lambda: 0)
    manager = host_manager.HostManager(host_manager.HostManagerConfig(tmp_path, 200000, 200999))
    response = manager.execute(request(
        "provision", agent_id="AGENT-1", instance_id="INSTANCE-1",
        uid=200001, gid=200001,
    ))
    runtime = manager._instance_dir("AGENT-1", "INSTANCE-1")
    assert response["result"]["runtime_dir"] == str(runtime)
    assert not runtime.exists()
    marker_path = manager._lease_record("AGENT-1", "INSTANCE-1")
    marker = json.loads(marker_path.read_text())
    assert marker["uid"] == 200001
    assert marker["host_identity"] == "systemd-dynamic-user"
    assert marker["mode"] == "0700"
    with pytest.raises(host_manager.HostManagerError, match="reserved"):
        manager.execute(request(
            "provision", request_id="request-124", idempotency_key="idempotency-124",
            agent_id="AGENT-2", instance_id="INSTANCE-2", uid=1001, gid=1001,
        ))


@pytest.mark.parametrize("handoff", [False, True])
def test_release_is_bounded_to_managed_runtime(tmp_path, monkeypatch, handoff):
    if handoff:
        (tmp_path / "evidence").mkdir(mode=0o750)
    monkeypatch.setattr(host_manager.os, "geteuid", lambda: 0)
    manager = host_manager.HostManager(host_manager.HostManagerConfig(tmp_path, 200000, 200999))
    monkeypatch.setattr(host_manager.subprocess, "run", lambda *_args, **_kwargs:
                        __import__("subprocess").CompletedProcess([], 0, "MainPID=0\nActiveState=inactive\n", ""))
    manager.execute(request("provision", agent_id="AGENT-1", instance_id="INSTANCE-1", uid=200001, gid=200001))
    released = manager.execute(request(
        "release", request_id="request-125", idempotency_key="idempotency-125",
        agent_id="AGENT-1", instance_id="INSTANCE-1",
    ))
    assert released["result"]["state"] == "RELEASED"
    assert tmp_path.stat().st_mode & 0o777 == (0o710 if handoff else 0o700)
    assert not manager._lease_record("AGENT-1", "INSTANCE-1").exists()


def test_release_preserves_identity_while_a_process_uses_the_leased_uid(tmp_path, monkeypatch):
    monkeypatch.setattr(host_manager.os, "geteuid", lambda: 0)
    manager = host_manager.HostManager(host_manager.HostManagerConfig(tmp_path, 200000, 200999))
    monkeypatch.setattr(host_manager.subprocess, "run", lambda *_args, **_kwargs:
                        __import__("subprocess").CompletedProcess([], 0, "MainPID=0\nActiveState=inactive\n", ""))
    manager.execute(request("provision", agent_id="AGENT-1", instance_id="INSTANCE-1", uid=200001, gid=200001))
    runtime = manager._instance_dir("AGENT-1", "INSTANCE-1")
    runtime.parent.mkdir(parents=True, exist_ok=True)
    (tmp_path / "unmanaged").mkdir()
    runtime.symlink_to(tmp_path / "unmanaged")
    with pytest.raises(host_manager.HostManagerError, match="exact systemd private target"):
        manager.execute(request("release", agent_id="AGENT-1", instance_id="INSTANCE-1"))
    assert manager._lease_record("AGENT-1", "INSTANCE-1").is_file()


def test_systemd_dynamic_state_directory_is_instance_scoped_and_stable():
    first = host_manager.HostManager._systemd_state_directory("AGENT-1", "INSTANCE-1")
    assert first == host_manager.HostManager._systemd_state_directory("AGENT-1", "INSTANCE-1")
    assert first != host_manager.HostManager._systemd_state_directory("AGENT-2", "INSTANCE-1")
    assert first.startswith("chuanxu-runtime/agents/AGENT-1/INSTANCE-1-")


def test_host_manager_service_keeps_strict_protection_without_account_file_writes():
    service = Path(__file__).resolve().parents[1] / "scripts/systemd/chuanxu-host-manager.service.in"
    lines = service.read_text(encoding="utf-8").splitlines()
    writable = next(line for line in lines if line.startswith("ReadWritePaths="))
    paths = set(writable.split("=", 1)[1].split())
    assert "ProtectSystem=strict" in lines
    assert paths == {"/run/chuanxu", "/var/lib/chuanxu-runtime"}
    assert not any(path.startswith("/etc/") for path in paths)


def test_dynamic_state_parent_directories_are_not_listable_by_peer_identities(tmp_path, monkeypatch):
    monkeypatch.setattr(host_manager.os, "geteuid", lambda: 0)
    manager = host_manager.HostManager(host_manager.HostManagerConfig(tmp_path, 200000, 200999))
    result = manager.execute(request("provision", agent_id="AGENT-PRIVATE", instance_id="INSTANCE-1",
                                     uid=200001, gid=200001))
    runtime = Path(result["result"]["runtime_dir"])
    assert (tmp_path / "agents").stat().st_mode & 0o777 == 0o711
    assert (tmp_path / "agents/AGENT-PRIVATE").stat().st_mode & 0o777 == 0o711
    assert not runtime.exists()


def test_preflight_response_has_all_required_checks(monkeypatch, tmp_path):
    monkeypatch.setattr(host_manager, "_glibc_version", lambda: (2, 34))
    monkeypatch.setattr(host_manager, "_os_release", lambda path="": {"ID": "ol", "VERSION_ID": "9.8"})
    monkeypatch.setattr(host_manager.shutil, "which", lambda name: f"/usr/bin/{name}")
    monkeypatch.setattr(host_manager.ctypes, "CDLL", lambda name: object())
    original_is_file = Path.is_file
    original_is_dir = Path.is_dir
    original_read = Path.read_text
    monkeypatch.setattr(Path, "is_file", lambda self: True if str(self).endswith("cgroup.controllers") else original_is_file(self))
    monkeypatch.setattr(Path, "is_dir", lambda self: True if str(self) == "/run/systemd/system" else original_is_dir(self))
    monkeypatch.setattr(Path, "read_text", lambda self, **kwargs: "cpu memory pids" if str(self).endswith("cgroup.controllers") else original_read(self, **kwargs))
    result = host_manager.collect_preflight()
    assert result["passed"] is True
    assert all(result["checks"].values())


@pytest.mark.parametrize("settings,expected",[
    (("no","no"),"DISABLED"),(("without-password",),"PERMITTED"),
    (("no","yes"),"PERMITTED"),(("no",None),"UNKNOWN"),
])
def test_root_login_configuration_is_checked_at_reporting_time(monkeypatch,settings,expected):
    from types import SimpleNamespace
    values=iter(settings)
    def read(argv,**kwargs):
        assert argv[:2]==["/usr/sbin/sshd","-T"] and kwargs["check"]
        value=next(values)
        if value is None:
            raise OSError()
        return SimpleNamespace(stdout=f"permitrootlogin {value}\n")
    monkeypatch.setattr(host_manager.os,"geteuid",lambda:0)
    monkeypatch.setattr(host_manager.subprocess,"run",read)
    assert host_manager.root_login_policy()==expected


class _ReceiptTx:
    def __init__(self):
        self.statements = []

    def query_one(self, sql, params=None):
        return None

    def execute(self, sql, params=None):
        self.statements.append((sql, params or {}))


def test_token_authenticated_receipt_requires_full_lifecycle(monkeypatch):
    evidence = {
        "passed": True,
        "checks": {name: True for name in (
            "linux_x86_64", "glibc_2_34", "systemd", "cgroup_v2", "bubblewrap", "libseccomp"
        )},
    }
    with pytest.raises(host_provisioning.HostProvisioningError, match="lifecycle"):
        host_provisioning.record_authenticated_host_receipt(
            "NODE-1", evidence, lifecycle_passed=False,
            root_remote_login="DISABLED", recovery_channel="console:vm-1",
            host_manager_version="v4.4.11",
        )
    tx = _ReceiptTx()
    monkeypatch.setattr(host_provisioning.connection, "execute_transaction_callback", lambda callback: callback(tx))
    monkeypatch.setattr(host_provisioning, "_audit", lambda *args: None)
    for policy in (None,"UNKNOWN","PERMITTED"):
        with pytest.raises(host_provisioning.HostProvisioningError,match="remote root"):
            host_provisioning.record_authenticated_host_receipt(
                "NODE-1",dict(evidence,root_login_policy=policy),lifecycle_passed=True,
                root_remote_login="DISABLED",recovery_channel="console:vm-1",host_manager_version="v5.1.2")
    assert not tx.statements
    evidence["root_login_policy"]="DISABLED"
    result = host_provisioning.record_authenticated_host_receipt(
        "NODE-1", evidence, lifecycle_passed=True,
        root_remote_login="DISABLED", recovery_channel="console:vm-1",
        host_manager_version="v4.4.11",
    )
    assert result["bootstrap_state"] == "VERIFIED"
    assert any("CX_RUNTIME_HOST_PROFILES" in sql for sql, _ in tx.statements)
    assert any("RUNTIME_VERIFIED" in sql for sql, _ in tx.statements)


@pytest.mark.parametrize("existing",[True,False])
@pytest.mark.parametrize("policy",["DISABLED","PERMITTED","UNKNOWN",None])
def test_manual_completion_requires_post_handoff_preflight(monkeypatch,existing,policy):
    from unittest.mock import Mock
    tx=Mock()
    tx.query_one.side_effect=[dict(node_id="A"),dict(node_id="A") if existing else None]
    monkeypatch.setattr(host_provisioning,"_require",Mock())
    monkeypatch.setattr(host_provisioning,"_audit",Mock())
    monkeypatch.setattr(host_provisioning.connection,"execute_transaction_callback",lambda f:f(tx))
    evidence=dict(checks=dict.fromkeys(("linux_x86_64","glibc_2_34","systemd","cgroup_v2",
                                       "bubblewrap","libseccomp"),True),passed=True,root_login_policy=policy)
    host_provisioning.record_preflight("admin","A",evidence,"fixture")
    state=tx.execute.call_args.args[1]["root_state"]
    assert (state=="DISABLED")==(policy=="DISABLED")
    tx.query_one.side_effect=[dict(node_id="A",bootstrap_state="PREFLIGHT_PASSED",root_remote_login=state)]
    def complete():
        return host_provisioning.complete_bootstrap("admin","A",host_manager_version="5.1.2",
            recovery_channel="console",root_remote_login="DISABLED",reason="fixture")
    if policy=="DISABLED":
        assert complete()["bootstrap_state"]=="VERIFIED"
    else:
        with pytest.raises(host_provisioning.HostProvisioningError,match="preflight"):
            complete()
        assert tx.execute.call_count==1
