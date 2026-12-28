"""One knowledge-first answer pipeline for both Portal response transports."""
from __future__ import annotations

import json
import os
import re
from typing import Any
from . import connection, content_security, identity_api, knowledge_grounding, native_runtime, answer_planning
from . import model_credentials
from .agent_extension_contracts import digest, identifier, row

MAX_CHAT_BYTES = 64 * 1024


class ExpertUnavailable(PermissionError):
    """The selected direction is no longer usable in this conversation."""


_DIRECTIONS = {
    "general": "",
    "writing-v1": "Draft for the intended reader. Preserve names, dates and figures. Flag facts to verify. Only draft, never send.",
    "analysis-v1": "Check periods, units and sources. Show baseline, differences and rates when supported. Avoid division by zero and unsupported causality.",
    "office-v1": "Organize decisions, tasks, owners, deadlines and open questions. Distinguish proposals from commitments. Never imply actions were taken.",
}


def expert_key(metadata):
    if metadata is None or metadata == "":
        return "general"
    if isinstance(metadata, str):
        try:
            metadata = json.loads(metadata)
        except ValueError as exc:
            raise ExpertUnavailable() from exc
    if not isinstance(metadata, dict):
        raise ExpertUnavailable()
    return metadata.get("portal_expert", "general")


def resolve_expert(actor, key, *, historical=False, transaction=None):
    """Resolve only server-owned guidance. Superseded versions are for existing chats."""
    if not isinstance(key, str) or not key or len(key) > 128:
        raise ExpertUnavailable()
    if key in _DIRECTIONS:
        return {"key": key, "guidance": _DIRECTIONS[key]}
    from . import native_agent_api
    try:
        identity_api._require(actor, "agents.read")
    except PermissionError as exc:
        raise ExpertUnavailable() from exc
    query = transaction.query_one if transaction is not None else connection.execute_query_one
    # Only an owner-bound workspace may resume a pre-split business direction.
    kinds = "IN ('EXPERT','BUSINESS')" if historical else "='EXPERT'"
    version = row(query(
        "SELECT v.DISPLAY_NAME,v.VERSION_NO,v.CONTENT_JSON,v.STATUS FROM CX_AGENT_TEMPLATE_VERSIONS v "
        "JOIN CX_AGENT_TEMPLATES t ON t.TEMPLATE_ID=v.TEMPLATE_ID "
        f"WHERE v.TEMPLATE_VERSION_ID=:vid AND t.TEMPLATE_KIND {kinds} AND t.STATUS='PUBLISHED'",
        {"vid": key}))
    if version.get("status") != "PUBLISHED" and not (historical and version.get("status") == "SUPERSEDED"):
        raise ExpertUnavailable()
    content = native_agent_api._parse(version["content_json"], {})
    if not isinstance(content, dict):
        raise ExpertUnavailable()
    guidance = {lang: content.get("guidance_" + lang) or content.get("summary_" + lang)
                for lang in ("zh", "en")}
    if not any(guidance.values()):
        raise ExpertUnavailable()
    return {"key": key, "name": version["display_name"], "version": int(version["version_no"]),
            "guidance": guidance}


def workspace_expert(session, transaction=None):
    wid = session.get("workspace_id")
    if not wid:
        return resolve_expert("", "general")
    query = transaction.query_one if transaction is not None else connection.execute_query_one
    ws = row(query("SELECT METADATA FROM WORKSPACES WHERE WORKSPACE_ID=:wid AND OWNER_USER_ID=:v_owner "
                   "AND WORKSPACE_TYPE='CONVERSATION' AND STATUS='ACTIVE'",
                   {"wid": wid, "v_owner": session["user_id"]}))
    if not ws:
        raise ExpertUnavailable()
    return resolve_expert(session.get("principal_id"), expert_key(ws.get("metadata")),
                          historical=True, transaction=transaction)


