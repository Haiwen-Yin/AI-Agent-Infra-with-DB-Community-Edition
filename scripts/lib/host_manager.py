"""Root-owned structured host operations for Agent runtime provisioning.

The module is intentionally transport-neutral. A systemd service can expose it
through a protected Unix socket; callers never submit shell text or host paths.
"""

from __future__ import annotations

from dataclasses import dataclass
import ctypes
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
from typing import Any, Mapping


HOST_MANAGER_PROTOCOL = "chuanxu-host-manager/v1"
SUPPORTED_ACTIONS = frozenset({"preflight", "provision", "release", "revoke", "status"})
_IDENTIFIER = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}$")
_MIN_GLIBC = (2, 34)


class HostManagerError(ValueError):
    pass


def _identifier(value: Any, field: str) -> str:
    text = str(value or "").strip()
    if not _IDENTIFIER.fullmatch(text):
        raise HostManagerError(f"invalid {field}")
    return text


def _glibc_version() -> tuple[int, int] | None:
    name, version = platform.libc_ver()
    match = re.match(r"^(\d+)\.(\d+)", version or "")
    return (int(match.group(1)), int(match.group(2))) if name.lower() == "glibc" and match else None


def _os_release(path: str = "/etc/os-release") -> dict[str, str]:
    values: dict[str, str] = {}
    try:
        for line in Path(path).read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                key, value = line.split("=", 1)
                values[key] = value.strip().strip('"')
    except OSError:
        pass
    return values


def root_login_policy() -> str:
    """Check the local OpenSSH configuration, independently of the install receipt."""
    if os.geteuid()!=0:
        return "UNKNOWN"
    try:
        for context in ([],["-C","user=root,host=localhost,addr=127.0.0.1"]):
            result=subprocess.run(["/usr/sbin/sshd","-T",*context],capture_output=True,
                                  text=True,timeout=3,check=True,env={"LC_ALL":"C"})
            values=[line.split()[1:] for line in result.stdout.splitlines()
                    if line.lower().startswith("permitrootlogin ")]
            if len(values)!=1 or len(values[0])!=1:
                return "UNKNOWN"
            if values[0][0]!="no":
                return "PERMITTED"
    except (OSError,UnicodeError,subprocess.SubprocessError):
        return "UNKNOWN"
    return "DISABLED"


def collect_preflight() -> dict[str, Any]:
    """Collect deterministic host capability evidence without changing state."""
    glibc = _glibc_version()
    release = _os_release()
    cgroup = Path("/sys/fs/cgroup/cgroup.controllers")
    controllers = set(cgroup.read_text(encoding="ascii").split()) if cgroup.is_file() else set()
    commands = {
        name: bool(shutil.which(name))
        for name in ("systemctl", "systemd-run", "bwrap")
    }
    try:
        ctypes.CDLL("libseccomp.so.2")
        seccomp = True
    except OSError:
        seccomp = False
    checks = {
        "linux_x86_64": platform.system() == "Linux" and platform.machine().lower() in {"x86_64", "amd64"},
        "glibc_2_34": bool(glibc and glibc >= _MIN_GLIBC),
        "systemd": commands["systemctl"] and commands["systemd-run"] and Path("/run/systemd/system").is_dir(),
        "cgroup_v2": {"cpu", "memory", "pids"}.issubset(controllers),
        "bubblewrap": commands["bwrap"],
        "libseccomp": seccomp,
    }
    return {
        "protocol": HOST_MANAGER_PROTOCOL,
        "supported_baseline": "RHEL 9.8+ (Oracle Linux 9.8+) or equivalent",
        "os_id": release.get("ID", ""),
        "os_version": release.get("VERSION_ID", ""),
        "kernel": platform.release(),
        "glibc": ".".join(map(str, glibc)) if glibc else "unknown",
        "controllers": sorted(controllers),
        "root_login_policy": root_login_policy(),
        "checks": checks,
        "passed": all(checks.values()),
    }


@dataclass(frozen=True)
class HostManagerConfig:
    runtime_root: Path = Path("/var/lib/chuanxu-runtime")
    uid_min: int = 200000
    uid_max: int = 299999

    def validate_identity(self, uid: int, gid: int) -> None:
        if uid != gid or not self.uid_min <= uid <= self.uid_max:
            raise HostManagerError("UID/GID is outside the reserved runtime range")


