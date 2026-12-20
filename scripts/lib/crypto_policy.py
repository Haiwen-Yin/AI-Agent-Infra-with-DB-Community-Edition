"""Host-local policy for bootstrap and application data. Never read keys from a payload."""
from __future__ import annotations

import base64
import json
import logging
import os
from pathlib import Path
import re
import stat
from types import MappingProxyType

from . import crypto_service as crypto

LOG = logging.getLogger(__name__)
IDENTIFIER = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,95}")


def _unique(items):
    result = {}
    for key, value in items:
        if key in result:
            raise ValueError("Duplicate policy field")
        result[key] = value
    return result


def _identifier(value):
    if not isinstance(value, str) or not IDENTIFIER.fullmatch(value):
        raise ValueError("Invalid policy identifier")
    return value


class LocalPolicy:
    def __init__(self, doc):
        if set(doc) != {"schema", "product", "domain", "subject", "active", "versions", "writes"}:
            raise ValueError("Invalid policy fields")
        if doc["schema"] != "chuanxu-local-policy/v1":
            raise ValueError("Unsupported policy schema")
        self.product = _identifier(doc["product"])
        self.domain = _identifier(doc["domain"])
        self.subject = _identifier(doc["subject"])
        self.active = _identifier(doc["active"])
        writes = doc["writes"]
        if not isinstance(writes, list) or not set(writes) <= {"config", "model-replay", "graph-state", "agent-key"}:
            raise ValueError("Unsupported write purpose")
        self.writes = frozenset(writes)
        versions = {}
        for name, item in doc["versions"].items():
            if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}", name):
                raise ValueError("Invalid key version")
            if set(item) in ({"transit", "policy_version"}, {"pkcs11", "policy_version"},
                             {"sm4_master", "policy_version"}):
                from . import edition_features
                if edition_features.EDITION != "Enterprise":
                    raise ValueError("External key management requires Enterprise")
                if "sm4_master" in item:
                    from .commercial_crypto import SoftwareKey
                    key = SoftwareKey(item["sm4_master"])
                elif "transit" in item:
                    from .vault_transit import TransitKey
                    key = TransitKey(item["transit"])
                else:
                    from .pkcs11_provider import TokenKey
                    key = TokenKey(item["pkcs11"])
                versions[name] = (crypto.Policy(key.reference, name, item["policy_version"]), key)
                continue
            if set(item) != {"key", "policy_version"}:
                raise ValueError("Invalid key record")
            key = base64.b64decode(item["key"], validate=True)
            if len(key) != 32:
                raise ValueError("Invalid local key")
            versions[name] = (crypto.Policy("local", _identifier(name), item["policy_version"]), key)
        if self.active not in versions:
            raise ValueError("Active key unavailable")
        self.versions = MappingProxyType(versions)
        active_key = versions[self.active][1]
        self.provider = getattr(active_key, "provider", "local")
        self.algorithm = getattr(active_key, "algorithm", "A256KW+A256GCM")
        self.replay_reference = self.provider + ":aigcm:v2:" + self.active

    def scope(self, purpose, resource):
        return crypto.Scope(self.product, self.domain, self.subject, purpose, resource, "1")

    def seal(self, value, purpose, resource):
        if purpose not in self.writes:
            raise ValueError("Encrypted writes not enabled for this purpose")
        policy, key = self.versions[self.active]
        return crypto.seal(crypto.canonical(value), self.scope(purpose, resource), policy, key)

    def open(self, blob, purpose, resource):
        try:
            policy, key = self.versions[crypto.retained_version(blob)]
            data = crypto.unseal(blob, self.scope(purpose, resource), policy, key)
            return json.loads(data)
        except (KeyError, ValueError, TypeError, RecursionError):
            LOG.warning("Local envelope read refused")
            raise ValueError("Local envelope unavailable") from None


def configured(environ=None):
    env = os.environ if environ is None else environ
    if "CX_CRYPTO_POLICY_FILE" not in env:
        return None
    try:
        path = Path(env["CX_CRYPTO_POLICY_FILE"])
        if not path.is_absolute() or path.is_symlink():
            raise ValueError()
        fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0))
        with os.fdopen(fd, "rb") as stream:
            st = os.fstat(fd)
            if (not stat.S_ISREG(st.st_mode) or st.st_size > 65536 or st.st_mode & 0o077
                    or st.st_uid not in (0, os.geteuid())):
                raise ValueError()
            return LocalPolicy(json.load(stream, object_pairs_hook=_unique))
    except (OSError, AttributeError, KeyError, TypeError, ValueError, RecursionError):
        LOG.error("Host cryptographic policy rejected")
        raise ValueError("Invalid or unavailable host cryptographic policy") from None
