"""Offline release trust. Resolve signing requirements outside the archive."""
import base64
from datetime import datetime, timezone
import hashlib
import json
import logging
import os
from pathlib import Path
import stat

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from . import crypto_service as crypto
from .crypto_policy import _unique, _identifier

ENV = "CX_RELEASE_TRUST_FILE"
LOG = logging.getLogger(__name__)


def _read(path, private=False):
    path = Path(path)
    if not path.is_absolute() or path.is_symlink():
        raise ValueError("Absolute local file required")
    fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0))
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(fd)
        if (not stat.S_ISREG(info.st_mode) or info.st_uid not in (0, os.geteuid())
                or info.st_mode & (0o077 if private else 0o022)):
            raise ValueError("Unsafe signing file permissions")
        data = stream.read(65537)
        if len(data) > 65536:
            raise ValueError("Oversize signing file")
        return data


def private_key(path):
    return serialization.load_pem_private_key(_read(Path(path).absolute(), True), password=None)


def _policy(path, manifest, purpose="software-release"):
    if purpose == "software-release":
        from .product_identity import release_product
        product = release_product(manifest)["product_key"]
        resource = "package-files.sha256"
    elif purpose in ("agent-host","skill") and manifest.get("family") == purpose:
        product = purpose
        resource = "host.json" if purpose == "agent-host" else "manifest.json"
    else:
        raise ValueError("Invalid release purpose")
    return resolve_policy(path, product, purpose, resource, manifest["version"])


def resolve_policy(path, product, purpose, resource, revision):
    doc = json.loads(_read(path), object_pairs_hook=_unique)
    if not isinstance(doc, dict) or doc.get("status") != "ACTIVE":
        raise ValueError("Inactive or inapplicable release trust")
    return _public_policy_at(doc, product, purpose, resource, revision, datetime.now(timezone.utc))


def _public_policy_at(doc, product, purpose, resource, revision, at):
    if purpose == "audit-export" and isinstance(doc, dict) and "sm2_public_key" in doc:
        doc = doc.copy()
        pem = doc.pop("sm2_public_key")
        if not isinstance(pem, str) or not pem.startswith("-----BEGIN PUBLIC KEY-----"):
            raise ValueError("Invalid SM2 audit key")
    if (not isinstance(doc, dict) or set(doc) != {
            "schema", "purpose", "product", "domain", "key_ref", "key_version", "policy_version",
            "mode", "status", "valid_from", "expires_at", "public_keys"}
            or doc["schema"] != "chuanxu-release-trust/v1" or doc["purpose"] != purpose
            or doc["product"] != product):
        raise ValueError("Inactive or inapplicable release trust")
    if not (datetime.fromisoformat(doc["valid_from"]) <= at
            < datetime.fromisoformat(doc["expires_at"])):
        raise ValueError("Outside release trust window")
    mode = doc["mode"]
    keys = doc["public_keys"]
    if not isinstance(keys, dict) or mode not in crypto.MODES or set(keys) != set(crypto.MODES[mode]):
        raise ValueError("Incomplete release trust")
    policy = crypto.Policy(_identifier(doc["key_ref"]), _identifier(doc["key_version"]), doc["policy_version"])
    scope = crypto.Scope(product, _identifier(doc["domain"]), policy.key_ref, doc["purpose"],
                         resource, revision)
    return scope, policy, mode, {k: serialization.load_pem_public_key(v.encode("ascii")) for k,v in keys.items()}


def sign_manifest(data, manifest, trust, keys, purpose="software-release"):
    scope, policy, mode, trusted = _policy(trust, manifest, purpose)
    if set(keys) != set(trusted):
        raise ValueError("Signing keys do not match required mode")
    envelope = crypto.sign(data, scope, policy, mode, keys)
    crypto.verify(data, envelope, scope, policy, mode, trusted)
    return envelope


def verify_agent(data, signature, directory, purpose):
    if purpose not in ("agent-host","skill") or len(signature)>65536:
        raise ValueError("Invalid Agent signature")
    manifest = json.loads(data,object_pairs_hook=_unique)
    params = _policy(directory/(purpose+".json"),manifest,purpose)
    crypto.verify(data,json.loads(signature,object_pairs_hook=_unique),*params)


def verify_manifest(archive, root, public_key, transport_digest):
    try:
        name = root + "release-signature.json"
        if archive.getinfo(name).file_size > 65536:
            raise ValueError()
        envelope = json.loads(archive.read(name).decode("ascii"), object_pairs_hook=_unique)
        data = archive.read(root + "package-files.sha256")
        if ENV in os.environ:
            manifest = json.loads(archive.read(root + "build-manifest.json"), object_pairs_hook=_unique)
            scope, policy, mode, trusted = _policy(os.environ[ENV], manifest)
            crypto.verify(data, envelope, scope, policy, mode, trusted)
            return policy.key_ref
        digest = hashlib.sha256(data).hexdigest()
        if (not public_key or envelope.get("schema") != "chuanxu-release-signature/v1"
                or envelope.get("signed_object") != "package-files.sha256"
                or envelope.get("algorithm") != "ED25519" or envelope.get("digest") != digest):
            raise ValueError()
        def decode(value):
            return base64.b64decode(value + "=" * (-len(value) % 4), altchars=b"-_", validate=True)
        key = Ed25519PublicKey.from_public_bytes(decode(public_key))
        key.verify(decode(envelope["signature"]), b"chuanxu-release-manifest/v1\n" + digest.encode("ascii"))
        return "ed25519:" + hashlib.sha256(decode(public_key)).hexdigest()
    except Exception:
        LOG.warning("Release signature rejected archive_sha256=%s managed=%s", transport_digest, ENV in os.environ)
        raise ValueError("Release signature verification failed") from None
