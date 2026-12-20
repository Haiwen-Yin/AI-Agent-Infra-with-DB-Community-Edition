"""Authenticated loopback TLS only. No inference service or real credentials."""
from contextlib import contextmanager
from datetime import datetime,timezone,timedelta
from http.server import HTTPServer,BaseHTTPRequestHandler
import ssl
import os
import sys
from pathlib import Path
import subprocess
from threading import Thread
import urllib.request
import urllib.error

import pytest
from lib import model_dispatch,transport_policy as transport


@contextmanager
def server(folder, *, classical=False, name="localhost",mutual=False):
    cert,key = folder/"cert.pem",folder/"private.pem"
    subprocess.run(["openssl","req","-x509","-newkey","ec","-pkeyopt","ec_paramgen_curve:P-256",
                    "-nodes","-days","1","-keyout",key,"-out",cert,"-subj","/CN="+name,
                    "-addext","subjectAltName=DNS:"+name],check=True,capture_output=True)
    received=[]
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args):
            pass
        def do_POST(self):
            received.append(self.rfile.read(int(self.headers["Content-Length"])))
            self.send_response(200)
            self.end_headers()
            if self.path == "/embeddings":
                self.wfile.write(b'{"data":[{"embedding":[0.25,0.75]}]}')
            elif self.path == "/api/gateway/token":
                self.wfile.write(b'{"agent_id":"agent","instance_id":"instance","access_token":"fixture",'
                                 b'"scopes":["tasks.read"],"expires_in":300,"lease_expires_in":600}')
            elif self.path == "/pool":
                self.wfile.write(b'{"accepted":true}')
            else:
                self.wfile.write(b"ok")
    context=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(cert,key)
    if mutual:
        context.load_verify_locations(cafile=cert)
        context.verify_mode=ssl.CERT_REQUIRED
    if classical:
        context.set_ecdh_curve("X25519")
    with HTTPServer(("127.0.0.1",0),Handler) as listener:
        listener.socket=context.wrap_socket(listener.socket,server_side=True)
        thread=Thread(target=listener.serve_forever,daemon=True)
        thread.start()
        try:
            yield urllib.request.Request(f"https://localhost:{listener.server_port}/test",data=b"synthetic"),received
        finally:
            listener.shutdown()
            thread.join(5)
            key.unlink()


def test_real_hybrid_and_route_freshness(tmp_path,monkeypatch):
    # TLS defaults are read once at process startup. Keep the additional
    # group local to this loopback test in a fresh interpreter.
    if os.environ.get("CX_LOOPBACK_TLS_FIXTURE")!="1":
        config=tmp_path/"tls.cnf"
        system=Path("/etc/pki/tls/openssl.cnf")
        if system.is_file() and "[ crypto_policy ]" in system.read_text():
            base=f".include {system}\n[crypto_policy]\n"
        else:
            base="openssl_conf=init\n[init]\nssl_conf=tls\n[tls]\nsystem_default=groups\n[groups]\n"
        config.write_text(base+"Groups = *X25519MLKEM768:*X25519:secp256r1\n")
        child=subprocess.run([sys.executable,"-m","pytest","-q","--tb=short","--basetemp",tmp_path/"child",
                              __file__+"::test_real_hybrid_and_route_freshness"],
                             env=dict(os.environ,CX_LOOPBACK_TLS_FIXTURE="1",OPENSSL_CONF=str(config)),
                             capture_output=True,text=True,timeout=30)
        assert child.returncode==0,child.stdout[-3000:]+child.stderr[-500:]
        return
    monkeypatch.setenv("CX_TLS_LLM","hybrid")
    monkeypatch.setenv("CX_TLS_LLM_CA",str(tmp_path/"cert.pem"))
    monkeypatch.setenv("CX_TLS_LLM_CERT",str(tmp_path/"cert.pem"))
    monkeypatch.setenv("CX_TLS_LLM_KEY",str(tmp_path/"private.pem"))
    fingerprints=[]
    for _ in range(2):
        with server(tmp_path,mutual=True) as (request,received):
            with model_dispatch.DispatchTicket().open(request,timeout=4) as result:
                assert result.read()==b"ok"
            assert received==[b"synthetic"]
            row=transport.observations()[-1]
            fingerprints.append(row["certificate_sha256"])
            route=[("llm",row["endpoint_digest"])]
            assert transport.route_status(route)["hybrid"]
            assert not transport.route_status(route+[("upstream","unseen")])["hybrid"]
            assert not transport.route_status(route,now=datetime.now(timezone.utc)+timedelta(minutes=6))["hybrid"]
    assert fingerprints[0]!=fingerprints[1]
    _check_managed_clients(tmp_path,monkeypatch)


