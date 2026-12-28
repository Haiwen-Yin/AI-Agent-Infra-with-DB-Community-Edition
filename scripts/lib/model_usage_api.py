"""Governed model forwarding, usage accounting, and wallboard projections.

The module deliberately stores request metadata and usage facts only. Provider
credentials and prompt/response bodies never enter the ledger.
"""
from __future__ import annotations

import hashlib
import json
import secrets
import time
import urllib.error
import urllib.request
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Dict, Iterable, List, Optional

from . import connection, identity_api, model_governance_api
from . import model_credentials, model_dispatch, native_runtime
from .llm_transport import request_timeout_seconds
from .model_results import (ChatCompletionStream, ModelResultError, decode_json,
                            normalize_usage, parse_completion, sse_events)


class ModelUsageError(RuntimeError):
    pass


class ModelUsageConflict(ModelUsageError):
    pass


def _db_bool(value: bool) -> Any:
    return bool(value) if str(getattr(connection, "DATABASE_DIALECT", "")).lower() == "postgresql" else ("Y" if value else "N")


def _as_bool(value: Any) -> bool:
    return value is True or str(value or "").strip().upper() in {"Y", "YES", "TRUE", "1", "ON"}


def routing_policy(actor: str, agent_id: str = "", profile_id: str = "") -> Dict[str, Any]:
    access = identity_api.effective_access(actor, "model_gateway.manage")
    if access.get("decision") != "ALLOW": raise PermissionError("model gateway management permission is required")
    row = _row(connection.execute_query_one("SELECT POLICY_ID,AGENT_ID,PROFILE_ID,ROUTING_MODE,GATEWAY_ENABLED,DIRECT_ALLOWED,GATEWAY_URL,UPDATED_BY,UPDATED_AT,REASON FROM CX_MODEL_ROUTING_POLICIES WHERE (AGENT_ID=:agent OR AGENT_ID IS NULL) AND (PROFILE_ID=:profile OR PROFILE_ID IS NULL) ORDER BY CASE WHEN AGENT_ID IS NULL THEN 1 ELSE 0 END, CASE WHEN PROFILE_ID IS NULL THEN 1 ELSE 0 END, UPDATED_AT DESC FETCH FIRST 1 ROWS ONLY", {"agent": agent_id or None, "profile": profile_id or None}))
    if row:
        row["gateway_enabled"] = _as_bool(row.get("gateway_enabled"))
        row["direct_allowed"] = _as_bool(row.get("direct_allowed"))
        return row
    return {"routing_mode": "OPTIONAL", "gateway_enabled": False, "direct_allowed": True, "gateway_url": "", "agent_id": agent_id, "profile_id": profile_id}


def set_routing_policy(actor: str, agent_id: str, profile_id: str, gateway_enabled: bool, direct_allowed: bool, reason: str, gateway_url: str = "") -> Dict[str, Any]:
    access = identity_api.effective_access(actor, "model_gateway.manage")
    if access.get("decision") != "ALLOW": raise PermissionError("model gateway management permission is required")
    url = str(gateway_url or "").strip()[:512]
    if url and not (url.startswith("http://") or url.startswith("https://")): raise ValueError("gateway URL must use http or https")
    current = _row(connection.execute_query_one(
        "SELECT POLICY_ID FROM CX_MODEL_ROUTING_POLICIES WHERE "
        "((AGENT_ID=:agent) OR (AGENT_ID IS NULL AND :agent IS NULL)) AND "
        "((PROFILE_ID=:profile) OR (PROFILE_ID IS NULL AND :profile IS NULL)) "
        "ORDER BY UPDATED_AT DESC FETCH FIRST 1 ROWS ONLY",
        {"agent": agent_id or None, "profile": profile_id or None},
    ))
    policy_id = str(current.get("policy_id") or _id("MRP"))
    params = {"id": policy_id, "agent": agent_id or None, "profile": profile_id or None,
              "enabled": _db_bool(gateway_enabled), "direct": _db_bool(direct_allowed),
              "url": url or None, "actor": actor, "reason": reason[:500]}
    if current:
        connection.execute(
            "UPDATE CX_MODEL_ROUTING_POLICIES SET ROUTING_MODE='OPTIONAL',GATEWAY_ENABLED=:enabled,"
            "DIRECT_ALLOWED=:direct,GATEWAY_URL=:url,UPDATED_BY=:actor,UPDATED_AT=CURRENT_TIMESTAMP,REASON=:reason "
            "WHERE POLICY_ID=:id", params,
        )
    else:
        connection.execute("INSERT INTO CX_MODEL_ROUTING_POLICIES(POLICY_ID,AGENT_ID,PROFILE_ID,ROUTING_MODE,GATEWAY_ENABLED,DIRECT_ALLOWED,GATEWAY_URL,UPDATED_BY,REASON) VALUES(:id,:agent,:profile,'OPTIONAL',:enabled,:direct,:url,:actor,:reason)", params)
    return {"policy_id": policy_id, "agent_id": agent_id, "profile_id": profile_id, "routing_mode": "OPTIONAL", "gateway_enabled": gateway_enabled, "direct_allowed": direct_allowed, "gateway_url": url, "updated_by": actor}


def _row(value: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    return {str(k).lower(): v for k, v in dict(value or {}).items()}


def _id(prefix: str) -> str:
    return prefix + "_" + secrets.token_hex(12)


def _digest(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True, default=str).encode()).hexdigest()