def _recheck_profile(tx, profile):
    current = row(tx.query_one('SELECT PROFILE_ID,VERSION,PROVIDER_URL,MODEL_ID,API_KEY_CIPHER,STATUS '
        'FROM CX_LLM_PROVIDER_PROFILES WHERE PROFILE_ID=:profile', {'profile': profile.get('profile_id')}))
    keys = ('profile_id', 'provider_url', 'model_id', 'api_key_cipher')
    if (current.get('status') != 'ACTIVE' or int(current.get('version') or 0) != int(profile.get('version') or 0)
            or any((current.get(key) or '') != (profile.get(key) or '') for key in keys)):
        raise PermissionError('The original model Profile changed before disclosure')
    return current


def policy(*, transaction=None) -> dict[str, Any]:
    mode_column = '"MODE"' if str(connection.DATABASE_DIALECT).lower() == "oracle" else "MODE"
    query = transaction.query_one if transaction is not None else connection.execute_query_one
    raw = query(
        "SELECT POLICY_ID," + mode_column + ",ALLOW_MODEL_SUPPLEMENT,DISCLOSURE_PROFILES_JSON,VERSION "
        "FROM CX_PORTAL_KNOWLEDGE_POLICY WHERE POLICY_ID='DEFAULT'", {})
    if not raw:
        raise knowledge_grounding.GroundingError("Portal knowledge policy is unavailable")
    row = {k.lower(): v for k, v in raw.items()}
    row["version"] = int(row["version"])
    if row["mode"] not in {"KNOWLEDGE_FIRST", "KNOWLEDGE_ONLY"}:
        raise knowledge_grounding.GroundingError("Portal knowledge policy is invalid")
    row["disclosure_profiles"] = json.loads(str(row.pop("disclosure_profiles_json") or "[]"))
    return row


def set_policy(actor: str, mode: str, allow_model_supplement: bool, disclosure_profiles: list[str], expected_version: int, reason: str) -> dict[str, Any]:
    if identity_api.effective_access(actor, "platform.manage").get("decision") != "ALLOW":
        raise PermissionError("Platform management permission is required")
    if (mode not in {"KNOWLEDGE_FIRST", "KNOWLEDGE_ONLY"}
            or type(allow_model_supplement) is not bool
            or type(expected_version) is not int or expected_version < 1
            or not isinstance(reason, str) or not 3 <= len(reason.strip()) <= 2000
            or not isinstance(disclosure_profiles, list) or len(disclosure_profiles) > 50
            or any(not isinstance(item, str) or not item.strip() or len(item) > 128 for item in disclosure_profiles)):
        raise ValueError("Knowledge policy is invalid")
    if mode == "KNOWLEDGE_ONLY" and allow_model_supplement:
        raise ValueError("Knowledge-only policy cannot allow model supplementation")
    def work(tx):
        current = tx.query_one("SELECT VERSION FROM CX_PORTAL_KNOWLEDGE_POLICY WHERE POLICY_ID='DEFAULT' FOR UPDATE", {})
        if not current or int(next(iter(current.values()))) != expected_version:
            raise knowledge_grounding.GroundingError("Knowledge policy changed concurrently")
        for profile in disclosure_profiles:
            if not tx.query_one("SELECT PROFILE_ID FROM CX_LLM_PROVIDER_PROFILES WHERE PROFILE_ID=:id AND STATUS='ACTIVE'", {"id": profile}):
                raise ValueError("Knowledge disclosure profile is unavailable")
        mode_column = '"MODE"' if str(connection.DATABASE_DIALECT).lower() == "oracle" else "MODE"
        changed = tx.execute("UPDATE CX_PORTAL_KNOWLEDGE_POLICY SET " + mode_column + "=:policy_mode,ALLOW_MODEL_SUPPLEMENT=:supplement,"
            "DISCLOSURE_PROFILES_JSON=:profiles,VERSION=VERSION+1,UPDATED_BY=:actor,UPDATED_AT=CURRENT_TIMESTAMP,REASON=:reason "
            "WHERE POLICY_ID='DEFAULT' AND VERSION=:expected", {"policy_mode": mode, "supplement": "Y" if allow_model_supplement else "N",
                "profiles": json.dumps(sorted(set(disclosure_profiles))), "actor": actor, "reason": reason[:2000], "expected": expected_version})
        if changed != 1:
            raise knowledge_grounding.GroundingError("Knowledge policy changed concurrently")
        identity_api._audit_tx(tx, actor, "PORTAL_KNOWLEDGE_POLICY", "POLICY", "DEFAULT", "ALLOW", reason)
        return {"version": expected_version + 1, "mode": mode}
    return connection.execute_transaction_callback(work)


