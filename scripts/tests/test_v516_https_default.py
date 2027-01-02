"""Default HTTPS must not turn an invalid configuration into a new identity."""
import importlib.util
import os
from pathlib import Path
import ssl
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from lib import site_tls as tls


@pytest.fixture
def site(tmp_path, monkeypatch):
    monkeypatch.setenv("CX_SITE_TLS_DIR", str(tmp_path / "tls"))
    monkeypatch.delenv("CX_SITE_HOST", raising=False)
    return tls.directory()


@pytest.mark.parametrize("address", ["", "0.0.0.0", "::", "*"])
def test_ambiguous_binding_requires_address(site, address):
    with pytest.raises(ValueError, match="CX_SITE_HOST"):
        tls.launch_settings(address, 8000)
    assert not site.exists()


def test_dns_and_upgrade_keep_identity(site, monkeypatch):
    monkeypatch.setenv("CX_SITE_HOST", "Agent.Example")
    cfg = tls.launch_settings("0.0.0.0", 8000)
    assert tls.check(cfg)["origin"] == "https://agent.example:8000"
    monkeypatch.setenv("CX_SITE_HOST", "other.example")
    assert tls.launch_settings("0.0.0.0", 9999) == cfg
    managed = tls.configure("managed", "agent.example", 8443, cert=cfg["cert"],
                            key=cfg["key"], replace=True)
    assert tls.check(tls.launch_settings("0.0.0.0", 8000)) == managed


def test_partial_or_http_settings_never_fall_back(site):
    site.mkdir(mode=0o700)
    with pytest.raises(ValueError, match="Incomplete"):
        tls.launch_settings("127.0.0.1", 8000)
    (site / "active.json").write_text('{"mode":"http"}')
    with pytest.raises(ValueError, match="HTTPS configuration required"):
        tls.launch_settings("127.0.0.1", 8000)


def test_missing_key_does_not_reissue(site):
    cfg = tls.launch_settings("127.0.0.1", 8000)
    Path(cfg["key"]).unlink()
    with pytest.raises(FileNotFoundError):
        tls.launch_settings("127.0.0.1", 8000)
    assert tls.config() == cfg


def test_container_listener_args_and_authenticated_probe(site, monkeypatch):
    path = Path(__file__).resolve().parents[2] / "deploy/containers/pg-community/entrypoint.py"
    spec = importlib.util.spec_from_file_location("container_entry", path)
    entry = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(entry)
    monkeypatch.setenv("CX_SITE_HOST", "site.example")
    for name in ("CX_WEB_SECURE_COOKIE", "MEMORY_SERVER_HOST", "MEMORY_SERVER_PORT"):
        monkeypatch.delenv(name, raising=False)
    args = []
    monkeypatch.setattr(os, "execv", lambda exe, cmd: args.extend(cmd))
    entry.web_process()
    cfg = tls.config()
    assert args[args.index("--ssl-certfile")+1] == cfg["cert"]
    assert args[args.index("--ssl-keyfile")+1] == cfg["key"]
    assert cfg["port"] == 18080 and os.environ["CX_WEB_SECURE_COOKIE"] == "1"

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200 if self.path == "/api/ready" else 404)
            self.end_headers()

    with HTTPServer(("127.0.0.1", 0), Handler) as server:
        tls.set_port(server.server_port)
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(cfg["cert"], cfg["key"])
        server.socket = ctx.wrap_socket(server.socket, server_side=True)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            entry.web_process(health=True)
            tls.configure("auto", "site.example", server.server_port, replace=True)
            with pytest.raises(ssl.SSLCertVerificationError):
                entry.web_process(health=True)
        finally:
            server.shutdown()
            thread.join(timeout=2)
