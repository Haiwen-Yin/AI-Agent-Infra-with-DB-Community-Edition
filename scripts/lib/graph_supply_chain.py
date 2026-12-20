"""Canonical Graph Definition supply-chain envelopes.

Private signing material is passed by a local publisher and never written to
the database, exported document metadata, audit detail, or application logs.
The service accepts unsigned definitions only as untrusted Draft candidates.
"""

from __future__ import annotations

import base64
import hashlib
import json
import logging
import os
import re
from datetime import datetime, timezone
from typing import Any, Dict, Iterable, List, Optional


SUPPLY_CHAIN_VERSION = "1.0"
COMPATIBILITY_LEVELS = frozenset({"COMPATIBLE", "MIGRATION_REQUIRED", "INCOMPATIBLE"})


def canonical_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":"), allow_nan=False)


def digest(value: Any) -> str:
    return hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()


def _b64(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).decode("ascii").rstrip("=")


def _unb64(value: str) -> bytes:
    return base64.urlsafe_b64decode(str(value) + "=" * (-len(str(value)) % 4))


def _signature_payload(document: Dict[str, Any]) -> Dict[str, Any]:
    copy = json.loads(canonical_json(document))
    copy.pop("export_digest", None)
    envelope = copy.setdefault("supply_chain", {})
    envelope.pop("signature", None)
    return copy


def normalize_dependencies(dependencies: Optional[Iterable[Dict[str, Any]]]) -> List[Dict[str, str]]:
    result: List[Dict[str, str]] = []
    for item in dependencies or []:
        if not isinstance(item, dict):
            raise ValueError("dependency lock entries must be objects")
        kind = str(item.get("kind") or "").strip().upper()
        name = str(item.get("name") or "").strip()
        version = str(item.get("version") or "").strip()
        item_digest = str(item.get("digest") or "").strip().lower()
        if not kind or not name or not version:
            raise ValueError("dependency lock requires kind, name, and version")
        if item_digest and not re.fullmatch(r"[0-9a-f]{64}", item_digest):
            raise ValueError("dependency digest must be a SHA-256 hex digest")
        result.append({"kind": kind, "name": name, "version": version, "digest": item_digest})
    return sorted(result, key=lambda item: (item["kind"], item["name"], item["version"], item["digest"]))


def make_envelope(document: Dict[str, Any], *, publisher: str = "", source_uri: str = "",
                  parent_digest: str = "", dependencies: Optional[Iterable[Dict[str, Any]]] = None,
                  compatibility: str = "COMPATIBLE", compiler_version: str = "") -> Dict[str, Any]:
    if not isinstance(document, dict):
        raise ValueError("Graph Definition document must be an object")
    level = str(compatibility or "COMPATIBLE").upper()
    if level not in COMPATIBILITY_LEVELS:
        raise ValueError("invalid compatibility level")
    if parent_digest and not re.fullmatch(r"[0-9a-f]{64}", str(parent_digest).lower()):
        raise ValueError("parent digest must be a SHA-256 hex digest")
    return {
        "schema_version": SUPPLY_CHAIN_VERSION,
        "publisher": str(publisher or "")[:256],
        "source_uri": str(source_uri or "")[:1024],
        "parent_digest": str(parent_digest or "").lower(),
        "dependencies": normalize_dependencies(dependencies),
        "compatibility": level,
        "compiler_version": str(compiler_version or "")[:64],
        "document_digest": digest({key: value for key, value in document.items() if key != "export_digest"}),
    }


def attach_envelope(document: Dict[str, Any], **kwargs: Any) -> Dict[str, Any]:
    result = json.loads(canonical_json(document))
    result["supply_chain"] = make_envelope(result, **kwargs)
    result["export_digest"] = digest(_signature_payload(result))
    return result


def sign_document(document: Dict[str, Any], private_key: bytes, *, key_id: str) -> Dict[str, Any]:
    if not str(key_id or "").strip():
        raise ValueError("publisher key id is required")
    try:
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        key = Ed25519PrivateKey.from_private_bytes(private_key)
    except Exception as exc:
        raise ValueError("invalid Ed25519 private key") from exc
    result = json.loads(canonical_json(document))
    envelope = result.setdefault("supply_chain", make_envelope(result))
    payload = canonical_json(_signature_payload(result)).encode("utf-8")
    envelope["signature"] = {"algorithm": "ED25519", "key_id": str(key_id)[:256],
                              "value": _b64(key.sign(payload))}
    result["export_digest"] = digest(_signature_payload(result))
    return result