def _check_managed_clients(tmp_path,monkeypatch):
    """Exercise actual client call sites inside the isolated OpenSSL process."""
    from lib import embedding_api
    from shared.lib import transport_policy as client_transport
    from shared.scripts import agent_gateway_session as gateway,agent_pool_node as pool
    monkeypatch.delenv("CX_AGENT_PROOF_DIRECTORY",raising=False)
    monkeypatch.setattr(embedding_api,"_get_api_config",lambda: {})
    for hop in ("POOL","GATEWAY","EMBEDDING"):
        prefix="CX_TLS_"+hop
        monkeypatch.setenv(prefix,"hybrid")
        for suffix,filename in (("_CA","cert.pem"),("_CERT","cert.pem"),("_KEY","private.pem")):
            monkeypatch.setenv(prefix+suffix,str(tmp_path/filename))
    with server(tmp_path,mutual=True) as (req,received):
        origin=req.full_url.removesuffix("/test")
        assert pool.post(origin+"/pool",{"token":"synthetic"})=={"accepted":True}
        agent=gateway.AgentSession(origin,"agent","synthetic",security_domain_id="test")
        agent.token(["tasks.read"])
        assert agent.instance_id=="instance"
        assert embedding_api.generate_embedding("fixture",api_url=origin,model="test")==[0.25,0.75]
        assert len(received)==3
        for hop,service in (("gateway",client_transport),("pool",client_transport),("embedding",transport)):
            row=[r for r in service.observations() if r["hop"]==hop][-1]
            assert service.route_status([(hop,row["endpoint_digest"])])["hybrid"]


def test_classical_fallback_blocked_before_http(tmp_path,monkeypatch):
    monkeypatch.setenv("CX_TLS_LLM","hybrid")
    monkeypatch.setenv("CX_TLS_LLM_CA",str(tmp_path/"cert.pem"))
    with server(tmp_path,classical=True) as (req,received):
        with pytest.raises(urllib.error.URLError):
            model_dispatch.open_controlled(req,timeout=4)
        assert not received
        record=transport.observations()[-1]
        assert record["decision"]=="BLOCKED" and record["group"]=="X25519"
        monkeypatch.setenv("CX_TLS_LLM","authenticated")
        with model_dispatch.open_controlled(req,timeout=4) as response:
            assert response.read()==b"ok"
        assert received==[b"synthetic"]
        assert not transport.route_status([("llm",record["endpoint_digest"])])["hybrid"]


def test_wrong_peer_and_plaintext(tmp_path,monkeypatch):
    monkeypatch.setenv("CX_TLS_EMBEDDING","hybrid")
    monkeypatch.setenv("CX_TLS_EMBEDDING_CA",str(tmp_path/"cert.pem"))
    with server(tmp_path,name="wrong.invalid") as (req,received):
        with pytest.raises(urllib.error.URLError):
            transport.open_request("embedding",req,timeout=4)
        assert not received
        assert not transport.observations()[-1]["authenticated"]
    with pytest.raises(ValueError):
        transport.open_request("embedding",urllib.request.Request("http://localhost"),timeout=4)


def test_preflight_stops_before_connect_and_redacts(monkeypatch,tmp_path):
    from lib import deployment_orchestrator as deploy
    monkeypatch.setattr(deploy,"_connect",lambda *_:pytest.fail("unexpected connection"))
    monkeypatch.setenv("CX_TLS_LLM","authenticated")
    monkeypatch.setenv("CX_TLS_LLM_CA",str(tmp_path/"missing-trust.pem"))
    monkeypatch.setenv("CX_TLS_POOL","compatibility")
    monkeypatch.setenv("CX_TLS_PG","hybrid")
    result=deploy.preflight("pg",{})
    assert not result["passed"] and "missing-trust" not in str(result)
    assert {item["code"] for item in result["blocked"]}=={"TLS_PG","TLS_LLM"}
    assert not any(r["group"]!="UNKNOWN" for r in transport.configuration_checks("pg"))


