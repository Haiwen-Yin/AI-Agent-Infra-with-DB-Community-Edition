"""Local provider for policy-bound encrypted data and detached signatures.

Callers supply trusted policy and resource identity independently of the
received document. Key material stays with the caller or its provider.
"""
from __future__ import annotations

import base64
from dataclasses import dataclass, asdict
import hashlib
import hmac
from abc import ABC, abstractmethod
import json
import os
from typing import Mapping

from cryptography.exceptions import InvalidSignature, InvalidTag, UnsupportedAlgorithm
from cryptography.hazmat.primitives.asymmetric import ed25519
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.keywrap import aes_key_wrap, aes_key_unwrap, InvalidUnwrap


PREFIX = "aigcm:v2:"
MODES = {"traditional": ("Ed25519",), "hybrid": ("Ed25519", "ML-DSA-65"),
         "post-quantum": ("ML-DSA-65",)}


def canonical(value) -> bytes:
    return json.dumps(value, sort_keys=True, ensure_ascii=True, allow_nan=False,
                      separators=(",", ":")).encode("ascii")


def _b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def _bytes(text: str) -> bytes:
    if not isinstance(text, str):
        raise ValueError("Invalid encoding")
    data = base64.b64decode(text, validate=True)
    if _b64(data) != text:
        raise ValueError("Noncanonical encoding")
    return data


@dataclass(frozen=True)
class Scope:
    product: str
    domain: str
    subject: str
    purpose: str
    resource: str
    revision: str

    def __post_init__(self):
        if any(type(v) is not str or not v.strip() for v in asdict(self).values()):
            raise ValueError("Incomplete cryptographic scope")


@dataclass(frozen=True)
class Policy:
    key_ref: str
    key_version: str
    policy_version: int

    def __post_init__(self):
        if (type(self.policy_version) is not int or self.policy_version < 1 or
                any(type(v) is not str or not v.strip() or len(v)>128
                    for v in (self.key_ref, self.key_version))):
            raise ValueError("Invalid cryptographic policy")


def _header(scope: Scope, policy: Policy, algorithm: str) -> dict:
    return dict(asdict(policy), purpose=scope.purpose, algorithm=algorithm,
                provider="local", schema="chuanxu-envelope/v2")


class WrappingProvider(ABC):
    data_key_size = 32

    @staticmethod
    def encrypt_data(key, nonce, data, aad):
        return AESGCM(key).encrypt(nonce, data, aad)

    @staticmethod
    def decrypt_data(key, nonce, data, aad):
        return AESGCM(key).decrypt(nonce, data, aad)

    @abstractmethod
    def wrap(self, dek): ...

    @abstractmethod
    def unwrap(self, wrapped): ...

    @abstractmethod
    def confirmation(self, message): ...


def confirmation(key, message):
    if isinstance(key, WrappingProvider):
        return key.confirmation(canonical([key.reference, _b64(message)]))
    return hmac.digest(key, message, "sha256").hex()


def _data_header(scope, policy, key):
    if isinstance(key, WrappingProvider):
        if policy.key_ref != key.reference:
            raise ValueError("Provider key mismatch")
        return dict(_header(scope, policy, key.algorithm), provider=key.provider)
    if type(key) is not bytes or len(key) != 32:
        raise ValueError("AES-256 wrapping key required")
    return _header(scope, policy, "A256KW+A256GCM")


def seal(data: bytes, scope: Scope, policy: Policy, wrapping_key: bytes | WrappingProvider) -> str:
    header = _data_header(scope, policy, wrapping_key)
    provider = wrapping_key if isinstance(wrapping_key, WrappingProvider) else WrappingProvider
    dek = os.urandom(provider.data_key_size)
    nonce = os.urandom(12)
    wrapped = (wrapping_key.wrap(dek) if isinstance(wrapping_key, WrappingProvider)
               else aes_key_wrap(wrapping_key, dek))
    header.update(wrapped=_b64(wrapped), nonce=_b64(nonce))
    ciphertext = provider.encrypt_data(dek, nonce, data, canonical([header, asdict(scope)]))
    return PREFIX + _b64(canonical(dict(header, ciphertext=_b64(ciphertext))))


