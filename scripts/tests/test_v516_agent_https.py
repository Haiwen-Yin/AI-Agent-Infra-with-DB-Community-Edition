from http.server import BaseHTTPRequestHandler, HTTPServer
from types import SimpleNamespace
import ssl
import threading

import pytest

import agent_bootstrap as cli
from lib import site_tls


@pytest.mark.parametrize("url", ["http://localhost", "https://user@host", "https://host/?key=value",
                                 "https://host:0", "https://host:99999", "https://a b", "https://host/#fragment"])
def test_reject_invalid_endpoint(url):
    with pytest.raises((ValueError, cli.argparse.ArgumentTypeError)):
        cli._admin_url(url)


def test_admin_tokens_stay_out_of_urls(tmp_path, monkeypatch, capsys):
    requests = []
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            requests.append((self.path, self.headers.get("X-Admin-Token")))
            if "redirect" in self.path:
                self.send_response(302)
                self.send_header("Location", "/forbidden")
            else:
                self.send_response(200)
            self.end_headers()
            self.wfile.write(b"{}")

    monkeypatch.setenv("CX_SITE_TLS_DIR", str(tmp_path/"tls"))
    monkeypatch.setenv("no_proxy","127.0.0.1")
    with HTTPServer(("127.0.0.1",0),Handler) as server:
        host,port = server.server_address
        cfg = site_tls.launch_settings(host,port)
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(cfg["cert"],cfg["key"])
        server.socket = ctx.wrap_socket(server.socket,server_side=True)
        thread = threading.Thread(target=server.serve_forever,daemon=True)
        thread.start()
        try:
            args = SimpleNamespace(admin_url=cli._admin_url(f"https://{host}:{port}/"),admin_token="fixture-only",
                                   keyword="a&b",type=None,resource=False,skill_id="demo",output=None)
            assert cli.cmd_skill_list(args) == 1
            assert requests == []
            monkeypatch.setenv("SSL_CERT_FILE",cfg["cert"])
            assert cli.cmd_skill_list(args) == cli.cmd_skill_acquire(args) == 0
            args.keyword = "redirect"
            assert cli.cmd_skill_list(args) == 1
            assert [path for path,_ in requests] == [
                "/api/admin/skill/list?keyword=a%26b", "/api/admin/skill/demo/acquire?resource=0",
                "/api/admin/skill/list?keyword=redirect"]
            assert all(token == args.admin_token for _,token in requests)
            assert args.admin_token not in capsys.readouterr().out
        finally:
            server.shutdown()
            thread.join(2)