def sign_scoped_document(document, *, scope, policy, mode, private_keys):
    """Sign a Graph export under the publisher's configured policy."""
    from . import crypto_service as crypto
    if scope.purpose != "graph-export":
        raise ValueError("Graph export scope required")
    result = json.loads(canonical_json(document))
    envelope = result.setdefault("supply_chain", make_envelope(result))
    envelope["issued_at"] = datetime.now(timezone.utc).isoformat()
    payload = _signature_payload(result)
    result["export_digest"] = digest(payload)
    envelope["signature"] = crypto.sign(canonical_json(payload).encode(), scope, policy, mode, private_keys)
    return result


def export_policy(document, path, product):
    from .release_trust import resolve_policy
    source = document.get("source") or {}
    return resolve_policy(path, product, "graph-export", source["graph_id"], source["graph_version_id"])


def inspect_history(document, path, product):
    """Verify a retained publisher signature without granting import or publication rights."""
    from . import release_trust
    from .crypto_policy import _unique
    try:
        pin = json.loads(release_trust._read(path), object_pairs_hook=_unique)
        if pin["status"] not in {"ACTIVE", "RETIRED", "REVOKED", "EXPIRED"}:
            raise ValueError()
        if document["format"] != "chuanxu-graph-definition" or document["format_version"] != "1":
            raise ValueError()
        source = document["source"]
        envelope = document["supply_chain"]
        now = datetime.now(timezone.utc)
        start = datetime.fromisoformat(pin["valid_from"])
        end = datetime.fromisoformat(pin["expires_at"])
        # Earlier scoped signatures had no signed date. Resolve the retained
        # public keys inside their window, without claiming a signing date.
        issued = datetime.fromisoformat(envelope["issued_at"]) if "issued_at" in envelope else None
        if issued is not None and issued > now:
            raise ValueError()
        scope, policy, mode, keys = release_trust._public_policy_at(
            pin, product, "graph-export", source["graph_id"], source["graph_version_id"], issued or start)
        verified = verify_document(document, keys, scope=scope, policy=policy, mode=mode)
        if not verified["verified"]:
            raise ValueError()
        return dict(signature_valid=True, grants_authority=False, timestamp_independently_verified=False,
                    product=product, graph_id=source["graph_id"], graph_version_id=source["graph_version_id"],
                    export_digest=document["export_digest"], issued_at=envelope.get("issued_at"),
                    signing_window="WITHIN" if issued else "UNKNOWN", within_window_now=start <= now < end,
                    retained_status=pin["status"], mode=mode, key_version=policy.key_version,
                    policy_version=policy.policy_version)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError):
        raise ValueError("Cannot verify retained Graph export") from None


def verify_import(document, legacy_keys=None):
    """A configured trust requirement also applies to preview and draft creation."""
    if "CX_GRAPH_TRUST_FILE" not in os.environ:
        result = verify_document(document, legacy_keys or {})
        signature = (document.get("supply_chain") or {}).get("signature") if isinstance(document.get("supply_chain"),dict) else None
        if isinstance(signature,dict) and signature.get("schema") == "chuanxu-signature/v2":
            raise ValueError("Graph signature requires a configured trust policy")
        return result
    try:
        from .product_identity import identity
        scope,policy,mode,keys = export_policy(document, os.environ["CX_GRAPH_TRUST_FILE"], identity()["product_key"])
        verification = verify_document(document, keys, scope=scope, policy=policy, mode=mode)
        if not verification["trusted"]:
            raise ValueError()
        return dict(verification,mode=mode,policy_version=policy.policy_version,key_version=policy.key_version)
    except Exception:
        logging.getLogger(__name__).warning("Managed Graph Definition import rejected")
        raise ValueError("Graph signature or trust policy rejected") from None


