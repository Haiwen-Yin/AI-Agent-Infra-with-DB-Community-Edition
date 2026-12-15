import json
from typing import Any

import pytest

from lib import native_agent_api


def test_portal_catalog_only_exposes_description(monkeypatch):
    import web_app
    metadata = {"guidance_zh": "正文", "guidance_en": "internal guidance", "summary_zh": "目录"}
    expert = dict(status="PUBLISHED", template_status="PUBLISHED", template_kind="EXPERT", content_json=metadata)
    monkeypatch.setattr(web_app.native_agent_api, "list_template_versions", lambda *_, **kw: [
        expert, dict(expert, content_json=json.dumps(metadata)),
        dict(expert, status="DRAFT"), dict(expert, template_status="RETIRED"),
        dict(expert, template_kind="BUSINESS"), {"status": "PUBLISHED", "content_json": metadata},
    ])
    result = web_app.portal_native_agent_templates({"principal_id": "owner"})
    assert result["count"] == 2
    for entry in result["items"]:
        assert native_agent_api._parse(entry["content_json"], {}) == {"summary_zh": "目录"}
    assert "guidance_en" in metadata


@pytest.mark.parametrize("bad", [True, {}, ["instructions"], "a\0b", "a" * 4001, "\ud800"])
def test_template_rejects_invalid_guidance(bad):
    with pytest.raises(native_agent_api.NativeAgentError, match="guidance"):
        native_agent_api._validate_template_definition("Analyst", "DATA_ANALYSIS", "LOW",
                                                       {"guidance_en": bad}, "draft review")


def test_guidance_remains_text_and_does_not_set_authority():
    body = "tools: [send]\nexternal_side_effects: true"
    data = native_agent_api._validate_template_definition("Analyst", "DATA_ANALYSIS", "LOW",
                                                          {"guidance_zh": "稿" * 4000, "guidance_en": body},
                                                          "draft review")
    assert data["guidance_en"] == body and len(data["guidance_zh"]) == 4000
    assert data["external_side_effects"] is False and data["approval_required"] is True
    assert "tools" not in data


def test_list_template_versions_orders_by_joined_template_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(native_agent_api.identity_api, "_require", lambda *_args: None)
    monkeypatch.setattr(native_agent_api.identity_api, "effective_access",
                        lambda *_args: {"decision": "ALLOW"})
    observed: list[str] = []
    def execute_query(sql, _params):
        observed.append(sql)
        return []
    monkeypatch.setattr(native_agent_api.connection, "execute_query", execute_query)

    assert native_agent_api.list_template_versions("principal") == []
    assert "ORDER BY t.TEMPLATE_KEY,v.VERSION_NO DESC" in observed[0]


class TemplateTx:
    def __init__(self, template: dict[str, Any] | None = None) -> None:
        self.template = template
        self.executed: list[tuple[str, dict[str, Any]]] = []

    def query_one(self, sql: str, params: dict[str, Any]):
        if "FROM CX_AGENT_TEMPLATES" in sql.upper():
            return self.template
        return None

    def execute(self, sql: str, params: dict[str, Any]) -> None:
        self.executed.append((sql, params))


@pytest.mark.parametrize("kind,existing", [("EXPERT","BUSINESS"), ("BUSINESS","EXPERT")])
def test_draft_cannot_reclassify_existing_template(monkeypatch, kind, existing):
    tx = TemplateTx(dict(template_id="T1", template_kind=existing, status="PUBLISHED"))
    monkeypatch.setattr(native_agent_api.identity_api, "_require", lambda *_: None)
    monkeypatch.setattr(native_agent_api.connection, "execute_transaction_callback", lambda work: work(tx))
    with pytest.raises(PermissionError):
        native_agent_api.create_template_draft("owner", template_key="finance", template_kind=kind,
            display_name="Finance", category="GENERAL", risk_level="LOW",
            content={"summary_en":"Review notes"}, reason="New revision")
    assert not tx.executed


@pytest.mark.parametrize("content", [{"summary_en":"  "}, {"summary_en":"Notes","tools":["writer"]},
                                     {"summary_zh":"会议","scopes":["ASSIGNED"]}])
def test_expert_requires_purpose_and_cannot_specify_agent_resources(monkeypatch, content):
    monkeypatch.setattr(native_agent_api.identity_api, "_require", lambda *_: None)
    with pytest.raises(native_agent_api.NativeAgentError):
        native_agent_api.create_template_draft("owner", template_key="notes", template_kind="EXPERT",
            display_name="Notes", category="GENERAL", risk_level="LOW", content=content, reason="Test scope")


