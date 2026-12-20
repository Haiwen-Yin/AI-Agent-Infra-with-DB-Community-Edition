"""Observe the authenticated connection used by a request before sending HTTP."""
from datetime import datetime, timezone
import hashlib
import http.client
import logging
import os
import ssl
from threading import Lock
import urllib.request
from urllib.parse import urlsplit

LOGGER = logging.getLogger(__name__)
HOPS = ("ingress","upstream","gateway","pool","node","llm","embedding","oracle","pg","yashandb")
TARGET = "X25519MLKEM768"
_lock = Lock()
_observed = {}


def _server_group(message):
    """Read only the public NamedGroup in a TLS 1.3 ServerHello key_share.

    OpenSSL performs all negotiation and authentication. Never use this
    observation until its handshake and certificate checks have succeeded.
    """
    if (len(message)<44 or message[0]!=2 or int.from_bytes(message[1:4],"big")!=len(message)-4
            or message[38]>32):
        return "UNKNOWN"
    offset = 42+message[38]
    if offset+2>len(message) or int.from_bytes(message[offset:offset+2],"big")!=len(message)-offset-2:
        return "UNKNOWN"
    offset += 2
    found = None
    while offset < len(message):
        if offset+4>len(message):
            return "UNKNOWN"
        kind = int.from_bytes(message[offset:offset+2],"big")
        size = int.from_bytes(message[offset+2:offset+4],"big")
        offset += 4
        if offset+size>len(message):
            return "UNKNOWN"
        if kind == 51:
            if found is not None or size<5 or int.from_bytes(message[offset+2:offset+4],"big")!=size-4:
                return "UNKNOWN"
            found = int.from_bytes(message[offset:offset+2],"big")
        offset += size
    return {0x11ec:TARGET,29:"X25519",23:"secp256r1",24:"secp384r1"}.get(found,"UNKNOWN")


def _record(hop,host,port,decision,*,version="UNKNOWN",group="UNKNOWN",certificate=None,
            expires_at=None, failure=None):
    ref=hashlib.sha256(f"{host}:{port}".encode()).hexdigest()
    row=dict(hop=hop,endpoint_digest=ref,decision=decision,version=version,group=group,
             source="local-client",observed_at=datetime.now(timezone.utc).isoformat(),
             authenticated=bool(certificate), certificate_expires_at=expires_at, failure=failure,
             certificate_sha256=hashlib.sha256(certificate).hexdigest() if certificate else None)
    with _lock:
        _observed[(hop,ref)]=row
        if len(_observed)>256:
            del _observed[next(iter(_observed))]
    LOGGER.info("Transport hop=%s endpoint=%s decision=%s tls=%s group=%s",hop,ref,decision,version,group)
    return row


def observations():
    with _lock:
        return [dict(row) for row in _observed.values()]


def route_status(hops, *, now=None):
    """An absent or stale observation never establishes full-route coverage."""
    observed={(r["hop"],r["endpoint_digest"]):r for r in observations()}
    now=now or datetime.now(timezone.utc)
    result=[]
    for hop,ref in hops:
        row=observed.get((hop,ref))
        if not row or not 0<=(now-datetime.fromisoformat(row["observed_at"])).total_seconds()<300:
            result.append("UNKNOWN")
        elif row.get("certificate_expires_at") and now>=datetime.fromisoformat(row["certificate_expires_at"]):
            result.append("EXPIRED")
        elif row["decision"]=="BLOCKED":
            result.append("BLOCKED")
        elif not row["authenticated"] or row["group"]=="UNKNOWN":
            result.append("UNKNOWN")
        else:
            result.append("HYBRID" if row["version"]=="TLSv1.3" and row["group"]==TARGET else "CLASSICAL")
    return dict(hops=result,hybrid=bool(result) and all(r=="HYBRID" for r in result))


def _context(prefix,strict,observed):
    ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ca=os.environ.get(prefix+"_CA")
    if ca:
        ctx.load_verify_locations(cafile=ca)
    else:
        ctx.load_default_certs()
    cert,key=os.environ.get(prefix+"_CERT"),os.environ.get(prefix+"_KEY")
    if cert or key:
        if not cert or not key:
            raise ValueError("A client certificate and key must be configured together")
        ctx.load_cert_chain(cert,key,password=lambda:b"")
    if strict:
        ctx.minimum_version=ssl.TLSVersion.TLSv1_3
    if hasattr(ctx,"_msg_callback"):
        def observe(conn,direction,version,kind,msg_type,data):
            if direction=="read" and int(kind)==22 and int(msg_type)==2:
                observed["group"]=_server_group(data)
        ctx._msg_callback=observe
    return ctx