class HostManager:
    def __init__(self, config: HostManagerConfig | None = None) -> None:
        self.config = config or HostManagerConfig()

    def _instance_dir(self, agent_id: str, instance_id: str) -> Path:
        relative = self._systemd_state_directory(agent_id, instance_id).removeprefix("chuanxu-runtime/")
        return self.config.runtime_root / relative

    def _lease_record(self, agent_id: str, instance_id: str) -> Path:
        return (self.config.runtime_root / "leases" / _identifier(agent_id, "agent_id")
                / (_identifier(instance_id, "instance_id") + ".json"))

    @staticmethod
    def _systemd_state_directory(agent_id: str, instance_id: str) -> str:
        from .linux_runtime_backend import runtime_state_directory
        return runtime_state_directory(_identifier(agent_id, "agent_id"),
                                       _identifier(instance_id, "instance_id"))

    def _ensure_root(self, path: Path, mode: int) -> None:
        try:
            path.mkdir(mode=mode, parents=True, exist_ok=True)
            info = path.lstat()
        except OSError as exc:
            raise HostManagerError("managed runtime root is unavailable") from exc
        if path.is_symlink() or not path.is_dir() or info.st_uid != 0:
            raise HostManagerError("managed runtime root has an unsafe owner or type")
        os.chmod(path, mode)

    @staticmethod
    def _require_root() -> None:
        if os.geteuid() != 0:
            raise PermissionError("host mutation requires the root-owned Host Manager")

    def execute(self, request: Mapping[str, Any]) -> dict[str, Any]:
        if request.get("protocol") != HOST_MANAGER_PROTOCOL:
            raise HostManagerError("unsupported Host Manager protocol")
        action = str(request.get("action") or "").lower()
        if action not in SUPPORTED_ACTIONS:
            raise HostManagerError("unsupported Host Manager action")
        request_id = _identifier(request.get("request_id"), "request_id")
        idempotency_key = _identifier(request.get("idempotency_key"), "idempotency_key")
        if action == "preflight":
            result = collect_preflight()
        else:
            self._require_root()
            handler = getattr(self, f"_{action}")
            result = handler(request)
        return {"protocol": HOST_MANAGER_PROTOCOL, "request_id": request_id,
                "idempotency_key": idempotency_key, "action": action,
                "status": "SUCCEEDED", "result": result}

    def _provision(self, request: Mapping[str, Any]) -> dict[str, Any]:
        agent_id = _identifier(request.get("agent_id"), "agent_id")
        instance_id = _identifier(request.get("instance_id"), "instance_id")
        uid, gid = int(request.get("uid") or 0), int(request.get("gid") or 0)
        self.config.validate_identity(uid, gid)
        target = self._instance_dir(agent_id, instance_id)
        lease = self._lease_record(agent_id, instance_id)
        self._ensure_root(self.config.runtime_root, 0o711)
        self._ensure_root(self.config.runtime_root / "agents", 0o711)
        self._ensure_root(self.config.runtime_root / "agents" / agent_id, 0o711)
        self._ensure_root(self.config.runtime_root / "leases", 0o700)
        self._ensure_root(lease.parent, 0o700)
        record = {"agent_id": agent_id, "instance_id": instance_id, "uid": uid, "gid": gid,
                  "state_directory": self._systemd_state_directory(agent_id, instance_id),
                  "host_identity": "systemd-dynamic-user", "mode": "0700"}
        if lease.exists():
            if lease.is_symlink() or not lease.is_file():
                raise HostManagerError("runtime lease record has an unsafe type")
            existing = json.loads(lease.read_text(encoding="ascii"))
            if existing != record:
                raise HostManagerError("existing runtime lease does not match the requested identity")
        else:
            temporary = lease.with_name(lease.name + ".tmp")
            temporary.write_text(json.dumps(record, sort_keys=True) + "\n", encoding="ascii")
            temporary.chmod(0o600)
            os.replace(temporary, lease)
        return {"runtime_dir": str(target), "uid": uid, "gid": gid,
                "host_identity": "systemd-dynamic-user", "state": "PROVISIONED"}

    def _status(self, request: Mapping[str, Any]) -> dict[str, Any]:
        agent_id = _identifier(request.get("agent_id"), "agent_id")
        instance_id = _identifier(request.get("instance_id"), "instance_id")
        target = self._instance_dir(agent_id, instance_id)
        lease = self._lease_record(agent_id, instance_id)
        if not lease.is_file() or lease.is_symlink():
            return {"runtime_dir": str(target), "provisioned": False}
        value = json.loads(lease.read_text(encoding="ascii"))
        expected = {"agent_id": agent_id, "instance_id": instance_id,
                    "state_directory": self._systemd_state_directory(agent_id, instance_id),
                    "host_identity": "systemd-dynamic-user", "mode": "0700"}
        if any(value.get(key) != item for key, item in expected.items()):
            raise HostManagerError("runtime lease record identity is inconsistent")
        from .linux_runtime_backend import safe_unit_name
        properties = subprocess.run(["/usr/bin/systemctl", "show", safe_unit_name(agent_id, instance_id),
                                     "--property=MainPID,ActiveState,DynamicUser"],
                                    check=False, capture_output=True, text=True, timeout=5)
        observed = dict(line.split("=", 1) for line in properties.stdout.splitlines() if "=" in line)
        active = properties.returncode == 0 and observed.get("ActiveState") == "active" and int(observed.get("MainPID") or 0) > 0
        return {"runtime_dir": str(target), "provisioned": True, "active": active,
                "uid": value.get("uid"), "gid": value.get("gid"),
                "host_identity": value.get("host_identity"),
                "dynamic_user_active": observed.get("DynamicUser") == "yes" if active else False}

    def _revoke(self, request: Mapping[str, Any]) -> dict[str, Any]:
        from .linux_runtime_backend import safe_unit_name
        agent = _identifier(request.get("agent_id"), "agent_id")
        instance = _identifier(request.get("instance_id"), "instance_id")
        unit = safe_unit_name(agent, instance)
        subprocess.run(["/usr/bin/systemctl", "stop", unit], check=False,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=15)
        return {"unit": unit, "state": "REVOKED"}

    def _release(self, request: Mapping[str, Any]) -> dict[str, Any]:
        agent_id = _identifier(request.get("agent_id"), "agent_id")
        instance_id = _identifier(request.get("instance_id"), "instance_id")
        target = self._instance_dir(agent_id, instance_id)
        lease = self._lease_record(agent_id, instance_id)
        if not lease.is_file() or lease.is_symlink():
            return {"runtime_dir": str(target), "state": "RELEASED", "idempotent": True}
        value = json.loads(lease.read_text(encoding="ascii"))
        if (value.get("agent_id"), value.get("instance_id")) != (agent_id, instance_id):
            raise HostManagerError("runtime marker identity does not match the managed Agent Instance")
        uid, gid = int(value.get("uid") or 0), int(value.get("gid") or 0)
        self.config.validate_identity(uid, gid)
        from .linux_runtime_backend import safe_unit_name
        unit = safe_unit_name(agent_id, instance_id)
        subprocess.run(["/usr/bin/systemctl", "stop", unit], check=False,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=15)
        observed = subprocess.run(["/usr/bin/systemctl", "show", unit,
                                  "--property=MainPID,ActiveState"], check=False,
                                 capture_output=True, text=True, timeout=5)
        values = dict(line.split("=", 1) for line in observed.stdout.splitlines() if "=" in line)
        if values.get("ActiveState") == "active" or int(values.get("MainPID") or 0) > 0:
            raise HostManagerError("runtime systemd unit is still active; refuse lease release")
        self._remove_dynamic_state_directory(target, value["state_directory"])
        lease.unlink()
        for parent in (lease.parent, lease.parent.parent):
            try:
                parent.rmdir()
            except OSError:
                pass
        try:
            target.parent.rmdir()
        except OSError:
            pass
        agents_root = self.config.runtime_root / "agents"
        if agents_root.exists() and not any(agents_root.iterdir()):
            agents_root.rmdir()
            root = self.config.runtime_root
            evidence = root / "evidence"
            # Keep installer-managed receipts reachable after the last lease.
            handoff = (not evidence.is_symlink() and evidence.is_dir()
                       and evidence.stat().st_uid == 0 and evidence.stat().st_gid == root.stat().st_gid)
            root.chmod(0o710 if handoff else 0o700)
        return {"runtime_dir": str(target), "state": "RELEASED"}

    def _remove_dynamic_state_directory(self, target: Path, relative: str) -> None:
        expected = Path("chuanxu-runtime") / target.relative_to(self.config.runtime_root)
        if Path(relative) != expected:
            raise HostManagerError("dynamic state directory does not match its managed identity")
        if target.is_symlink():
            resolved = target.resolve(strict=True)
            expected_private = Path("/var/lib/private") / expected
            if resolved != expected_private or not resolved.is_dir():
                raise HostManagerError("dynamic state symlink does not match its exact systemd private target")
            shutil.rmtree(resolved)
            target.unlink()
        elif target.exists():
            raise HostManagerError("state directory is not an expected systemd DynamicUser link")