def _token(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _scope(actor: str) -> Dict[str, Any]:
    access = identity_api.effective_access(actor, "model_usage.read")
    if access.get("decision") != "ALLOW": raise PermissionError("model usage permission is required")
    return access


def _usage_scope(actor: str, alias: str = "u", resource_scope: Optional[Dict[str, Any]] = None) -> tuple[str, Dict[str, Any]]:
    """Scope ledger aggregates to the caller and its visible Agent set."""
    try:
        visibility = identity_api._agent_visibility_clause(actor)
    except Exception as exc:
        raise PermissionError("model usage scope is unavailable") from exc
    clause = (
        "(" + alias + ".ACTOR_PRINCIPAL_ID=:actor OR EXISTS (SELECT 1 FROM CX_PRINCIPALS p "
        "WHERE p.PRINCIPAL_ID=" + alias + ".AGENT_ID AND p.PRINCIPAL_TYPE='AGENT' AND "
        + visibility + "))"
    )
    params: Dict[str, Any] = {"actor": actor}
    if ":principal_id" in visibility:
        params["principal_id"] = actor
    scope = resource_scope or {}
    if scope.get("security_domain_id"):
        clause += " AND " + alias + ".AGENT_ID IS NOT NULL AND EXISTS (SELECT 1 FROM CX_DOMAIN_MEMBERS wdm WHERE wdm.PRINCIPAL_ID=" + alias + ".AGENT_ID AND wdm.SECURITY_DOMAIN_ID=:wallboard_domain AND wdm.STATUS='ACTIVE' AND (wdm.VALID_UNTIL IS NULL OR wdm.VALID_UNTIL>CURRENT_TIMESTAMP))"
        params["wallboard_domain"] = str(scope["security_domain_id"])
    if scope.get("organization_id"):
        clause += (
            " AND " + alias + ".AGENT_ID IS NOT NULL AND EXISTS (SELECT 1 FROM CX_AGENT_RELATIONSHIPS war "
            "JOIN CX_ORGANIZATION_MEMBERS wom ON wom.PRINCIPAL_ID=war.PRINCIPAL_ID "
            "WHERE war.AGENT_ID=" + alias + ".AGENT_ID AND war.RELATIONSHIP_ROLE='PRIMARY_OWNER' "
            "AND war.STATUS='ACTIVE' AND wom.STATUS='ACTIVE' "
            "AND (wom.VALID_UNTIL IS NULL OR wom.VALID_UNTIL>CURRENT_TIMESTAMP) "
            "AND EXISTS (SELECT 1 FROM CX_ORGANIZATION_CLOSURE woc "
            "WHERE woc.ANCESTOR_ID=:wallboard_org AND woc.DESCENDANT_ID=wom.ORGANIZATION_ID))"
        )
        params["wallboard_org"] = str(scope["organization_id"])
    return clause, params


def issue_gateway_credential(actor: str, name: str, scopes: List[str], expires_at: str = "") -> Dict[str, Any]:
    access = identity_api.effective_access(actor, "model_gateway.manage")
    if access.get("decision") != "ALLOW": access = identity_api.effective_access(actor, "platform.manage")
    if access.get("decision") != "ALLOW":
        raise PermissionError("model gateway management permission is required")
    normalized_scopes = sorted({str(item or "").strip() for item in scopes if str(item or "").strip()})
    if "model.forward" not in normalized_scopes:
        raise ModelUsageError("gateway credential requires model.forward scope")
    for item in normalized_scopes:
        if item != "model.forward" and not item.startswith(("profile:", "agent:")):
            raise ModelUsageError("gateway credential contains an unsupported scope")
        if item.startswith(("profile:", "agent:")) and not item.split(":", 1)[1]:
            raise ModelUsageError("gateway credential contains an invalid scope")
    raw = "cxgw_" + secrets.token_urlsafe(30)
    credential_id = _id("GWC")
    connection.execute(
        "INSERT INTO CX_MODEL_GATEWAY_CREDENTIALS(CREDENTIAL_ID,DISPLAY_NAME,TOKEN_DIGEST,SCOPES_JSON,STATUS,EXPIRES_AT,CREATED_BY) "
        "VALUES(:id,:name,:digest,:scopes,'ACTIVE',:credential_expires_at,:actor)",
        {"id": credential_id, "name": name[:160], "digest": _token(raw), "scopes": json.dumps(normalized_scopes[:50]), "credential_expires_at": expires_at or None, "actor": actor},
    )
    return {"credential_id": credential_id, "token": raw, "display_name": name[:160], "status": "ACTIVE", "scopes": normalized_scopes[:50], "expires_at": expires_at}


def revoke_gateway_credential(actor: str, credential_id: str, reason: str) -> Dict[str, Any]:
    access = identity_api.effective_access(actor, "model_gateway.manage")
    if access.get("decision") != "ALLOW": access = identity_api.effective_access(actor, "platform.manage")
    if access.get("decision") != "ALLOW":
        raise PermissionError("model gateway management permission is required")
    changed = connection.execute("UPDATE CX_MODEL_GATEWAY_CREDENTIALS SET STATUS='REVOKED',REVOKED_AT=CURRENT_TIMESTAMP,REVOKED_BY=:actor,REVOKE_REASON=:reason WHERE CREDENTIAL_ID=:id AND STATUS='ACTIVE'", {"actor": actor, "reason": reason[:500], "id": credential_id})
    return {"credential_id": credential_id, "status": "REVOKED", "changed": int(changed or 0)}


def _credential(raw: str, *, query_one=None) -> Optional[Dict[str, Any]]:
    if not raw:
        return None
    query = query_one or connection.execute_query_one
    return _row(query("SELECT CREDENTIAL_ID,DISPLAY_NAME,SCOPES_JSON,STATUS,EXPIRES_AT,CREATED_BY FROM CX_MODEL_GATEWAY_CREDENTIALS WHERE TOKEN_DIGEST=:digest AND STATUS='ACTIVE' AND (EXPIRES_AT IS NULL OR EXPIRES_AT>CURRENT_TIMESTAMP)" + (" FOR UPDATE" if query_one is not None else ""), {"digest": _token(raw)})) or None


def authenticate_gateway_credential(raw: str, profile_id: str, agent_id: str = "", *, query_one=None) -> Dict[str, Any]:
    credential = _credential(raw) if query_one is None else _credential(raw, query_one=query_one)
    if not credential:
        raise PermissionError("model gateway credential is invalid")
    try:
        scopes = json.loads(credential.get("scopes_json") or "[]")
    except (TypeError, ValueError):
        scopes = []
    if not isinstance(scopes, list) or "model.forward" not in scopes:
        raise PermissionError("model gateway credential is invalid")
    profiles = {str(item).split(":", 1)[1] for item in scopes if str(item).startswith("profile:")}
    agents = {str(item).split(":", 1)[1] for item in scopes if str(item).startswith("agent:")}
    if profiles and profile_id not in profiles:
        raise PermissionError("model gateway credential is invalid")
    if agents and (not agent_id or agent_id not in agents):
        raise PermissionError("model gateway credential is invalid")
    return {
        "credential_id": str(credential["credential_id"]),
        "actor_principal_id": str(credential["created_by"]),
        "scopes": scopes,
    }


def _authorize_forward(actor: str, gateway_token: str, profile_id: str, agent_id: str) -> str:
    if gateway_token:
        return str(authenticate_gateway_credential(gateway_token, profile_id, agent_id)["actor_principal_id"])
    access = identity_api.effective_access(actor, "model_gateway.forward")
    if access.get("decision") != "ALLOW":
        raise PermissionError("model gateway forwarding permission is required")
    return actor


def _forward_context(actor: str, gateway_token: str, profile_id: str, agent_id: str) -> Dict[str, str]:
    if gateway_token:
        credential = authenticate_gateway_credential(gateway_token, profile_id, agent_id)
        return {"actor": str(credential["actor_principal_id"]), "credential_id": str(credential["credential_id"])}
    return {"actor": _authorize_forward(actor, "", profile_id, agent_id), "credential_id": ""}


def _reserve_idempotency(actor: str, key: str, input_digest: str) -> None:
    if not key:
        return
    existing = _row(connection.execute_query_one(
        "SELECT REQUEST_ID,INPUT_DIGEST,STATUS FROM CX_MODEL_REQUESTS "
        "WHERE ACTOR_PRINCIPAL_ID=:actor AND IDEMPOTENCY_KEY=:key",
        {"actor": actor, "key": key[:160]},
    ))
    if not existing:
        return
    if str(existing.get("input_digest") or "") != input_digest:
        raise ModelUsageConflict("idempotency key was already used for a different request")
    raise ModelUsageConflict("request with this idempotency key already exists")


def _idempotent_replay(actor: str, key: str, input_digest: str, profile_id: str,
                       agent_id: str, context: Dict[str, str], gateway_token: str) -> Optional[Dict[str, Any]]:
    if not key:
        return None
    def replay(tx):
        # Credential revocation and response disclosure share the transaction.
        # A known key/digest never substitutes for the original resource scope.
        for principal in sorted({actor, *([agent_id] if agent_id else [])}):
            current_principal = _row(tx.query_one("SELECT STATUS FROM CX_PRINCIPALS WHERE PRINCIPAL_ID=:principal_id FOR UPDATE",
                                                  {"principal_id": principal}))
            if current_principal.get("status") != "ACTIVE":
                raise PermissionError("Original Gateway principal is no longer active")
        if gateway_token:
            current = authenticate_gateway_credential(gateway_token, profile_id, agent_id, query_one=tx.query_one)
            if current["actor_principal_id"] != actor or current["credential_id"] != context["credential_id"]:
                raise PermissionError("Original Gateway replay credential changed")
        existing = _row(tx.query_one(
            "SELECT REQUEST_ID,INPUT_DIGEST,STATUS,PROFILE_ID,AGENT_ID,CREDENTIAL_ID FROM CX_MODEL_REQUESTS "
            "WHERE ACTOR_PRINCIPAL_ID=:actor AND IDEMPOTENCY_KEY=:key FOR UPDATE",
            {"actor": actor, "key": key[:160]},
        ))
        if not existing:
            return None
        if (str(existing.get("profile_id") or "") != profile_id
                or str(existing.get("agent_id") or "") != str(agent_id or "")
                or str(existing.get("credential_id") or "") != context["credential_id"]):
            raise ModelUsageConflict("idempotency key belongs to a different authorization boundary")
        if str(existing.get("input_digest") or "") != input_digest:
            raise ModelUsageConflict("idempotency key was already used for a different request")
        if str(existing.get("status") or "").upper() != "SUCCEEDED":
            raise ModelUsageConflict("request with this idempotency key is still occupied")
        if not gateway_token:
            from .edition_features import MODEL_RUNTIME_CONTEXT_ENABLED
            if MODEL_RUNTIME_CONTEXT_ENABLED:
                binding = model_credentials.capture(actor, required_scope="model_gateway.forward", tx=tx)
                if binding is None:
                    raise PermissionError("An authenticated Session is required for replay")
            _authorize_forward(actor, "", profile_id, agent_id)
        profile = _row(tx.query_one("SELECT STATUS FROM CX_LLM_PROVIDER_PROFILES WHERE PROFILE_ID=:profile_id FOR UPDATE", {"profile_id": profile_id}))
        if profile.get("status") != "ACTIVE":
            raise PermissionError("Original Gateway Profile is no longer active")
        return model_governance_api.replay_snapshot(str(existing["request_id"]), transaction=tx)
    return connection.execute_transaction_callback(replay)


def _usage(result: Dict[str, Any]) -> Dict[str, Optional[int]]:
    return normalize_usage(result.get("usage") if isinstance(result, dict) else None)


def _price(provider: str, model: str, usage: Dict[str, Optional[int]]) -> Dict[str, Any]:
    row = _row(connection.execute_query_one("SELECT PRICE_ID,PRICING_VERSION,CURRENCY,INPUT_PER_MILLION,OUTPUT_PER_MILLION,CACHE_PER_MILLION,REASONING_PER_MILLION FROM CX_MODEL_PRICING WHERE PROVIDER_KEY=:provider AND MODEL_ID=:model AND STATUS='ACTIVE' AND EFFECTIVE_FROM<=CURRENT_TIMESTAMP AND (EFFECTIVE_TO IS NULL OR EFFECTIVE_TO>CURRENT_TIMESTAMP) ORDER BY EFFECTIVE_FROM DESC FETCH FIRST 1 ROWS ONLY", {"provider": provider[:128], "model": model[:256]}))
    if not row: return {"cost": None, "currency": "", "pricing_version": ""}
    if usage.get("cache_write_tokens"):
        # The existing pricing contract has no cache-write tariff. Preserve
        # those observed tokens and leave the price unknown instead of
        # assigning an unverified rate or implying the write was free.
        return {"cost": None, "currency": str(row.get("currency") or ""), "pricing_version": str(row.get("pricing_version") or "")}
    cost = Decimal("0")
    # Chat-completion detail counts are subsets of input/output totals.
    # A missing detail tariff keeps those tokens on the ordinary tariff.
    for total_field, detail_field, ordinary_rate, detail_rate in (
        ("prompt_tokens", "cached_tokens", "input_per_million", "cache_per_million"),
        ("completion_tokens", "reasoning_tokens", "output_per_million", "reasoning_per_million"),
    ):
        total_count = usage.get(total_field)
        if usage.get(detail_field) is None and row.get(detail_rate) is not None and row.get(detail_rate) != row.get(ordinary_rate):
            return {"cost": None, "currency": str(row.get("currency") or ""), "pricing_version": str(row.get("pricing_version") or "")}
        detail_count = usage.get(detail_field) or 0
        if total_count is None or detail_count < 0 or detail_count > total_count:
            return {"cost": None, "currency": str(row.get("currency") or ""), "pricing_version": str(row.get("pricing_version") or "")}
        split = detail_count if row.get(detail_rate) is not None else 0
        for count, rate in ((total_count - split, ordinary_rate), (split, detail_rate)):
            if count and row.get(rate) is None:
                return {"cost": None, "currency": str(row.get("currency") or ""), "pricing_version": str(row.get("pricing_version") or "")}
            if count:
                cost += Decimal(str(count)) * Decimal(str(row[rate])) / Decimal("1000000")
    return {"cost": str(cost.quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP)), "currency": str(row.get("currency") or ""), "pricing_version": str(row.get("pricing_version") or "")}


