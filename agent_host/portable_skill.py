"""Signed, data-only task lineage contract for an enrolled external Agent."""
import argparse
import base64
import hashlib
import json
import os
import platform
from pathlib import Path
import re
import sys
from urllib.parse import quote, urlsplit
from zipfile import ZipFile, BadZipFile

if __package__:
    from scripts.agent_gateway_session import AgentSession, SessionError
else:
    from agent_gateway_session import AgentSession, SessionError

DOMAIN = b"chuanxu-portable-skill/v1\n"
SCOPES = ("graphs.read", "tasks.read")
SUPPORTED_VERSIONS = ("5.1.1", "5.1.2", "5.1.3", "5.1.4", "5.1.5", "5.1.6")
CONTRACT = dict(schema="chuanxu-portable-skill/v1", api_level=1, family="skill",
                os="any", architecture="any", skill_id="task-lineage",
                capabilities=list(SCOPES), adapters=[], inputs=["task_id"],
                outputs=["root", "nodes", "edges", "limit_reached"])


class SkillError(ValueError):
    pass


_Q = 2**255 - 19
_L = 2**252 + 27742317777372353535851937790883648493
_D = (-121665 * pow(121666, _Q - 2, _Q)) % _Q
_I = pow(2, (_Q - 1) // 4, _Q)
_ID = (0, 1)
_BENC = (4 * pow(5, _Q - 2, _Q)) % _Q


def _decode_point(encoded):
    if len(encoded) != 32:
        raise ValueError("Invalid Ed25519 point length")
    value = int.from_bytes(encoded, "little")
    sign, y = value >> 255, value & ((1 << 255) - 1)
    if y >= _Q:
        raise ValueError("Noncanonical Ed25519 point")
    yy = y * y % _Q
    xx = (yy - 1) * pow((_D * yy + 1) % _Q, _Q - 2, _Q) % _Q
    x = pow(xx, (_Q + 3) // 8, _Q)
    if (x * x - xx) % _Q:
        x = x * _I % _Q
    if (x * x - xx) % _Q or (x == 0 and sign):
        raise ValueError("Invalid Ed25519 point")
    if x & 1 != sign:
        x = _Q - x
    return x, y


def _add(p, q):
    x1, y1 = p
    x2, y2 = q
    product = _D * x1 * x2 * y1 * y2 % _Q
    x = (x1 * y2 + y1 * x2) * pow((1 + product) % _Q, _Q - 2, _Q) % _Q
    y = (y1 * y2 + x1 * x2) * pow((1 - product) % _Q, _Q - 2, _Q) % _Q
    return x, y


def _multiply(point, scalar):
    result = _ID
    while scalar:
        if scalar & 1:
            result = _add(result, point)
        point = _add(point, point)
        scalar >>= 1
    return result


def verify_ed25519(public_key, signature, message):
    """Pure-Python verifier; it handles public data and carries no crypto wheel."""
    try:
        if len(public_key) != 32 or len(signature) != 64:
            return False
        r_bytes, s_bytes = signature[:32], signature[32:]
        scalar = int.from_bytes(s_bytes, "little")
        if scalar >= _L:
            return False
        a, r = _decode_point(public_key), _decode_point(r_bytes)
        base = _decode_point(_BENC.to_bytes(32, "little"))
        if _multiply(a, _L) != _ID or _multiply(r, _L) != _ID:
            return False
        challenge = int.from_bytes(hashlib.sha512(r_bytes + public_key + message).digest(), "little") % _L
        return _multiply(base, scalar) == _add(r, _multiply(a, challenge))
    except (ValueError, OverflowError):
        return False


def _managed(data, signature, directory, purpose):
    try:
        if __package__:
            from scripts.lib.release_trust import verify_agent
        else:
            from lib.release_trust import verify_agent
        verify_agent(data, signature, directory, purpose)
    except Exception:
        raise SkillError("MANAGED_SIGNATURE_REJECTED") from None


def verify_host(root, key, expected_target=None):
    """Check installed files against the separately pinned release key."""
    raw = (root / "host.json").read_bytes()
    signature = "host.ed25519"
    if isinstance(key, Path):
        signature = "host.signature.json"
        if key.resolve().is_relative_to(root.resolve()):
            raise SkillError("EXTERNAL_TRUST_REQUIRED")
        _managed(raw, (root/signature).read_bytes(), key, "agent-host")
    elif not verify_ed25519(key, (root / "host.ed25519").read_bytes(),
                          b"chuanxu-agent-host/v1\n" + raw):
        raise SkillError("INVALID_HOST_SIGNATURE")
    host = json.loads(raw)
    machine = {"aarch64": "arm64", "amd64": "x86_64"}.get(platform.machine().lower(), platform.machine().lower())
    system = {"linux": "linux", "darwin": "macos", "win32": "windows"}.get(sys.platform, sys.platform)
    expected_target = expected_target or dict(os=system, architecture=machine, python=platform.python_version())
    required = dict(schema="chuanxu-agent-host/v1", family="agent-host", api_level=1,
                    os=expected_target["os"],
                    architecture=expected_target["architecture"], python=expected_target["python"])
    if host.get("version") not in SUPPORTED_VERSIONS or any(host.get(k) != v for k, v in required.items()):
        raise SkillError("INCOMPATIBLE_HOST")
    expected = host["files"]
    found = set()
    for path in root.rglob("*"):
        name = path.relative_to(root).as_posix()
        if path.is_symlink():
            raise SkillError("UNEXPECTED_LINK")
        if path.is_dir() or name in {"host.json", signature}:
            continue
        if not path.is_file() or name not in expected:
            raise SkillError("UNEXPECTED_HOST_FILE")
        with path.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != expected[name]:
                raise SkillError("CHANGED_HOST_FILE")
        found.add(name)
    if found != set(expected):
        raise SkillError("MISSING_HOST_FILE")
    return host


def verify(archive, trusted_key):
    sig_name = "signature.json" if isinstance(trusted_key,Path) else "signature.ed25519"
    try:
        with ZipFile(archive) as z:
            if (sorted(z.namelist()) != ["SKILL.md", "manifest.json", sig_name]
                    or any(i.file_size > 65536 for i in z.infolist())):
                raise SkillError("INVALID_CONTENT")
            raw = z.read("manifest.json")
            signature = z.read(sig_name)
            manifest = json.loads(raw)
            content = z.read("SKILL.md")
    except (BadZipFile, json.JSONDecodeError, UnicodeError, RuntimeError) as exc:
        raise SkillError("INVALID_SIGNATURE_OR_ARCHIVE") from exc
    if isinstance(trusted_key,Path):
        _managed(raw, signature, trusted_key, "skill")
    elif not verify_ed25519(trusted_key, signature, DOMAIN + raw):
        raise SkillError("INVALID_SIGNATURE_OR_ARCHIVE")
    if not isinstance(manifest, dict) or manifest.get("sha256") != hashlib.sha256(content).hexdigest():
        raise SkillError("CONTENT_MISMATCH")
    if manifest.get("adapters"):
        raise SkillError("UNSUPPORTED_ADAPTER")
    if manifest.get("capabilities") != list(SCOPES):
        raise SkillError("CAPABILITY_DENIED")
    if (set(manifest) != set(CONTRACT) | {"sha256", "version", "source_revision"}
            or any(type(manifest[k]) is not type(v) or manifest[k] != v for k, v in CONTRACT.items())
            or manifest["version"] not in SUPPORTED_VERSIONS
            or not isinstance(manifest["source_revision"], str)
            or not re.fullmatch("[0-9a-f]{40}", manifest["source_revision"])):
        raise SkillError("INCOMPATIBLE_SKILL")
    return manifest


def invoke(archive, trusted_key, session, task_id, audit, cancelled=lambda: False):
    event = dict(skill="task-lineage", agent_id=session.agent_id, outcome="REJECTED")
    try:
        if not re.fullmatch(r"[A-Za-z0-9_:-][A-Za-z0-9_.:-]{0,127}", task_id):
            raise SkillError("INVALID_TASK_ID")
        event["task_id"] = task_id
        manifest = verify(archive, trusted_key)
        event["skill_digest"] = manifest["sha256"]
        if cancelled():
            raise SkillError("CANCELLED")
        session.token(SCOPES)
        event["instance_id"] = session.instance_id
        if cancelled():
            raise SkillError("CANCELLED")
        data = session.read("/api/gateway/lineage/TASK/" + quote(task_id, safe="") + "?depth=2&limit=40")
        if cancelled():
            raise SkillError("CANCELLED")
        if (not isinstance(data, dict) or data.get("root") != "TASK:" + task_id
                or not isinstance(data.get("nodes"), list) or not 1 <= len(data["nodes"]) <= 40
                or not isinstance(data.get("edges"), list) or type(data.get("limit_reached")) is not bool):
            raise SkillError("INVALID_TASK_RESULT")
        event.update(outcome="COMPLETED", instance_id=session.instance_id)
        return {key: data[key] for key in CONTRACT["outputs"]}
    except SkillError as exc:
        event["outcome"] = str(exc)
        raise
    except SessionError as exc:
        event["outcome"] = "ACCESS_DENIED" if exc.status in (401, 403) else "GATEWAY_FAILED"
        raise SkillError(event["outcome"]) from exc
    finally:
        audit(event)


def main():
    parser = argparse.ArgumentParser(description="Read one authorized task graph")
    parser.add_argument("archive", type=Path)
    pins = parser.add_mutually_exclusive_group(required=True)
    pins.add_argument("--public-key-file", type=Path)
    pins.add_argument("--trust-directory", type=Path)
    parser.add_argument("--task-id")
    args = parser.parse_args()
    try:
        key = (args.trust_directory.absolute() if args.trust_directory else
               base64.urlsafe_b64decode(args.public_key_file.read_bytes().strip()))
        verify_host(Path(__file__).resolve().parent, key)
        if args.task_id is None:
            print(json.dumps(verify(args.archive, key)))
            return 0
        origin = os.environ["CX_PLATFORM_ORIGIN"]
        url = urlsplit(origin)
        if url.scheme != "https" and url.hostname not in {"127.0.0.1", "::1", "localhost"}:
            raise SkillError("HTTPS_REQUIRED")
        session = AgentSession(origin, os.environ["AI_AGENT_ID"], os.environ["CX_AGENT_CLIENT_SECRET"],
                               security_domain_id=os.environ["CX_SECURITY_DOMAIN_ID"])
        result = invoke(args.archive, key, session, args.task_id,
                        lambda event: print(json.dumps(event), file=sys.stderr))
        print(json.dumps(result))
        return 0
    except SkillError as exc:
        print(json.dumps({"error": str(exc)}), file=sys.stderr)
    except (OSError, ValueError, KeyError, TypeError):
        print('{"error":"INVALID_HOST_CONFIGURATION_OR_INPUT"}', file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