def test_trust_reload_invalidates_previous_success(tmp_path,monkeypatch):
    monkeypatch.setenv("CX_TLS_GATEWAY","authenticated")
    ca=tmp_path/"cert.pem"
    monkeypatch.setenv("CX_TLS_GATEWAY_CA",str(ca))
    with server(tmp_path,classical=True) as (request,received):
        def send():
            with transport.open_request("gateway",request,timeout=4) as response:
                assert response.read()==b"ok"
        send()
        first=transport.observations()[-1]
        route=[("gateway",first["endpoint_digest"])]
        assert transport.route_status(route)["hops"]==["CLASSICAL"]
        assert datetime.fromisoformat(first["certificate_expires_at"])>datetime.now(timezone.utc)
        monkeypatch.setenv("CX_TLS_GATEWAY_CA",str(tmp_path/"missing.pem"))
        with pytest.raises(OSError):
            send()
        assert transport.route_status(route)["hops"]==["BLOCKED"]
        assert transport.observations()[-1]["failure"]=="TLS_CONFIGURATION"
        assert received==[b"synthetic"]
        monkeypatch.setenv("CX_TLS_GATEWAY_CA",str(ca))
        send()
        assert transport.route_status(route)["hops"]==["CLASSICAL"]
        assert len(received)==2


def test_certificate_expiry_precedes_observation_timeout(monkeypatch):
    monkeypatch.setattr(transport,"_observed",{})
    expiry=datetime.now(timezone.utc)+timedelta(seconds=20)
    row=transport._record("gateway","localhost",443,"ALLOWED",version="TLSv1.3",
                          group=transport.TARGET,certificate=b"fixture",expires_at=expiry.isoformat())
    route=[("gateway",row["endpoint_digest"])]
    assert transport.route_status(route)["hybrid"]
    assert transport.route_status(route,now=expiry)==dict(hops=["EXPIRED"],hybrid=False)


def test_pool_token_channels(monkeypatch, capsys):
    import io
    import warnings
    from types import SimpleNamespace
    from shared.scripts import agent_pool_node as pool
    fixture = "synthetic-input-only"
    args = SimpleNamespace(token=fixture, token_stdin=False)
    assert pool._read_token(args) == fixture
    args.token = None
    monkeypatch.setattr(sys, "stdin", io.StringIO(fixture + "\r\n"))
    with pytest.raises(SystemExit, match="noninteractive"):
        pool._read_token(args)
    args.token_stdin = True
    assert pool._read_token(args) == fixture
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)
    with pytest.raises(SystemExit, match="pipe"):
        pool._read_token(args)
    args.token_stdin = False
    monkeypatch.setattr(pool.getpass, "getpass", lambda prompt: fixture)
    assert pool._read_token(args) == fixture
    monkeypatch.setattr(pool.getpass, "getpass", lambda prompt: warnings.warn("echo", pool.getpass.GetPassWarning))
    with pytest.raises(SystemExit, match="Hidden"):
        pool._read_token(args)
    assert fixture not in str(capsys.readouterr())


def test_gateway_and_pool_require_confirmed_transport(tmp_path,monkeypatch):
    from shared.scripts import agent_gateway_session as gateway,agent_pool_node as pool
    for name in ("POOL","GATEWAY"):
        monkeypatch.setenv("CX_TLS_"+name,"hybrid")
        monkeypatch.setenv("CX_TLS_"+name+"_CA",str(tmp_path/"cert.pem"))
    with server(tmp_path,classical=True) as (req,received):
        with pytest.raises(SystemExit):
            pool.post(req.full_url,dict(token="synthetic"))
        agent=gateway.AgentSession(req.full_url.removesuffix("/test"),"agent","synthetic",security_domain_id="test")
        with pytest.raises(gateway.SessionError):
            agent.token(["tasks.read"])
        assert not received
    with pytest.raises(ValueError):
        pool._check_origin("http://localhost.example.invalid")
    with pytest.raises(ValueError):
        pool._check_origin("https://user@localhost")