def _write_usage_atomic(request_id, actor, agent_id, provider, model, usage, provenance, started, status,
                        idempotency_key, *, field_provenance=None, priceable=True):
    counts = normalize_usage(usage)
    pricing = _price(provider, model, counts) if priceable else {"cost": None, "currency": "", "pricing_version": ""}
    complete_counts = all(counts.get(key) is not None for key in ("prompt_tokens", "completion_tokens", "total_tokens"))
    detail_provenance = ("DERIVED_TOTAL" if complete_counts and (field_provenance or {}).get("total_tokens") == "SUM_OF_REPORTED_INPUT_OUTPUT"
                         else "PROVIDER_REPORTED" if complete_counts
                         else "PARTIAL" if any(value is not None for value in counts.values()) else "INCOMPLETE")
    def write(tx):
        request = _row(tx.query_one("SELECT ACTOR_PRINCIPAL_ID,AGENT_ID FROM CX_MODEL_REQUESTS WHERE REQUEST_ID=:request_id FOR UPDATE", {"request_id": request_id}))
        if not request or request["actor_principal_id"] != actor or str(request.get("agent_id") or "") != str(agent_id or ""):
            raise PermissionError("Usage must belong to the exact authorized model request")
        existing = _row(tx.query_one("SELECT u.*,d.CACHE_WRITE_TOKENS,d.USAGE_PROVENANCE AS DETAIL_PROVENANCE FROM CX_MODEL_USAGE u "
                                     "LEFT JOIN CX_MODEL_USAGE_DETAILS d ON d.USAGE_ID=u.USAGE_ID WHERE u.REQUEST_ID=:request_id", {"request_id": request_id}))
        if existing:
            observed = {key: int(existing[key]) if existing.get(key) is not None else None for key in counts}
            if (observed != counts or existing.get("provider_key") != provider or existing.get("model_id") != model
                    or existing.get("status") != status or existing.get("usage_provenance") != provenance
                    or existing.get("detail_provenance") != detail_provenance):
                raise ModelUsageConflict("Model request already has a different settled usage observation")
            return {"usage_id": existing["usage_id"], "request_id": request_id, **observed,
                    "usage_provenance": existing["usage_provenance"], "detail_provenance": detail_provenance,
                    "cost": str(existing["cost"]) if existing.get("cost") is not None else None,
                    "currency": existing.get("currency") or "", "pricing_version": existing.get("pricing_version") or ""}
        usage_id = _id("USG")
        tx.execute("INSERT INTO CX_MODEL_USAGE(USAGE_ID,REQUEST_ID,ACTOR_PRINCIPAL_ID,AGENT_ID,PROVIDER_KEY,MODEL_ID,PROMPT_TOKENS,COMPLETION_TOKENS,CACHED_TOKENS,REASONING_TOKENS,TOTAL_TOKENS,USAGE_PROVENANCE,COST,CURRENCY,PRICING_VERSION,STATUS,LATENCY_MS,IDEMPOTENCY_KEY) VALUES(:usage_id,:request_id,:actor,:agent,:provider,:model,:prompt,:completion,:cached,:reasoning,:total,:provenance,:cost,:currency,:price,:status,:latency,:idem_key)",
                   {"usage_id": usage_id, "request_id": request_id, "actor": actor, "agent": agent_id or None, "provider": provider,
                    "model": model, "prompt": counts["prompt_tokens"], "completion": counts["completion_tokens"], "cached": counts["cached_tokens"],
                    "reasoning": counts["reasoning_tokens"], "total": counts["total_tokens"], "provenance": provenance,
                    "cost": pricing["cost"], "currency": pricing["currency"], "price": pricing["pricing_version"], "status": status,
                    "latency": int(max(0, (time.monotonic() - started) * 1000)), "idem_key": idempotency_key[:160] or None})
        tx.execute("INSERT INTO CX_MODEL_USAGE_DETAILS(USAGE_ID,CACHE_WRITE_TOKENS,USAGE_PROVENANCE) VALUES(:usage_id,:cache_write,:provenance)",
                   {"usage_id": usage_id, "cache_write": counts["cache_write_tokens"], "provenance": detail_provenance})
        model_governance_api.settle_quota(request_id, counts["total_tokens"], pricing["cost"], pricing["currency"],
                                         incomplete=not complete_counts, transaction=tx)
        return {"usage_id": usage_id, "request_id": request_id, **counts, "usage_provenance": provenance,
                "detail_provenance": detail_provenance, "cost": pricing["cost"], "currency": pricing["currency"], "pricing_version": pricing["pricing_version"]}
    return connection.execute_transaction_callback(write)