def file_profiles(configured=None):
    permitted = set(os.environ.get("CX_PORTAL_TEXT_FILE_PROFILES", "").split()) - {""}
    if not permitted:
        return set()
    configured = configured or policy()
    if configured["mode"] != "KNOWLEDGE_FIRST" or configured["allow_model_supplement"] != "Y":
        return set()
    return permitted.intersection(configured["disclosure_profiles"])


def validate_file(session, profile, message, attachment, workspace_id):
    if (not workspace_id or workspace_id != session.get("workspace_id") or session.get("portal_read_only")
            or not session.get("principal_id") or not session.get("agent_id")
            or not isinstance(attachment, dict) or set(attachment) != {"name", "text", "profile_id"}
            or attachment["profile_id"] != profile.get("profile_id") or profile.get("profile_id") not in file_profiles()):
        raise PermissionError("File disclosure unavailable")
    name, text = attachment["name"], attachment["text"]
    if (not isinstance(name, str) or not re.fullmatch(r"[\w .()-]{1,96}\.txt", name, re.I)
            or not isinstance(text, str) or not text.strip() or len(message) + len(text) > 2000
            or re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f\ud800-\udfff]", text)
            or len(text.encode("utf-8")) > 4096):
        raise PermissionError("Invalid text attachment")
    knowledge_grounding.require_reader(session["principal_id"], session["agent_id"])
    content_security.enforce(message, "USER_INPUT")
    content_security.enforce(text, "USER_INPUT")
    return text


