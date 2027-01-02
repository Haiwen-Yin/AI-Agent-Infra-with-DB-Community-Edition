"""Provision HTTPS on first launch. Only the operator may rotate a key."""
from datetime import datetime, timedelta, timezone
import argparse
import ipaddress
import json
import os
from pathlib import Path
import re
import socket
import ssl
import tempfile

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID


def directory():
    return Path(os.environ.get("CX_SITE_TLS_DIR", ".runtime/site-tls")).absolute()


def _save(path, data):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(stream.name, path)


def _ipv4(host):
    ip = ipaddress.IPv4Address(host)
    if ip.is_unspecified or ip.is_multicast or ip.is_reserved:
        raise ValueError("Expected a unicast server IPv4 address")
    return ip


def _validate_address(host, port):
    if not isinstance(port, int) or isinstance(port, bool) or not 1 <= port <= 65535:
        raise ValueError("Expected a TCP port from 1 to 65535")
    if not isinstance(host, str) or not re.fullmatch(r"[a-z0-9][a-z0-9.-]{0,252}", host) or any(
            not s or len(s)>63 or s.startswith("-") or s.endswith("-") for s in host.split(".")):
        raise ValueError("Expected a DNS name or unicast IPv4 address")
    if re.fullmatch(r"[0-9.]+", host):
        _ipv4(host)


def _issue(host, days):
    if re.fullmatch(r"[0-9.]+", host):
        san = x509.IPAddress(_ipv4(host))
    else:
        san = x509.DNSName(host)
    if not 1 <= days <= 365:
        raise ValueError("Certificate lifetime must be 1–365 days")
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, host)])
    now = datetime.now(timezone.utc)
    leaf = (x509.CertificateBuilder().subject_name(name).issuer_name(name)
            .serial_number(x509.random_serial_number()).public_key(key.public_key())
            .not_valid_before(now - timedelta(minutes=5)).not_valid_after(now + timedelta(days=days))
            .add_extension(x509.SubjectAlternativeName([san]), critical=False)
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
            .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
            .sign(key, hashes.SHA256()))
    bundle = Path(tempfile.mkdtemp(prefix="site-", dir=directory()))
    cert, private = bundle/"site.pem", bundle/"private.pem"
    _save(private, key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                     serialization.NoEncryption()))
    _save(cert, leaf.public_bytes(serialization.Encoding.PEM))
    return cert, private


def config():
    path = directory()/"active.json"
    if path.is_symlink():
        raise ValueError("Refusing a linked configuration")
    if path.exists():
        return json.loads(path.read_text())
    if directory().exists():
        raise ValueError("Incomplete TLS configuration")
    return {"mode": "unconfigured"}


def describe(settings=None):
    cfg = config() if settings is None else settings
    mode = cfg["mode"]
    if mode == "unconfigured":
        return {"mode": mode}
    host, port = cfg["host"], cfg["port"]
    _validate_address(host, port)
    origin = "https://" + host + ("" if port == 443 else f":{port}")
    info = {"mode":mode, "host":host, "port":port, "origin":origin, "connection":origin}
    if mode == "proxy":
        # This is an observation for administrator display and Desktop pin
        # export. It does not establish trust in the proxy certificate.
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        context.check_hostname = False
        context.verify_mode = ssl.CERT_NONE
        try:
            with socket.create_connection((host, port), timeout=3) as raw:
                with context.wrap_socket(raw, server_hostname=host) as peer:
                    der = peer.getpeercert(binary_form=True)
        except (OSError, ssl.SSLError) as exc:
            info["fingerprint_unavailable"] = type(exc).__name__
            return info
        if not der:
            raise ValueError("HTTPS endpoint did not present a certificate")
        pin = x509.load_der_x509_certificate(der).fingerprint(hashes.SHA256()).hex()
        info.update(sha256=pin, connection=origin+"#sha256="+pin,
                    fingerprint_observation="presented-certificate-unverified")
        return info
    if mode not in ("auto", "managed"):
        raise ValueError("Unknown TLS mode")
    cert = x509.load_pem_x509_certificate(Path(cfg["cert"]).read_bytes())
    san = cert.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
    if re.fullmatch(r"[0-9.]+", host):
        if _ipv4(host) not in san.get_values_for_type(x509.IPAddress):
            raise ValueError("IP SAN does not match")
    elif host not in san.get_values_for_type(x509.DNSName):
        raise ValueError("Expected an exact DNS SAN")
    now = datetime.now(timezone.utc)
    if not cert.not_valid_before_utc <= now < cert.not_valid_after_utc:
        raise ValueError("Site certificate not valid at current time")
    pin = cert.fingerprint(hashes.SHA256()).hex()
    if mode == "auto":
        if cfg.get("sha256", pin) != pin:
            raise ValueError("Site certificate changed outside rotation")
        info["connection"] += "#sha256=" + pin
    info.update(sha256=pin, expires=cert.not_valid_after_utc.isoformat(),
                renew_soon=cert.not_valid_after_utc - now <= timedelta(days=30))
    return info