def _write_usage(request_id: str, actor: str, agent_id: str, provider: str, model: str, usage: Dict[str, Optional[int]], provenance: str, started: float, status: str, idempotency_key: str = "", *, field_provenance=None, priceable=True) -> Dict[str, Any]:
    from .edition_features import MODEL_RUNTIME_CONTEXT_ENABLED
    if MODEL_RUNTIME_CONTEXT_ENABLED:
        return _write_usage_atomic(request_id, actor, agent_id, provider, model, usage, provenance, started, status,
                                   idempotency_key, field_provenance=field_provenance, priceable=priceable)
    total = usage.get("total_tokens")
    if total is None and usage.get("prompt_tokens") is not None and usage.get("completion_tokens") is not None:
        total = int(usage["prompt_tokens"] or 0) + int(usage["completion_tokens"] or 0)
        usage["total_tokens"] = total
    pricing = _price(provider, model, usage)
    usage_id = _id("USG")
    connection.execute("INSERT INTO CX_MODEL_USAGE(USAGE_ID,REQUEST_ID,ACTOR_PRINCIPAL_ID,AGENT_ID,PROVIDER_KEY,MODEL_ID,PROMPT_TOKENS,COMPLETION_TOKENS,CACHED_TOKENS,REASONING_TOKENS,TOTAL_TOKENS,USAGE_PROVENANCE,COST,CURRENCY,PRICING_VERSION,STATUS,LATENCY_MS,IDEMPOTENCY_KEY) VALUES(:id,:request,:actor,:agent,:provider,:model,:prompt,:completion,:cached,:reasoning,:total,:provenance,:cost,:currency,:price,:status,:latency,:key)", {"id": usage_id, "request": request_id, "actor": actor, "agent": agent_id or None, "provider": provider, "model": model, "prompt": usage.get("prompt_tokens"), "completion": usage.get("completion_tokens"), "cached": usage.get("cached_tokens"), "reasoning": usage.get("reasoning_tokens"), "total": usage.get("total_tokens"), "provenance": provenance, "cost": pricing["cost"], "currency": pricing["currency"], "price": pricing["pricing_version"], "status": status, "latency": int(max(0, (time.monotonic()-started)*1000)), "key": idempotency_key[:160] or None})
    model_governance_api.settle_quota(request_id, total, pricing["cost"], pricing["currency"], incomplete=provenance == "INCOMPLETE")
    return {"usage_id": usage_id, "request_id": request_id, **usage, "usage_provenance": provenance, "cost": pricing["cost"], "currency": pricing["currency"], "pricing_version": pricing["pricing_version"]}