def _parse(blob: str) -> dict:
    if not isinstance(blob, str) or not blob.startswith(PREFIX):
        raise ValueError("Unsupported encrypted envelope")
    raw = _bytes(blob[len(PREFIX):])
    doc = json.loads(raw)
    if not isinstance(doc, dict) or canonical(doc) != raw:
        raise ValueError("Invalid envelope")
    return doc


def retained_version(blob: str) -> str:
    """Untrusted lookup hint for a fixed, in-memory map of retained keys only."""
    value = _parse(blob).get("key_version")
    if type(value) is not str or not 0 < len(value) <= 128:
        raise ValueError("Invalid key reference")
    return value


def unseal(blob: str, scope: Scope, policy: Policy, wrapping_key: bytes | WrappingProvider) -> bytes:
    try:
        doc = _parse(blob)
        ciphertext = _bytes(doc.pop("ciphertext"))
        expected = _data_header(scope, policy, wrapping_key)
        expected.update(nonce=doc["nonce"], wrapped=doc["wrapped"])
        nonce, wrapped = _bytes(doc["nonce"]), _bytes(doc["wrapped"])
        if canonical(doc) != canonical(expected) or len(nonce) != 12:
            raise ValueError()
        if isinstance(wrapping_key, WrappingProvider):
            dek = wrapping_key.unwrap(wrapped)
        else:
            if len(wrapped) != 40:
                raise ValueError()
            dek = aes_key_unwrap(wrapping_key, wrapped)
        provider = wrapping_key if isinstance(wrapping_key, WrappingProvider) else WrappingProvider
        if type(dek) is not bytes or len(dek) != provider.data_key_size:
            raise ValueError()
        return provider.decrypt_data(dek, nonce, ciphertext, canonical([doc, asdict(scope)]))
    except (InvalidTag, InvalidUnwrap, ValueError, KeyError, TypeError, RecursionError):
        raise ValueError("Envelope authentication failed") from None


def _signature_input(data: bytes, scope: Scope, policy: Policy, mode: str):
    if mode not in MODES:
        raise ValueError("Unsupported signature policy")
    header = dict(asdict(policy), schema="chuanxu-signature/v2", mode=mode,
                  scope=asdict(scope), sha256=hashlib.sha256(data).hexdigest())
    return header, canonical(header)


def _kind(name, private):
    if name == "Ed25519":
        return ed25519.Ed25519PrivateKey if private else ed25519.Ed25519PublicKey
    from cryptography.hazmat.primitives.asymmetric import mldsa
    return mldsa.MLDSA65PrivateKey if private else mldsa.MLDSA65PublicKey


def sign(data: bytes, scope: Scope, policy: Policy, mode: str, keys: Mapping) -> dict:
    header, message = _signature_input(data, scope, policy, mode)
    signatures = {}
    try:
        for name in MODES[mode]:
            key = keys[name]
            if not isinstance(key, _kind(name, True)):
                raise ValueError()
            signatures[name] = _b64(key.sign(message))
    except (KeyError, ImportError, UnsupportedAlgorithm, ValueError, TypeError):
        raise ValueError("Required signing provider unavailable") from None
    return dict(header, signatures=signatures)


def verify(data: bytes, signature: dict, scope: Scope, policy: Policy, mode: str,
           trusted_keys: Mapping) -> None:
    """Verify every locally required signature with independently pinned keys."""
    header, message = _signature_input(data, scope, policy, mode)
    try:
        if not isinstance(signature, dict):
            raise ValueError()
        received = signature.copy()
        signatures = received.pop("signatures")
        if (not isinstance(signatures, dict) or set(signatures) != set(MODES[mode])
                or canonical(received) != canonical(header)):
            raise ValueError()
        for name in MODES[mode]:
            key = trusted_keys[name]
            if not isinstance(key, _kind(name, False)):
                raise ValueError()
            key.verify(_bytes(signatures[name]), message)
    except (KeyError, InvalidSignature, ImportError, UnsupportedAlgorithm, ValueError,
            TypeError, RecursionError):
        raise ValueError("Signature verification failed") from None
