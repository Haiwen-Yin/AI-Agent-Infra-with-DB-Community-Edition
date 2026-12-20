"""A partially configured launcher must never count as a ready sandbox."""
from unittest.mock import Mock

import pytest
from lib import linux_runtime_backend as backend


@pytest.mark.parametrize("incomplete",[
    {"cap_eff":"000001ffffffffff"}, {"readonly_rootfs":False}, {"no_new_privileges":False}])
def test_wait_for_final_evidence(monkeypatch,incomplete):
    record=dict(backend="bwrap",uid=224001,gid=224001,seccomp=True,
        private_namespaces=dict.fromkeys(("pid","mnt","net","user","ipc","uts"),True),
        cap_eff="0000000000000000",readonly_rootfs=True,no_new_privileges=True,private_proc=True,
        cgroup_limits={"memory.max":"134217728","pids.max":"16","cpu.max":"50000 100000"},
        network_default_deny=True,boundaries=["process","filesystem","ipc","network","resource","credential"],
        evidence_ref="synthetic",host_identity="systemd-dynamic-user",sandbox_uid=220000,sandbox_gid=220000)
    child=Mock()
    child.poll.return_value=None
    unit=backend.LinuxRuntimeProcess("test",child,"policy","root",[],220000,220000,None,"unused")
    monkeypatch.setattr(backend,"_systemctl_properties",lambda _:dict(MainPID="2",ActiveState="active"))
    sample=Mock(side_effect=[dict(record,**incomplete),record])
    monkeypatch.setattr(backend,"collect_process_evidence",sample)
    assert unit.wait_until_active() is record
    assert sample.call_count==2