def _gateway_send(actor, profile, messages, request_id, context, gateway_token, agent_id, *, stream=False):
    """Use the common transport, retaining the original Gateway credential."""
    profile_id = str(profile["profile_id"])
    binding = None if gateway_token else model_credentials.capture(actor, required_scope="model_gateway.forward")
    def reauthorize(tx, admission):
        if gateway_token:
            credential = authenticate_gateway_credential(gateway_token, profile_id, agent_id, query_one=tx.query_one)
            current = {"actor": str(credential["actor_principal_id"]), "credential_id": str(credential["credential_id"])}
        else:
            current = _forward_context(actor, "", profile_id, agent_id)
        if current != context:
            raise PermissionError("Original Gateway authorization changed while queued")
        if agent_id:
            agent = tx.query_one("SELECT STATUS FROM CX_PRINCIPALS WHERE PRINCIPAL_ID=:agent_id", {"agent_id": agent_id})
            if not agent or agent["status"] != "ACTIVE":
                raise PermissionError("Original Agent is no longer active")
    if gateway_token:
        authorization = model_dispatch.authenticated_context(actor, "GATEWAY", request_id, request_id,
            credential_digest=hashlib.sha256(gateway_token.encode()).hexdigest(), reauthorize=reauthorize,
            worker_key="gateway:" + request_id, lock_principals=(agent_id,) if agent_id else ())
    else:
        authorization = model_credentials.dispatch_context(binding, "GATEWAY", request_id, request_id,
            reauthorize=reauthorize, worker_key="gateway:" + request_id,
            lock_principals=(agent_id,) if agent_id else ())
    with authorization:
        return (native_runtime._stream_llm(profile, messages, lambda piece: None) if stream
                else native_runtime._call_llm(profile, messages))


def _failed_usage(request_id, actor, agent_id, profile, started, key, error, *, completed_result=None):
    from .edition_features import MODEL_RUNTIME_CONTEXT_ENABLED
    if not MODEL_RUNTIME_CONTEXT_ENABLED:
        model_governance_api.settle_quota(request_id, None, None, "", incomplete=True)
        return
    if completed_result is None and getattr(error, "model_not_dispatched", False):
        model_governance_api.release_quota(request_id)
        return
    observation = completed_result if completed_result is not None else (error.observation if isinstance(error, ModelResultError) else getattr(error, "model_observation", {}))
    complete = completed_result is not None or (error.request_complete if isinstance(error, ModelResultError) else observation.get("request_complete", False))
    _write_usage(request_id, actor, agent_id, str(profile.get("profile_key") or profile["profile_id"]),
                 str(observation.get("model") or profile.get("model_id") or ""), observation.get("usage") or {},
                 "PROVIDER_REPORTED" if observation.get("usage_observation") == "PROVIDER_REPORTED" else "INCOMPLETE",
                 started, "FAILED" if complete else "INCOMPLETE", key,
                 field_provenance=observation.get("usage_field_provenance"),
                 priceable=complete and getattr(error, "code", "") != "MODEL_MISMATCH")


def _forward_failure(request_id, actor, agent_id, profile, started, key, error, *, parsed=None,
                     settled=False, streaming=False):
    """Preserve measured facts even when accounting itself is unavailable.

    A failed atomic settlement remains unresolved; do not release its quota,
    retry generation, disclose the answer, or expose storage/provider errors.
    Request-state persistence is attempted independently of the failed ledger.
    """
    observation = parsed if parsed is not None else (
        error.observation if isinstance(error, ModelResultError) else getattr(error, "model_observation", {}) or {})
    complete = parsed is not None or (error.request_complete if isinstance(error, ModelResultError)
                                    else bool(observation.get("request_complete", False)))
    no_send = bool(getattr(error, "model_not_dispatched", False))
    ledger_failed = bool(getattr(error, "model_ledger_failed", False))
    if not settled:
        try:
            _failed_usage(request_id, actor, agent_id, profile, started, key, error, completed_result=parsed)
        except Exception:
            ledger_failed = True
    status = "FAILED" if complete or no_send else "INCOMPLETE"
    category = ("OBSERVATION_UNAVAILABLE" if ledger_failed else error.code if isinstance(error, ModelResultError)
                else "FINALIZATION_FAILED" if parsed is not None else "NOT_DISPATCHED" if no_send
                else "MODEL_RESULT_REJECTED" if complete else "GOVERNED_REQUEST_FAILED"
                if isinstance(error, (model_governance_api.ModelGovernanceError, ModelUsageError))
                else "STREAM_INTERRUPTED" if streaming else "PROVIDER_UNAVAILABLE")
    failure = ModelUsageError("model provider result rejected: " + error.code if isinstance(error, ModelResultError)
                              else "model provider streaming request failed" if streaming
                              else "model provider request failed")
    failure.model_ledger_failed = ledger_failed
    failure.model_not_dispatched = no_send
    failure.model_observation = {
        "model": str(observation.get("model") or profile.get("model_id") or "")[:256],
        "request_complete": complete,
        "usage": normalize_usage(observation.get("usage")),
        "usage_observation": "PROVIDER_REPORTED" if observation.get("usage_observation") == "PROVIDER_REPORTED" else "INCOMPLETE",
        "usage_field_provenance": {"total_tokens": "SUM_OF_REPORTED_INPUT_OUTPUT"}
            if (observation.get("usage_field_provenance") or {}).get("total_tokens") == "SUM_OF_REPORTED_INPUT_OUTPUT" else {},
    }
    try:
        connection.execute("UPDATE CX_MODEL_REQUESTS SET STATUS=:status,ERROR_CATEGORY=:error,COMPLETED_AT=CURRENT_TIMESTAMP "
                           "WHERE REQUEST_ID=:id AND STATUS<>'SUCCEEDED'",
                           {"status": status, "error": category, "id": request_id})
    except Exception:
        # A complete storage outage cannot be recorded in that same store.
        # Keep the occupied request and expose only a safe recovery flag.
        failure.model_request_state_unavailable = True
    return failure


