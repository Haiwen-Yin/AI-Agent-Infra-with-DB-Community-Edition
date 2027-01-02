"""Launch the shipped shell controller with a local ASGI health fixture."""
from contextlib import closing
import http.client
import json
import os
from pathlib import Path
import shutil
import socket
import ssl
import subprocess
import site
import sys
import time

import pytest
from product_delivery import PRODUCTS
from product_documentation import render_product_guide


@pytest.mark.parametrize("product", PRODUCTS, ids=lambda product: product.key)
@pytest.mark.parametrize("name", ["deployment.md", "deployment_zh.md"])
def test_service_example_uses_site_database(product, name):
    root = Path(__file__).resolve().parents[2]
    source = (root / "shared/docs" / name).read_text()
    guide = render_product_guide(name, source, product, "5.1.6", root)
    unit = guide.split("[Service]", 1)[1].split("```", 1)[0]
    assert "Environment=CX_CONFIG_PATH=" in unit
    assert "CX_DATABASE_DIALECT" not in unit
    assert "ExecStart=/opt/chuanxu/start_web_server.sh serve" in unit


def test_controller_uses_tls_and_retains_identity(tmp_path):
    source = Path(__file__).resolve().parents[1]
    (tmp_path/"scripts/lib").mkdir(parents=True)
    for name in ("start_web_server.sh", "scripts/python_runtime.sh"):
        shutil.copy(source/name, tmp_path/name)
    for name in ("site_tls", "database_selection", "product_identity"):
        shutil.copy(source/"lib"/(name+".py"), tmp_path/"scripts/lib")
    (tmp_path/"scripts/lib/__init__.py").touch()
    (tmp_path/"build-manifest.json").write_text(json.dumps(dict(
        edition="Community", version="5.1.6", database={"key":"pg"})))
    (tmp_path/"requirements.txt").write_text("psycopg2-binary\n")
    (tmp_path/"scripts/web_app.py").write_text("""
from fastapi import FastAPI
import os
app = FastAPI()
@app.get("/api/health")
def health():
    return {"secure":os.environ.get("CX_WEB_SECURE_COOKIE")}
""")
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
    env = dict(PATH=os.environ["PATH"], HOME=str(tmp_path), PYTHONUSERBASE=site.getuserbase(), TMPDIR=str(tmp_path),
               PYTHON_BIN=sys.executable, MEMORY_SERVER_HOST="127.0.0.1",
               MEMORY_SERVER_PORT=str(port), PYTHONDONTWRITEBYTECODE="1")
    def control(*args, check=True):
        return subprocess.run(["bash","start_web_server.sh",*args],env=env,cwd=tmp_path,
                              timeout=55,check=check,text=True,capture_output=True)
    try:
        missing = control("serve", check=False)
        assert missing.returncode == 1 and "existing site configuration" in missing.stderr
        assert not (tmp_path/".runtime/site-tls").exists()
        (tmp_path/"config.json").write_text("{}")
        control("start")
        active = tmp_path/".runtime/site-tls/active.json"
        original = active.read_bytes()
        settings = json.loads(original)
        assert settings["mode"] == "auto" and settings["port"] == port
        for operation in ("status","restart"):
            control(operation)
            assert active.read_bytes() == original
            ctx = ssl.create_default_context(cafile=settings["cert"])
            with closing(http.client.HTTPSConnection("127.0.0.1",port,context=ctx,timeout=3)) as conn:
                conn.request("GET","/api/health")
                assert json.loads(conn.getresponse().read()) == {"secure":"1"}
            with socket.create_connection(("127.0.0.1",port),timeout=3) as plain:
                plain.sendall(b"GET /api/health HTTP/1.0\r\n\r\n")
                try:
                    assert b"200 OK" not in plain.recv(1024)
                except ConnectionResetError:
                    pass
        control("stop")
        foreground = subprocess.Popen(["bash","start_web_server.sh","serve"],env=env,cwd=tmp_path)
        try:
            for _ in range(100):
                assert foreground.poll() is None
                try:
                    with closing(http.client.HTTPSConnection("127.0.0.1",port,context=ctx,timeout=3)) as conn:
                        conn.request("GET","/api/health")
                        assert json.loads(conn.getresponse().read()) == {"secure":"1"}
                    break
                except ConnectionRefusedError:
                    time.sleep(.1)
            else:
                pytest.fail("Foreground service did not start")
            assert not (tmp_path/".runtime/web.pid").exists()
            assert active.read_bytes() == original
        finally:
            foreground.terminate()
            foreground.wait(timeout=10)
        Path(settings["key"]).chmod(0o644)
        assert control("start",check=False).returncode != 0
        assert control("serve",check=False).returncode != 0
        assert active.read_bytes() == original
        with pytest.raises(ConnectionRefusedError):
            socket.create_connection(("127.0.0.1",port),timeout=2)
    finally:
        control("stop")
