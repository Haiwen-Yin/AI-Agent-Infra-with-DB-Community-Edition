#!/usr/bin/env python3.14
"""Complete a one-time Agent Pool host bootstrap and optional heartbeats.

This tool is executed on the target host after an administrator has created a
one-time bootstrap token in the Dashboard.  It never receives database
credentials and does not persist the token.  The platform activates the node
only after this receipt and an audited Agent Pool shared-storage binding.
"""

from __future__ import annotations

import argparse
import getpass
import json
import os
import socket
import sys
import time
import warnings
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, HTTPRedirectHandler, build_opener


class _RejectRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args):
        raise ValueError("Pool registration must not redirect")


def _check_origin(url):
    parts=urlsplit(url)
    local=parts.scheme=="http" and parts.hostname in {"localhost","127.0.0.1","::1"}
    if (not parts.hostname or not (parts.scheme=="https" or local) or parts.username is not None
            or parts.password is not None or parts.fragment or parts.query):
        raise ValueError("Pool registration requires a trusted HTTPS endpoint")


def post(url: str, payload: dict[str, object]) -> dict[str, object]:
    _check_origin(url)
    request = Request(
        url,
        data=json.dumps(payload, ensure_ascii=True).encode("utf-8"),
        headers={"Content-Type": "application/json", "Accept": "application/json"},
        method="POST",
    )
    try:
        if os.environ.get("CX_TLS_POOL","compatibility") == "compatibility":
            opened=build_opener(_RejectRedirect).open(request, timeout=15)
        else:
            if __package__ == "shared.scripts":
                from shared.lib.transport_policy import open_request
            else:
                from lib.transport_policy import open_request
            opened=open_request("pool",request,timeout=15)
        with opened as response:
            return json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        raise SystemExit(f"platform rejected node bootstrap: HTTP {exc.code}") from exc
    except URLError as exc:
        raise SystemExit(f"could not reach platform: {exc.reason}") from exc


def _read_token(args):
    if args.token_stdin:
        if sys.stdin.isatty():
            raise SystemExit("Use a pipe or omit --token-stdin for hidden input")
        token = sys.stdin.readline(514).rstrip("\r\n")
    elif args.token is None:
        if not sys.stdin.isatty():
            raise SystemExit("Use --token-stdin for noninteractive onboarding")
        with warnings.catch_warnings():
            warnings.simplefilter("error", getpass.GetPassWarning)
            try:
                token = getpass.getpass("Agent Pool bootstrap token: ")
            except (getpass.GetPassWarning, EOFError) as exc:
                raise SystemExit("Hidden token input unavailable") from exc
    else:
        token = args.token
    if not 16 <= len(token) <= 512:
        raise SystemExit("Invalid bootstrap token length")
    return token


def main() -> int:
    parser = argparse.ArgumentParser(description="Chuanxu Agent Pool node bootstrap")
    parser.add_argument("--platform-url", required=True, help="HTTPS URL of the Chuanxu platform")
    parser.add_argument("--onboarding-id", required=True)
    credentials = parser.add_mutually_exclusive_group()
    credentials.add_argument("--token", help="legacy bootstrap argument; prefer the hidden prompt")
    credentials.add_argument("--token-stdin", action="store_true", help="read a bootstrap token from a pipe")
    parser.add_argument("--shared-path", default="", help="local path of the already-mounted Pool shared directory")
    parser.add_argument("--agent-info-path", default="", help="local root for Agent metadata and per-Agent runtime subdirectories")
    parser.add_argument("--runtime-version", default="v5.1.3")
    parser.add_argument("--host-manager-socket", default="/run/chuanxu/host-manager.sock")
    parser.add_argument("--host-evidence-dir", default="/var/lib/chuanxu-runtime/evidence")
    parser.add_argument("--heartbeat-seconds", type=int, default=0, help="send periodic heartbeats after activation")
    args = parser.parse_args()
    base = args.platform_url.rstrip("/")
    try:
        _check_origin(base)
    except ValueError as exc:
        raise SystemExit("platform URL must use HTTPS outside local development") from exc
    if not args.shared_path or not args.agent_info_path:
        raise SystemExit("Both the shared path and registered Agent information root are required")
    shared = str(Path(args.shared_path).resolve())
    if shared and not Path(shared).is_dir():
        raise SystemExit("shared path does not exist on this host")
    agent_info = str(Path(args.agent_info_path).resolve()) if args.agent_info_path else ""
    if agent_info and not Path(agent_info).is_dir():
        raise SystemExit("Agent information path does not exist on this host")
    request = {"protocol": "chuanxu-host-manager/v1", "action": "preflight",
               "request_id": "pool-checkin-preflight", "idempotency_key": f"pool-checkin-{args.onboarding_id}"}
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
            client.connect(args.host_manager_socket)
            client.sendall((json.dumps(request, separators=(",", ":")) + "\n").encode("utf-8"))
            response = b""
            while not response.endswith(b"\n"):
                chunk = client.recv(65536)
                if not chunk:
                    break
                response += chunk
        preflight = json.loads(response.decode("utf-8")).get("result") or {}
    except (OSError, ValueError) as exc:
        raise SystemExit("Host Manager preflight is unavailable") from exc
    evidence_dir = Path(args.host_evidence_dir)
    try:
        lifecycle = json.loads((evidence_dir / "host-verification.json").read_text(encoding="ascii"))
        root_state = json.loads((evidence_dir / "root-ssh-state.json").read_text(encoding="ascii"))
        recovery_channel = (evidence_dir / "recovery-channel").read_text(encoding="utf-8").strip()
    except (OSError, ValueError) as exc:
        raise SystemExit("complete lifecycle verification and root SSH handoff before node check-in") from exc
    if (not isinstance(preflight,dict) or preflight.get("root_login_policy")!="DISABLED"
            or root_state.get("root_remote_login")!="DISABLED"):
        raise SystemExit("Host Manager must confirm disabled remote root login before node check-in")
    args.token = _read_token(args)
    payload: dict[str, object] = {
        "token": args.token,
        "runtime_version": args.runtime_version,
        "hostname": socket.gethostname(),
        "shared_path": shared,
        "agent_info_path": agent_info,
        "runtime_preflight": preflight,
        "lifecycle_passed": lifecycle.get("passed") is True and lifecycle.get("lifecycle_passed") is True,
        "root_remote_login": root_state.get("root_remote_login"),
        "recovery_channel": recovery_channel,
    }
    result = post(f"{base}/api/agent-pool/node-onboardings/{args.onboarding_id}/check-in", payload)
    print(json.dumps(result, ensure_ascii=True), flush=True)
    if args.heartbeat_seconds <= 0:
        return 0
    interval = max(15, min(args.heartbeat_seconds, 3600))
    while True:
        time.sleep(interval)
        result = post(
            f"{base}/api/agent-pool/node-onboardings/{args.onboarding_id}/heartbeat",
            {"token": args.token, "runtime_version": args.runtime_version},
        )
        print(json.dumps(result, ensure_ascii=True), flush=True)


if __name__ == "__main__":
    sys.exit(main())