def answer(session: dict[str, Any], message: str, profile: dict[str, Any], *, supplement: bool = False,
           entity_ids: list[str] | None = None, strategy: str = "hybrid", applicability=None,
           selected_digest: str | None = None, expert=None, attachment=None, workspace_id=None) -> dict[str, Any]:
    actor, agent = str(session.get("principal_id") or ""), str(session.get("agent_id") or "")
    content_security.enforce(message, "USER_INPUT")
    configured = policy()
    file_args = {}
    if attachment is not None:
        if not supplement or not expert or workspace_expert(session) != expert:
            raise PermissionError("File context changed")
        file_args["attachment_text"] = validate_file(session, profile, message, attachment, workspace_id)
        if profile["profile_id"] not in file_profiles(configured):
            raise PermissionError("File disclosure changed")
    if selected_digest is not None:
        if (not isinstance(entity_ids, list) or len(entity_ids) != 1 or not isinstance(entity_ids[0], str)
                or not isinstance(selected_digest, str) or len(selected_digest) != 64):
            raise PermissionError("Invalid source selection")
        try:
            knowledge_grounding.citation(actor, agent, entity_ids[0], selected_digest)
        except knowledge_grounding.GroundingError as exc:
            raise PermissionError("Source selection changed") from exc
    result = answer_planning.retrieve(actor, agent, message, entity_ids=entity_ids, strategy=strategy,
        **({'applicability':applicability} if applicability is not None else {}))
    sources = result["items"]
    if selected_digest is not None and (not sources or any(
            item.get("entity_id") != entity_ids[0] or item.get("digest") != selected_digest for item in sources)):
        raise PermissionError("Selected evidence unavailable for this question")
    effective_policy = dict(configured, allow_model_supplement=configured["allow_model_supplement"] if supplement else "N")
    guidance = (expert or {}).get("guidance")
    if isinstance(guidance, dict):
        lang = "zh" if any("\u4e00" <= c <= "\u9fff" for c in message) else "en"
        guidance = guidance[lang] or guidance["en" if lang == "zh" else "zh"]
    planned = answer_planning.prepare(message, str(profile.get("profile_id") or ""), effective_policy, result,
                                      **file_args, **({"expert_guidance": guidance} if guidance else {}))
    citations, source = planned["citations"], planned["answer_source"]
    reply = planned["knowledge_reply"]
    if file_args and reply is not None:
        raise PermissionError("File cannot be included in this answer")
    model_request_id = None
    if reply is None:
        binding = model_credentials.capture(actor, session=session)
        request_id = identifier('PMA')
        frozen_policy = digest(configured)
        def reauthorize(tx, admission):
            if file_args and profile["profile_id"] not in file_profiles(policy(transaction=tx)):
                raise PermissionError("File disclosure changed")
            if expert and workspace_expert(session, tx) != expert:
                raise ExpertUnavailable()
            _recheck_profile(tx, profile)
            knowledge_grounding.require_reader(actor, agent)
            from . import agent_registration
            registration = agent_registration.get_registration(agent)
            if not registration or str(registration.get('status') or '').upper() != 'ACTIVE':
                raise PermissionError('The original Portal Agent admission is no longer current')
            if session.get('portal_read_only'):
                raise PermissionError('The original Portal page is no longer permitted to operate')
            if session.get('portal_page_lease_id') and not tx.query_one(
                    "SELECT LEASE_ID FROM CX_PORTAL_PAGE_LEASES WHERE LEASE_ID=:lease_id AND SESSION_DIGEST=:digest "
                    "AND STATUS='ACTIVE' AND LEASE_EXPIRES_AT>:now_at",
                    {'lease_id': session['portal_page_lease_id'], 'digest': binding.credential_digest, 'now_at': identity_api._now()}):
                raise PermissionError('The original Portal page lease changed')
            allowed = tx.query_one("SELECT PROFILE_ID FROM CX_PORTAL_LLM_ALLOWLIST WHERE POLICY_ID='DEFAULT' "
                                   "AND PROFILE_ID=:profile AND STATUS='ACTIVE'", {'profile': profile.get('profile_id')})
            if not allowed or digest(policy()) != frozen_policy:
                raise PermissionError('The original Portal model or knowledge policy changed')
            for item in citations:
                knowledge_grounding.validate_citation(actor,agent,item,transaction=tx)
        with model_credentials.dispatch_context(binding, 'PORTAL', request_id, request_id,
                reauthorize=reauthorize, worker_key='portal:' + request_id, allow_wait=True,
                lock_principals=(actor, agent)):
            from . import answer_context
            with answer_context.dispatch_budget(planned.get('context_selection')):
                completion = native_runtime._call_llm(profile, planned["messages"])
            reply = completion["content"]
            model_request_id = completion.get("request_id")
        if binding is not None:
            connection.execute_transaction_callback(lambda tx: model_credentials.recheck(tx, binding))
    reply = answer_planning.render_reply(reply, planned)
    if expert and workspace_expert(session) != expert:
        raise ExpertUnavailable()
    content_security.enforce(reply, "OUTPUT")
    knowledge_grounding.require_reader(actor, agent)
    for item in citations:
        knowledge_grounding.validate_citation(actor,agent,item)
    if policy()["version"] != configured["version"]:
        raise knowledge_grounding.GroundingError("Knowledge policy changed during answer generation")
    return {"reply": reply, "citations": citations, "answer_source": source,
            "retrieval_status": result["status"], "policy_version": configured["version"],
            "answer_metadata": planned["answer_metadata"],
            **({"model_request_id": model_request_id} if model_request_id else {})}