def verify_document(document: Dict[str, Any], trusted_public_keys: Dict[str, str], *,
                    scope=None, policy=None, mode=None) -> Dict[str, Any]:
    if not isinstance(document, dict):
        return {"verified": False, "trusted": False, "code": "DOCUMENT_REQUIRED"}
    envelope = document.get("supply_chain") or {}
    if not isinstance(envelope, dict):
        return {"verified": False, "trusted": False, "code": "SIGNATURE_INVALID"}
    expected = str(envelope.get("document_digest") or "")
    actual = digest({key: value for key, value in document.items() if key not in {"export_digest", "supply_chain"}})
    # The envelope digest covers the export excluding mutable presentation
    # metadata. It is deliberately checked before a signature is considered.
    if expected and expected != actual:
        return {"verified": False, "trusted": False, "code": "DOCUMENT_DIGEST_MISMATCH"}
    signature = envelope.get("signature") or {}
    if not isinstance(signature, dict):
        return {"verified": False, "trusted": False, "code": "SIGNATURE_INVALID"}
    if scope is not None or policy is not None or mode is not None:
        from . import crypto_service as crypto
        try:
            if not isinstance(scope, crypto.Scope) or scope.purpose != "graph-export" or policy is None:
                raise ValueError()
            payload = _signature_payload(document)
            if document.get("export_digest") != digest(payload):
                raise ValueError()
            crypto.verify(canonical_json(payload).encode(), signature, scope, policy, mode, trusted_public_keys)
        except (TypeError, ValueError):
            return {"verified": False, "trusted": False, "code": "SIGNATURE_INVALID"}
        return {"verified": True, "trusted": True, "code": "VERIFIED", "key_id": policy.key_ref,
                "compatibility": str(envelope.get("compatibility") or "COMPATIBLE").upper()}
    key_id = str(signature.get("key_id") or "")
    if not signature:
        return {"verified": False, "trusted": False, "code": "UNSIGNED"}
    if str(signature.get("algorithm") or "").upper() != "ED25519":
        return {"verified": False, "trusted": False, "code": "SIGNATURE_ALGORITHM_UNSUPPORTED"}
    public_key = trusted_public_keys.get(key_id)
    if not public_key:
        return {"verified": False, "trusted": False, "code": "PUBLISHER_UNTRUSTED", "key_id": key_id}
    try:
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
        Ed25519PublicKey.from_public_bytes(_unb64(public_key)).verify(
            _unb64(str(signature.get("value") or "")), canonical_json(_signature_payload(document)).encode("utf-8"),
        )
    except Exception:
        return {"verified": False, "trusted": False, "code": "SIGNATURE_INVALID", "key_id": key_id}
    return {"verified": True, "trusted": True, "code": "VERIFIED", "key_id": key_id,
            "compatibility": str(envelope.get("compatibility") or "COMPATIBLE").upper()}


def scan_document(document: Dict[str, Any], *, supported_dependencies: Optional[Iterable[Dict[str, Any]]] = None,
                  edition: str = "Enterprise") -> List[Dict[str, str]]:
    """Return deterministic import findings without executing imported content."""
    findings: List[Dict[str, str]] = []
    envelope = document.get("supply_chain") or {}
    definition = document.get("definition") or {}
    for dependency in normalize_dependencies(envelope.get("dependencies") or []):
        if supported_dependencies is not None and dependency not in normalize_dependencies(supported_dependencies):
            findings.append({"code": "DEPENDENCY_UNAVAILABLE", "severity": "HIGH", "detail": dependency["name"]})
    for node in ((definition.get("version") or {}).get("nodes") or []):
        config = node.get("config") if isinstance(node, dict) else {}
        text = canonical_json(config or {}).lower()
        if any(marker in text for marker in ("__import__", "subprocess", "os.system", "eval(", "exec(")):
            findings.append({"code": "ARBITRARY_CODE_REJECTED", "severity": "CRITICAL", "detail": str(node.get("node_key") or "")})
        if str(node.get("node_type") or "").upper() == "SCHEDULER" and str(edition).lower() == "community":
            findings.append({"code": "EDITION_MISMATCH", "severity": "HIGH", "detail": "SCHEDULER"})
    if str(envelope.get("compatibility") or "COMPATIBLE").upper() == "INCOMPATIBLE":
        findings.append({"code": "INCOMPATIBLE_IMPORT", "severity": "HIGH", "detail": "declared"})
    return findings