def check(cfg):
    info = describe(cfg)
    if cfg["mode"] in ("auto", "managed"):
        if Path(cfg["key"]).stat().st_mode & 0o077:
            raise ValueError("Private TLS key must be owner-only")
        ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER).load_cert_chain(cfg["cert"], cfg["key"], password=b"")
    return info


def configure(mode, host, port, *, cert=None, key=None, days=365, replace=False):
    import fcntl
    _validate_address(host, port)
    if mode not in ("auto", "managed", "proxy"):
        raise ValueError("HTTPS configuration required")
    root = directory()
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    if root.is_symlink() or root.stat().st_mode & 0o077 or root.stat().st_uid != os.geteuid():
        raise ValueError("TLS directory must be private and owned by this account")
    with (root/"lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        active = root/"active.json"
        if active.exists() and not replace:
            raise ValueError("Existing site retained. Use explicit rotation to change it.")
        cfg = dict(mode=mode, host=host, port=port)
        if mode == "auto":
            cert, key = _issue(host, days)
        if mode in ("auto", "managed"):
            if not cert or not key:
                raise ValueError("Both certificate and key are required")
            cfg.update(cert=str(Path(cert).resolve(strict=True)), key=str(Path(key).resolve(strict=True)))
        info = check(cfg)
        if mode == "auto":
            cfg["sha256"] = info["sha256"]
        _save(active, json.dumps(cfg).encode())
        return info


def set_port(port):
    """Persist a listener port change while retaining the active certificate."""
    import fcntl
    if not isinstance(port, int) or isinstance(port, bool) or not 1 <= port <= 65535:
        raise ValueError("Expected a TCP port from 1 to 65535")
    root = directory()
    active = root/"active.json"
    if root.is_symlink() or not active.is_file() or active.is_symlink():
        raise ValueError("HTTPS site is not configured")
    if root.stat().st_mode & 0o077 or root.stat().st_uid != os.geteuid():
        raise ValueError("TLS directory must be private and owned by this account")
    with (root/"lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        cfg = config()
        if cfg.get("mode") not in ("auto", "managed", "proxy"):
            raise ValueError("HTTPS site mode is not configurable")
        updated = dict(cfg, port=port)
        info = describe(updated)
        if cfg.get("mode") in ("auto", "managed"):
            check(updated)
        _save(active, json.dumps(updated).encode())
        return info


def launch_settings(host, port):
    """Never regenerate an incomplete installation or downgrade an invalid one."""
    root = directory()
    if root.is_symlink():
        raise ValueError("Refusing a linked TLS directory")
    if not root.exists():
        address = (os.environ.get("CX_SITE_HOST") or host).strip().lower()
        if address in ("", "0.0.0.0", "::", "*"):
            raise ValueError("Set CX_SITE_HOST to the site IPv4 address or DNS name for HTTPS")
        configure("auto", address, port)
    cfg = config()
    if cfg.get("mode") not in ("auto", "managed", "proxy"):
        raise ValueError("HTTPS configuration required")
    check(cfg)
    return cfg


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("operation", choices=["init", "rotate", "status", "launch"])
    parser.add_argument("mode", nargs="?", choices=["auto", "managed", "proxy"])
    parser.add_argument("host", nargs="?")
    parser.add_argument("--port", type=int, default=int(os.environ.get("MEMORY_SERVER_PORT", "8443")))
    parser.add_argument("--cert")
    parser.add_argument("--key")
    parser.add_argument("--days", type=int, default=365)
    args = parser.parse_args()
    if args.operation in ("init", "rotate"):
        if not args.mode or not args.host:
            parser.error("Provide mode and site host")
        info = configure(args.mode, args.host, args.port, cert=args.cert, key=args.key,
                         days=args.days, replace=args.operation=="rotate")
    else:
        if args.operation == "launch":
            cfg = launch_settings(os.environ.get("MEMORY_SERVER_HOST", ""), args.port)
            print(cfg["mode"])
            if cfg["mode"] in ("auto", "managed"):
                for field in ("cert", "key", "host", "port"):
                    value = str(cfg[field])
                    if any(c in value for c in "\r\n"):
                        raise ValueError("Invalid field")
                    print(value)
            return
        info = check(config())
    print(json.dumps(info, indent=2))