def forward(actor: str, provider_profile_id: str, messages: List[Dict[str, Any]], *, agent_id: str = "", stream: bool = False, idempotency_key: str = "", gateway_token: str = "", correlation_id: str = "") -> Dict[str, Any]:
    if stream:
        raise ModelUsageError("streaming forwarding requires stream_forward")
    context = _forward_context(actor, gateway_token, provider_profile_id, agent_id); actor = context["actor"]
    if not isinstance(messages, list) or not messages or len(messages) > 100:
        raise ModelUsageError("messages must contain between 1 and 100 items")
    profile = _row(connection.execute_query_one("SELECT PROFILE_ID,VERSION,PROFILE_KEY,PROVIDER_URL,MODEL_ID,STATUS,API_KEY_CIPHER FROM CX_LLM_PROVIDER_PROFILES WHERE PROFILE_ID=:id AND STATUS='ACTIVE'", {"id": provider_profile_id}))
    if not profile: raise ModelUsageError("LLM provider profile is unavailable")
    request_id = _id("LMR"); started = time.monotonic(); input_digest = _digest(messages)
    replay = _idempotent_replay(actor, idempotency_key, input_digest, provider_profile_id, agent_id, context, gateway_token)
    if replay is not None:
        return replay
    _reserve_idempotency(actor, idempotency_key, input_digest)
    connection.execute("INSERT INTO CX_MODEL_REQUESTS(REQUEST_ID,ACTOR_PRINCIPAL_ID,AGENT_ID,PROFILE_ID,MODEL_ID,STATUS,IDEMPOTENCY_KEY,INPUT_DIGEST,CORRELATION_ID,CREDENTIAL_ID) VALUES(:id,:actor,:agent,:profile,:model,'AUTHORIZED',:key,:digest,:correlation,:credential)", {"id": request_id, "actor": actor, "agent": agent_id or None, "profile": provider_profile_id, "model": profile.get("model_id"), "key": idempotency_key[:160] or request_id, "digest": input_digest, "correlation": correlation_id[:128] or request_id, "credential": context["credential_id"] or None})
    try:
        quota = model_governance_api.reserve_quota(request_id, actor, context["credential_id"], agent_id, provider_profile_id, str(profile.get("model_id") or ""))
    except model_governance_api.QuotaExceeded:
        connection.execute("UPDATE CX_MODEL_REQUESTS SET STATUS='QUOTA_REJECTED',ERROR_CATEGORY='QUOTA_EXCEEDED',COMPLETED_AT=CURRENT_TIMESTAMP WHERE REQUEST_ID=:id", {"id": request_id})
        raise
    parsed, settled = None, False
    try:
        parsed = _gateway_send(actor, profile, messages, request_id, context, gateway_token, agent_id)
        usage = parsed["usage"]
        record = _write_usage(request_id, actor, agent_id, str(profile.get("profile_key") or provider_profile_id), parsed["model"], usage, "PROVIDER_REPORTED" if parsed["usage_observation"] == "PROVIDER_REPORTED" else "INCOMPLETE", started, "SUCCEEDED", idempotency_key, field_provenance=parsed.get("usage_field_provenance"))
        settled = True
        response_payload = {"request_id": request_id, "model": parsed["model"],
                            "provider_profile_id": provider_profile_id, "profile_version": profile.get("version"),
                            "runtime_request_id": parsed.get("request_id"),
                            "choices": [{"index": 0, "message": {"role": "assistant", "content": parsed["content"]},
                                         "finish_reason": parsed["finish_reason"]}],
                            "usage": record, "usage_observation": parsed["usage_observation"],
                            "usage_field_provenance": parsed["usage_field_provenance"],
                            "quota_warnings": quota["warnings"], "correlation_id": correlation_id[:128] or request_id}
        model_governance_api.finalize_replayable_success(request_id, response_payload)
        return response_payload
    except Exception as exc:
        raise _forward_failure(request_id, actor, agent_id, profile, started, idempotency_key, exc,
                               parsed=parsed, settled=settled) from exc