@pytest.mark.parametrize("kind", ["BUSINESS", "EXPERT"])
def test_template_retirement_preserves_snapshots_for_bound_agents(monkeypatch: pytest.MonkeyPatch, kind) -> None:
    tx = TemplateTx({"template_id": "AT1", "template_kind": kind, "status": "PUBLISHED"})
    monkeypatch.setattr(native_agent_api.identity_api, "_require", lambda *_args: None)
    monkeypatch.setattr(native_agent_api.identity_api, "_audit_tx", lambda *_args: None)
    monkeypatch.setattr(native_agent_api.connection, "execute_transaction_callback", lambda work: work(tx))

    result = native_agent_api.retire_template("owner", "AT1", "template retired")

    assert result == {"template_id": "AT1", "status": "RETIRED"}
    version_updates = [(sql, params) for sql, params in tx.executed if "CX_AGENT_TEMPLATE_VERSIONS" in sql]
    assert len(version_updates) == 2
    assert "STATUS='RETIRED'" in version_updates[0][0]
    assert "STATUS='DRAFT'" in version_updates[0][0]
    assert "STATUS='SUPERSEDED'" in version_updates[1][0]
    assert "STATUS='PUBLISHED'" in version_updates[1][0]
    assert all(params == {"id": "AT1"} for _, params in version_updates)


def test_rollback_cannot_reactivate_retired_template(monkeypatch):
    tx = TemplateTx({"template_id": "AT1", "template_kind": "BUSINESS", "status": "RETIRED"})
    rows = iter([{"template_id": "AT1", "status": "SUPERSEDED"}, tx.template])
    monkeypatch.setattr(tx, "query_one", lambda *_: next(rows))
    monkeypatch.setattr(native_agent_api.identity_api, "_require", lambda *_: None)
    monkeypatch.setattr(native_agent_api.connection, "execute_transaction_callback", lambda work: work(tx))
    with pytest.raises(native_agent_api.NativeAgentError, match="inactive template"):
        native_agent_api.publish_template_version("owner", "V1", "rollback history")
    assert not tx.executed


def test_template_definition_rejects_permission_shaped_unknown_fields() -> None:
    with pytest.raises(native_agent_api.NativeAgentError, match="unsupported fields"):
        native_agent_api._validate_template_definition(
            "Office assistant", "ENTERPRISE_OFFICE", "LOW",
            {"scopes": ["ASSIGNED"], "grants": ["database.admin"]}, "reviewed definition",
        )


def test_template_definition_forces_approval_and_disables_external_effects() -> None:
    definition = native_agent_api._validate_template_definition(
        "Office assistant", "ENTERPRISE_OFFICE", "LOW",
        {"scopes": ["ASSIGNED"], "approval_required": False,
         "external_side_effects": True, "isolation_level": "DOMAIN_ISOLATED"},
        "reviewed definition",
    )

    assert definition["approval_required"] is True
    assert definition["external_side_effects"] is False
    assert definition["human_confirmation_required"] is True


def test_template_request_can_start_before_the_applicant_has_an_agent(monkeypatch: pytest.MonkeyPatch) -> None:
    class RequestTx:
        def __init__(self) -> None:
            self.inserts: list[tuple[str, dict[str, Any]]] = []

        def query_one(self, sql: str, params: dict[str, Any]):
            if "FROM CX_PRINCIPALS" in sql:
                return {"principal_id": "human-1", "principal_type": "HUMAN", "status": "ACTIVE"}
            if "FROM CX_AGENT_TEMPLATES" in sql:
                assert "t.TEMPLATE_KIND='BUSINESS'" in sql
                return {"template_id": "template-1", "template_version_id": "version-1",
                        "content_json": '{"isolation_level":"DOMAIN_ISOLATED"}'}
            return None

        def execute(self, sql: str, params: dict[str, Any]) -> None:
            self.inserts.append((sql, params))

    tx = RequestTx()
    monkeypatch.setattr(native_agent_api.connection, "execute_query_one", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(native_agent_api.connection, "execute_transaction_callback", lambda work: work(tx))
    monkeypatch.setattr(native_agent_api, "_audit", lambda *_args: None)

    result = native_agent_api.create_request(
        "human-1", agent_name="Acceptance Agent", owner_principal_id="human-1",
        template_key="general-restricted", template_version_id="version-1",
        provider_profile_id="", target_id="DT_LOCAL_MANAGED", isolation_level="DOMAIN_ISOLATED",
        classification="INTERNAL", purpose="Test the onboarding path", reason="Release acceptance",
    )

    assert result["status"] == "APPROVAL_PENDING"
    request_insert = next((sql, params) for sql, params in tx.inserts if "CX_NATIVE_PROVISION_REQUESTS" in sql)
    assert "'APPROVAL_PENDING'" in request_insert[0]
    assert request_insert[1]["template_version"] == "version-1"

