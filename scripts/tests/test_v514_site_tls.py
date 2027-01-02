import json
import socket
import ssl
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from cryptography import x509

from lib import site_tls as tls


@pytest.fixture
def folder(tmp_path, monkeypatch):
    path = tmp_path/"private"
    monkeypatch.setenv("CX_SITE_TLS_DIR", str(path))
    return path


def test_ip_site_and_rotation(folder):
    assert tls.describe() == {"mode":"unconfigured"}
    first = tls.configure("auto", "<DB_HOST>", 8443, days=10)
    assert first["connection"] == "https://<DB_HOST>:8443#sha256=" + first["sha256"]
    assert first["renew_soon"] and first == tls.describe()
    cfg = tls.config()
    assert not Path(cfg["key"]).stat().st_mode & 0o077
    assert not folder.stat().st_mode & 0o077
    leaf = x509.load_pem_x509_certificate(Path(cfg["cert"]).read_bytes())
    assert not leaf.extensions.get_extension_for_class(x509.BasicConstraints).value.ca
    assert "private" not in json.dumps(first) and "key" not in first
    with pytest.raises(ValueError):
        tls.configure("auto", "<DB_HOST>", 8443)
    assert tls.describe()==first
    second = tls.configure("auto", "<DB_HOST>", 8443, replace=True)
    assert not second["renew_soon"] and first["sha256"] != second["sha256"]
    assert Path(cfg["key"]).is_file()
    with pytest.raises(ValueError):
        tls.describe(dict(tls.config(),cert=cfg["cert"]))
    with pytest.raises(ValueError):
        tls.configure("managed", "<DB_HOST>", 8443, cert=cfg["cert"], key=cfg["key"], replace=True)
    assert tls.describe()==second
    managed=tls.configure("managed", "<DB_HOST>", 443, cert=cfg["cert"], key=cfg["key"], replace=True)
    assert managed["connection"]=="https://<DB_HOST>"
    proxy=tls.configure("proxy","intranet.example",443,replace=True)
    assert proxy["connection"]=="https://intranet.example"
    assert "key" not in tls.config()


def test_expiry_and_incomplete_state_fail_closed(folder, monkeypatch):
    tls.configure("auto", "127.0.0.1", 8443, days=1)
    class Later(datetime):
        @classmethod
        def now(cls, tz=timezone.utc):
            return datetime.now(tz) + timedelta(days=2)
    monkeypatch.setattr(tls,"datetime",Later)
    with pytest.raises(ValueError,match="current time"):
        tls.check(tls.config())
    (folder/"active.json").unlink()
    with pytest.raises(ValueError,match="Incomplete"):
        tls.describe()


def test_admin_port_update_preserves_certificate_and_rejects_proxy(folder):
    initial = tls.configure("auto", "<DB_HOST>", 8443)
    cfg = tls.config()
    changed = tls.set_port(9443)
    assert changed["port"] == 9443
    assert changed["origin"] == "https://<DB_HOST>:9443"
    assert changed["sha256"] == initial["sha256"]
    assert tls.config()["cert"] == cfg["cert"]
    assert tls.config()["key"] == cfg["key"]
    with pytest.raises(ValueError):
        tls.set_port(0)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(cfg["cert"], cfg["key"])
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0)); listener.listen(1)
    def accept_tls():
        for _ in range(3):
            raw, _ = listener.accept()
            try:
                with context.wrap_socket(raw, server_side=True):
                    pass
            except (OSError, ssl.SSLError):
                raw.close()
    thread = threading.Thread(target=accept_tls, daemon=True)
    thread.start()
    port = listener.getsockname()[1]
    tls.configure("proxy", "127.0.0.1", port, replace=True)
    proxy = tls.set_port(port)
    assert proxy["origin"].startswith("https://127.0.0.1:")
    assert proxy["mode"] == "proxy"
    assert proxy["sha256"] == initial["sha256"]
    assert proxy["fingerprint_observation"] == "presented-certificate-unverified"
    assert proxy["connection"].endswith("#sha256=" + proxy["sha256"])
    listener.close(); thread.join(timeout=2)


def test_dashboard_port_api_returns_restart_state(folder, monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    import web_app

    monkeypatch.setenv("MEMORY_SERVER_PORT", "8443")
    tls.configure("auto", "127.0.0.1", 8443)
    route = next(r for r in web_app.app.routes
                 if getattr(r, "path", "") == "/api/security/crypto/desktop-site/port")
    dependency = route.dependant.dependencies[0].call
    test_app = FastAPI()
    test_app.add_api_route("/api/security/crypto/desktop-site/port",
                           web_app.update_desktop_site_port, methods=["PUT"])
    test_app.dependency_overrides[dependency] = lambda: {"principal_id": "test-admin"}
    response = TestClient(test_app).put("/api/security/crypto/desktop-site/port", json={"port": 9443})
    assert response.status_code == 200
    result = response.json()
    assert result["desktop_site"]["port"] == 9443
    assert result["desktop_site"]["sha256"]
    assert result["runtime_port"] == 8443 and result["restart_required"] is True
    assert TestClient(test_app).put("/api/security/crypto/desktop-site/port", json={"port": 0}).status_code == 422


@pytest.mark.parametrize("host",["0.0.0.0","224.1.2.3","host..local","127.1","127.0.0.1/path"])
def test_invalid_address(folder,host):
    with pytest.raises(ValueError):
        tls.configure("auto",host,8443)
    assert not (folder/"active.json").exists()