def stream_forward(actor: str, provider_profile_id: str, messages: List[Dict[str, Any]], *, agent_id: str = "", idempotency_key: str = "", gateway_token: str = "", correlation_id: str = "") -> Iterable[bytes]:
    """Validate a bounded complete stream before disclosing its safe content.

    The Gateway, like native output, buffers for cross-chunk content inspection.
    Hidden reasoning and malformed/partial events are never forwarded as text.
    """
    context = _forward_context(actor, gateway_token, provider_profile_id, agent_id); actor = context["actor"]
    if not isinstance(messages, list) or not messages or len(messages) > 100:
        raise ModelUsageError("messages must contain between 1 and 100 items")
    profile = _row(connection.execute_query_one("SELECT PROFILE_ID,VERSION,PROFILE_KEY,PROVIDER_URL,MODEL_ID,STATUS,API_KEY_CIPHER FROM CX_LLM_PROVIDER_PROFILES WHERE PROFILE_ID=:id AND STATUS='ACTIVE'", {"id": provider_profile_id}))
    if not profile: raise ModelUsageError("LLM provider profile is unavailable")
    request_id, started, input_digest = _id("LMR"), time.monotonic(), _digest(messages)
    _reserve_idempotency(actor, idempotency_key, input_digest)
    connection.execute("INSERT INTO CX_MODEL_REQUESTS(REQUEST_ID,ACTOR_PRINCIPAL_ID,AGENT_ID,PROFILE_ID,MODEL_ID,STATUS,IDEMPOTENCY_KEY,INPUT_DIGEST,CORRELATION_ID,CREDENTIAL_ID) VALUES(:id,:actor,:agent,:profile,:model,'AUTHORIZED',:key,:digest,:correlation,:credential)", {"id": request_id, "actor": actor, "agent": agent_id or None, "profile": provider_profile_id, "model": profile.get("model_id"), "key": idempotency_key[:160] or request_id, "digest": input_digest, "correlation": correlation_id[:128] or request_id, "credential": context["credential_id"] or None})
    try:
        model_governance_api.reserve_quota(request_id, actor, context["credential_id"], agent_id, provider_profile_id, str(profile.get("model_id") or ""))
    except model_governance_api.QuotaExceeded:
        connection.execute("UPDATE CX_MODEL_REQUESTS SET STATUS='QUOTA_REJECTED',ERROR_CATEGORY='QUOTA_EXCEEDED',COMPLETED_AT=CURRENT_TIMESTAMP WHERE REQUEST_ID=:id", {"id": request_id})
        raise
    parsed, settled = None, False
    try:
        parsed = _gateway_send(actor, profile, messages, request_id, context, gateway_token, agent_id, stream=True)
        usage = parsed["usage"]
        _write_usage(request_id, actor, agent_id, str(profile.get("profile_key") or provider_profile_id), parsed["model"], usage, "PROVIDER_REPORTED" if parsed["usage_observation"] == "PROVIDER_REPORTED" else "INCOMPLETE", started, "SUCCEEDED", idempotency_key, field_provenance=parsed.get("usage_field_provenance"))
        settled = True
        connection.execute("UPDATE CX_MODEL_REQUESTS SET STATUS='SUCCEEDED',COMPLETED_AT=CURRENT_TIMESTAMP WHERE REQUEST_ID=:id", {"id": request_id})
        # Emit only the validated contract, not arbitrary provider properties.
        for event in ({"model": parsed["model"], "choices": [{"index": 0, "delta": {"content": parsed["content"]}, "finish_reason": None}]},
                      {"model": parsed["model"], "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}]},
                      {"model": parsed["model"], "choices": [], "usage": usage}):
            event.update(provider_profile_id=provider_profile_id, profile_version=profile.get("version"))
            yield ("data: " + json.dumps(event, ensure_ascii=False) + "\n\n").encode("utf-8")
        yield b"data: [DONE]\n\n"
    except Exception as exc:
        raise _forward_failure(request_id, actor, agent_id, profile, started, idempotency_key, exc,
                               parsed=parsed, settled=settled, streaming=True) from exc


def usage_summary(actor: str, limit: int = 30, resource_scope: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    _scope(actor); limit = max(1, min(int(limit or 30), 100))
    visibility, params = _usage_scope(actor, resource_scope=resource_scope)
    rows = connection.execute_query(
        "SELECT PROVIDER_KEY,MODEL_ID,USAGE_PROVENANCE,COUNT(*) AS REQUESTS,"
        "CASE WHEN COUNT(TOTAL_TOKENS)=COUNT(*) THEN SUM(TOTAL_TOKENS) ELSE NULL END AS TOTAL_TOKENS,"
        "CASE WHEN COUNT(COST)=COUNT(*) THEN SUM(COST) ELSE NULL END AS COST,CURRENCY,"
        "MAX(CREATED_AT) AS LAST_SEEN FROM CX_MODEL_USAGE u WHERE " + visibility +
        " GROUP BY PROVIDER_KEY,MODEL_ID,USAGE_PROVENANCE,CURRENCY ORDER BY LAST_SEEN DESC FETCH FIRST 100 ROWS ONLY", params)
    external = model_governance_api.external_coverage(actor, resource_scope)
    observed_requests = sum(int(_row(row).get("requests") or 0) for row in rows)
    return {"items": [{str(k).lower(): v for k, v in dict(row).items()} for row in rows[:limit]], "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "scope": "authorized", "coverage": {"gateway_observed_requests": observed_requests, **external, "unknown_direct_activity": True}}


_ACTIVITY_ACTIONS = {
    "knowledge": ("knowledge.read", "audit.read", "security.read"),
    "compliance": ("audit.read", "security.read"),
    "graph_runs": ("graphs.read",),
}


def _activity_allowed(actor, section):
    return all(identity_api.effective_access(actor, action).get("decision") == "ALLOW"
               for action in _ACTIVITY_ACTIONS[section])


def _activity(actor, definition, section, *, page_size=None, cursor=""):
    """Read Agent-originated records only, with identical count and detail predicates."""
    from . import cursor_pagination, monitor_api
    scope = definition.get("scope") or {}
    visibility, params = monitor_api._overview_agent_scope(actor, "a", scope)
    if section == "graph_runs":
        source, owner, key = "GRAPH_RUNS", "ACTOR_ID", "RUN_ID"
        columns = "e.STATUS AS OUTCOME"
        condition = "1=1"
    else:
        source, owner, key = "CX_SECURITY_EVENTS", "PRINCIPAL_ID", "EVENT_ID"
        columns = "e.ACTION_NAME, e.OUTCOME"
        condition = ("e.ACTION_NAME='CONTEXT_RETRIEVAL_OBSERVED' AND e.RESOURCE_TYPE='CONTEXT_ASSEMBLY'"
                     if section == "knowledge" else "e.OUTCOME IN ('DENY','DENIED')")
    where = (f" FROM {source} e JOIN AGENT_REGISTRY a ON a.AGENT_ID=e.{owner}"
             " WHERE e.CREATED_AT >= CURRENT_TIMESTAMP - INTERVAL '1' DAY"
             f" AND ({condition}) AND ({visibility or '1=0'})")
    if page_size is None:
        return int(_row(connection.execute_query_one("SELECT COUNT(*) AS CNT" + where, params))["cnt"])
    filters = {"section": section, "scope": scope, "definition": definition["definition_id"],
               "version": definition["version"]}
    context = cursor_pagination.resolve(actor, "wallboard", filters, "record_id:asc", page_size, cursor)
    context.update(principal_id=actor, resource_key="wallboard", sort_key="record_id:asc")
    params = {**params, "lim": context["page_size"] + 1}
    if context["position"]:
        where += f" AND e.{key}>:after"
        params["after"] = context["position"]["record_id"]
    rows = connection.execute_query(
        f"SELECT e.{key} AS RECORD_ID,a.AGENT_ID,e.CREATED_AT,{columns}" + where
        + f" ORDER BY e.{key} FETCH FIRST :lim ROWS ONLY", params)
    return cursor_pagination.page([_row(row) for row in rows], context,
                                  lambda row: {"record_id": str(row["record_id"])})


def _wallboard_trend(records, today):
    """Report the coverage of bounded data, keeping incomplete prices unknown."""
    from datetime import date, datetime, timedelta
    from decimal import Decimal, InvalidOperation
    buckets = {today - timedelta(days=i): dict(tokens=0, requests=0, observed=0,
               cost=Decimal(0), currency=None, unpriced=0) for i in range(13, -1, -1)}
    incomplete = False
    for item in records:
        row = _row(item)
        created = row.get('created_at')
        try:
            day = (created.date() if isinstance(created, datetime) else created
                   if isinstance(created, date) else datetime.fromisoformat(str(created).replace('Z', '+00:00')).date())
        except (ValueError, TypeError):
            incomplete = True
            continue
        bucket = buckets.get(day)
        if bucket is None:
            continue
        bucket['requests'] += 1
        bucket['observed'] += int(str(row.get('usage_provenance') or '').upper() == 'PROVIDER_REPORTED')
        tokens = row.get('total_tokens')
        if tokens is None:
            bucket['tokens'] = None
        elif bucket['tokens'] is not None:
            bucket['tokens'] += int(tokens)
        currency = str(row.get('currency') or '').strip().upper()
        try:
            price = Decimal(str(row.get('cost')))
            if not currency or not price.is_finite():
                raise ValueError()
        except (InvalidOperation, ValueError):
            bucket['unpriced'] += 1
            continue
        if bucket['currency'] is None:
            bucket['currency'] = currency
        elif bucket['currency'] != currency:
            bucket['currency'] = 'MIXED'
        bucket['cost'] += price
    result = []
    for day, values in buckets.items():
        known = values['requests'] and not values['unpriced'] and values['currency'] != 'MIXED'
        values['cost'] = float(values['cost']) if known else None
        result.append(dict(day=day.isoformat(), **values))
    return result, incomplete


def _bounded_trend(rows, today):
    trend, malformed = _wallboard_trend(rows[:2000], today)
    truncated = len(rows) > 2000
    return trend, dict(status="PARTIAL" if truncated or malformed else "CURRENT",
                       truncated=truncated, row_limit=2000, malformed=malformed)


def wallboard(actor: str, definition_id: str = "") -> Dict[str, Any]:
    access = identity_api.effective_access(actor, "wallboard.read")
    if access.get("decision") != "ALLOW": raise PermissionError("wallboard permission is required")
    definition = model_governance_api.resolve_wallboard_definition(actor, definition_id)
    widgets = list(definition["config"]["widgets"])
    scope = definition["scope"]
    payload = dict(definition_id=definition["definition_id"], definition_version=definition["version"],
                   definition_name=definition["display_name"], widgets=widgets,
                   refresh_seconds=definition["config"]["refresh_seconds"],
                   generated_at=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                   freshness="CURRENT", scope="authorized", partial=False, sources={})

    def unavailable(source, code):
        payload.update(partial=True, freshness="DEGRADED")
        payload["sources"][source] = dict(status="UNAVAILABLE", error_code=code)

    metered = {"model_usage", "coverage", "usage_trend", "budget_risk"}
    if metered.intersection(widgets):
        if identity_api.effective_access(actor, "model_usage.read").get("decision") != "ALLOW":
            widgets[:] = [w for w in widgets if w not in metered]
    if {"model_usage", "coverage"}.intersection(widgets):
        try:
            usage = usage_summary(actor, 10, scope)
            payload.update(model_usage=usage["items"], coverage=usage["coverage"])
            payload["sources"]["model_usage"] = dict(status="CURRENT", error_code=None)
        except Exception:
            unavailable("model_usage", "MODEL_USAGE_UNAVAILABLE")
    if "usage_trend" in widgets:
        from datetime import date, timedelta
        try:
            visibility, params = _usage_scope(actor, resource_scope=scope)
            today = date.today()
            rows = connection.execute_query(
                "SELECT CREATED_AT,TOTAL_TOKENS,COST,CURRENCY,USAGE_PROVENANCE FROM CX_MODEL_USAGE "
                "u WHERE (" + visibility + ") AND u.CREATED_AT >= :trend_since "
                "ORDER BY CREATED_AT DESC FETCH FIRST 2001 ROWS ONLY",
                dict(params, trend_since=today - timedelta(days=13)))
            trend, source = _bounded_trend(rows, today)
            payload["usage_trend"] = trend
            payload["sources"]["usage_trend"] = source
            if source["status"] == "PARTIAL":
                payload.update(partial=True, freshness="DEGRADED")
        except Exception:
            unavailable("usage_trend", "TREND_UNAVAILABLE")
    if "budget_risk" in widgets:
        try:
            visibility, params = _usage_scope(actor, "r", scope)
            budget = _row(connection.execute_query_one(
                "SELECT COUNT(*) AS POLICIES,COALESCE(SUM(CASE WHEN q.WARNING IS NOT NULL THEN 1 ELSE 0 END),0) AS WARNINGS,"
                "COALESCE(SUM(CASE WHEN r.STATUS='QUOTA_REJECTED' THEN 1 ELSE 0 END),0) AS REJECTIONS "
                "FROM CX_MODEL_QUOTA_RESERVATIONS q JOIN CX_MODEL_REQUESTS r ON r.REQUEST_ID=q.REQUEST_ID WHERE "
                + visibility, params))
            payload["budget"] = {key: int(budget[key]) if budget.get(key) is not None else None
                                 for key in ("policies", "warnings", "rejections")}
        except Exception:
            unavailable("budget", "BUDGET_UNAVAILABLE")
    if {"runtime", "agent_overview"}.intersection(widgets):
        from . import monitor_api
        try:
            runtime = monitor_api.get_system_overview(actor, scope)
            agents = _row(runtime["agents"])
            if "agent_overview" in widgets:
                if "platform_total" not in agents:
                    visibility, params = monitor_api._overview_agent_scope(actor, "n", scope)
                    native = _row(connection.execute_query_one(
                        "SELECT COUNT(*) AS TOTAL, SUM(CASE WHEN n.STATUS='ACTIVE' THEN 1 ELSE 0 END) AS ACTIVE "
                        "FROM CX_NATIVE_AGENTS n WHERE " + visibility, params))
                    agents.update(platform_total=native["total"], platform_active=native.get("active") or 0)
                payload["agents"] = {key: agents.get(key) for key in ("total", "online", "busy")}
                payload["agents"].update(native_total=agents["platform_total"], native_active=agents.get("platform_active"))
            payload["runtime"] = {k:v for k,v in runtime.items() if k != "agents" or "agent_overview" in widgets}
            payload["sources"]["runtime"] = dict(status="CURRENT", error_code=None)
        except Exception:
            unavailable("runtime", "RUNTIME_OVERVIEW_UNAVAILABLE")
            payload["agents"] = dict.fromkeys(("total","online","busy","native_total","native_active"))
            payload["runtime"] = dict(sessions=dict(active=None), tasks=dict(running_plans=None,running_loops=None),
                                      stalled_count=None)
    payload["population"] = {"backend": getattr(connection, "DATABASE_DIALECT", None),
                             **{k: v for k, v in definition["scope"].items()
                                if k in ("organization_id", "security_domain_id")}}
    for section in _ACTIVITY_ACTIONS:
        if section not in payload["widgets"] or not _activity_allowed(actor, section):
            continue
        try:
            payload[section] = {"count": _activity(actor, definition, section), "hours": 24}
        except Exception:
            payload[section] = {"count": None, "hours": 24}
            payload["partial"] = True
            payload["freshness"] = "DEGRADED"
    return model_governance_api.filter_wallboard_projection(payload, definition)


def wallboard_drilldown(actor: str, section: str, *, definition_id: str = "",
                       page_size: int = 20, cursor: str = "") -> Dict[str, Any]:
    """Read a bounded drill-down using the published wallboard's exact scope.

    A wallboard grant alone only permits aggregate metrics. Row-level detail
    also requires the corresponding product permission, and each query applies
    the wallboard's organization/security-domain scope server-side.
    """
    if identity_api.effective_access(actor, "wallboard.read").get("decision") != "ALLOW":
        raise PermissionError("wallboard permission is required")
    section = str(section or "").strip().lower()
    definition = model_governance_api.resolve_wallboard_definition(actor, definition_id)
    scope = definition.get("scope") or {}
    if section in _ACTIVITY_ACTIONS:
        if section not in definition["config"]["widgets"] or not _activity_allowed(actor, section):
            raise PermissionError("activity outside the published wallboard or current permissions")
        return {"section": section, "definition_id": definition["definition_id"],
                "definition_version": definition["version"], "scope": "authorized",
                **_activity(actor, definition, section, page_size=page_size, cursor=cursor)}
    required = {
        "agents": "agents.read",
        "tasks": "tasks.read",
        "model_usage": "model_usage.read",
    }.get(section)
    if not required:
        raise ValueError("wallboard drill-down section is unsupported")
    widget = {"agents": "agent_overview", "tasks": "runtime", "model_usage": "model_usage"}[section]
    if widget not in definition["config"]["widgets"]:
        raise PermissionError("detail is outside the published wallboard")
    if identity_api.effective_access(actor, required).get("decision") != "ALLOW":
        raise PermissionError(f"{required} permission is required for row-level drill-down")
    if section == "agents":
        from . import monitor_api
        result = monitor_api.get_agent_health_cursor(
            actor, page_size=page_size, cursor=cursor, resource_scope=scope,
        )
    elif section == "tasks":
        from . import task_plan_api
        result = task_plan_api.list_plans_cursor(
            actor, page_size=page_size, cursor=cursor, resource_scope=scope,
        )
    else:
        result = usage_summary(actor, limit=min(max(int(page_size or 20), 1), 100), resource_scope=scope)
    return {
        "section": section,
        "definition_id": definition["definition_id"],
        "definition_version": definition["version"],
        "scope": "authorized",
        **result,
    }