def configuration_checks(database):
    """Check local policy inputs without opening sockets or asserting peer support."""
    for hop in ("ingress","upstream","gateway","pool","node","llm","embedding",database):
        prefix="CX_TLS_"+hop.upper()
        if prefix not in os.environ:
            continue
        mode=os.environ[prefix]
        reason=None
        if mode not in ("authenticated","hybrid","compatibility"):
            reason="INVALID_MODE"
            mode="INVALID"
        elif mode!="compatibility":
            if hop not in ("gateway","pool","llm","embedding"):
                reason="UNVERIFIED_ENFORCEMENT"
            else:
                try:
                    ctx=_context(prefix,mode=="hybrid",{})
                    if mode=="hybrid" and not hasattr(ctx,"_msg_callback"):
                        reason="GROUP_OBSERVATION_UNAVAILABLE"
                except (ValueError,OSError):
                    reason="TLS_CONFIGURATION"
        yield dict(hop=hop,mode=mode,failure=reason,source="local-configuration",
                   group="UNKNOWN",peer_authentication="UNKNOWN",certificate_validity="UNKNOWN")


class _Connection(http.client.HTTPSConnection):
    def __init__(self,host,*,hop,strict,**options):
        self._hop=hop
        self._strict=strict
        self._observation={}
        try:
            options["context"]=_context("CX_TLS_"+hop.upper(),strict,self._observation)
        except (OSError,ValueError):
            endpoint=urlsplit("//"+host)
            _record(hop,endpoint.hostname,endpoint.port or 443,"BLOCKED",failure="TLS_CONFIGURATION")
            raise
        super().__init__(host,**options)

    def connect(self):
        self._observation.clear()
        try:
            super().connect()
            version=self.sock.version()
            certificate=self.sock.getpeercert(binary_form=True)
            expiry=ssl.cert_time_to_seconds(self.sock.getpeercert()["notAfter"])
            expires_at=datetime.fromtimestamp(expiry,timezone.utc).isoformat()
        except Exception as exc:
            self.close()
            reason="PEER_VERIFICATION" if isinstance(exc,ssl.SSLCertVerificationError) else "CONNECTION"
            _record(self._hop,self.host,self.port,"BLOCKED",failure=reason)
            raise
        group=self._observation.get("group","UNKNOWN") if version=="TLSv1.3" else "UNKNOWN"
        ok=bool(certificate) and (not self._strict or (version=="TLSv1.3" and group==TARGET))
        _record(self._hop,self.host,self.port,"ALLOWED" if ok else "BLOCKED",
                version=version,group=group,certificate=certificate,expires_at=expires_at,
                failure=None if ok else "HYBRID_REQUIRED")
        if not ok:
            self.close()
            raise ssl.SSLError("Required hybrid TLS was not confirmed")


def open_request(hop,request,*,timeout,default_open=None):
    if hop not in HOPS:
        raise ValueError("Unknown transport hop")
    mode=os.environ.get("CX_TLS_"+hop.upper(),"compatibility")
    if mode=="compatibility":
        return (default_open or urllib.request.urlopen)(request,timeout=timeout)
    if mode not in ("authenticated","hybrid"):
        raise ValueError("Invalid transport policy")
    parsed=urlsplit(request.full_url)
    if parsed.scheme!="https" or not parsed.hostname or parsed.username is not None or parsed.password is not None:
        _record(hop,parsed.hostname,parsed.port,"BLOCKED")
        raise ValueError("Managed transport requires a direct HTTPS endpoint")
    class Handler(urllib.request.HTTPSHandler):
        def https_open(self,req):
            return self.do_open(_Connection,req,hop=hop,strict=mode=="hybrid")
    class RejectRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self,*args):
            raise ValueError("Managed endpoints must not redirect")
    return urllib.request.build_opener(urllib.request.ProxyHandler({}),Handler(),RejectRedirect()).open(
        request,timeout=timeout)
