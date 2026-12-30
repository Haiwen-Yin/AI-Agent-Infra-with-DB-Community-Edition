"""Authenticated product HTTP entry points for selected Agent extensions."""

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from contextlib import nullcontext
from jsonschema.exceptions import ValidationError, SchemaError

from . import provider_capability_probes
from . import agent_directory, context_derivations, graph_inspection, registered_protocols, managed_inputs, agent_diagnostics, answer_evaluation
from . import telemetry_delivery
from . import answer_quality
from . import model_endpoint_capacity
from .model_endpoint_contracts import (CapacityAlias, CapacityCancellation, CapacityObservation,
                                       CapacityOrigin, CapacityOriginState, CapacityRevision, NewCapacityGroup,
                                       OperatorCapacityResolution)
from . import agent_assets, agent_source_sync, continuity_notes, continuity_retrospectives, memory_quality
from . import knowledge_curated, worktree_bindings, memory_extraction
from .agent_extension_contracts import bounded_json
from .continuity_contracts import AssemblyRequest, Contract
from .continuity_state import ContinuityError
from .cursor_pagination import normalize_page_size


class ProviderProbeBody(BaseModel):
    capability: str = Field(max_length=64)
    parameters: dict = Field(default_factory=dict)
    timeout_seconds: int = Field(default=30, ge=1, le=60)


class ProviderParameterBody(BaseModel):
    probe_id: str = Field(min_length=1, max_length=128)
    parameters: dict


class BoundedBody(BaseModel):
    value: dict


class VersionBody(BaseModel):
    expected_version: int = Field(ge=1)
    reason: str = Field(default="Requested by the owner", min_length=3, max_length=2000)


class ManagedInputBody(BaseModel):
    security_domain_id: str = Field(min_length=1, max_length=128)
    filename: str = Field(min_length=1, max_length=256)
    media_type: str = Field(max_length=128)
    content_base64: str = Field(min_length=1, max_length=5592408)


class InputQuestion(BaseModel):
    profile_id: str = Field(min_length=1, max_length=128)
    question: str = Field(min_length=1, max_length=2000)


class FrameworkExecutionBody(BaseModel):
    security_domain_id: str = Field(min_length=1, max_length=128)
    agent_id: str = Field(min_length=1, max_length=128)
    messages: list[dict]
    idempotency_key: str = Field(min_length=1, max_length=128)
    reason: str = Field(min_length=3, max_length=2000)


class AnswerEvalCaseBody(BaseModel):
    case_id: str = Field(min_length=1, max_length=128)
    query_text: str = Field(min_length=1, max_length=2000)
    expected_mode: str = Field(min_length=1, max_length=32)
    expected_entity_ids: list[str] = Field(default_factory=list, max_length=32)
    reason: str = Field(default='Approved answer-quality case', min_length=3, max_length=2000)


class AnswerEvalResultBody(BaseModel):
    case_id: str
    case_version: int = Field(ge=1)
    profile_id: str
    profile_version: int = Field(ge=1)
    entry_kind: str
    observed_mode: str
    passed: bool
    latency_ms: int = Field(ge=0, le=3600000)
    policy_digest: str = Field(min_length=1, max_length=128)
    detail: dict = Field(default_factory=dict)


class AnswerRubricBody(BaseModel):
    case_id: str = Field(min_length=1, max_length=128)
    case_version: int = Field(ge=1)
    rubric: answer_quality.Rubric
    reason: str = Field(min_length=3, max_length=1000)


class AnswerReviewBody(BaseModel):
    output_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    factual_correct: bool
    citations_supported: bool
    reason: str = Field(min_length=3, max_length=1000)


class RecommendationBody(Contract):
    security_domain_id: str = Field(min_length=1, max_length=128)
    query: str = Field(min_length=1, max_length=2000)
    limit: int = Field(default=5, ge=1, le=10)
    candidate_limit: int = Field(default=50, ge=1, le=100)
    schema_token_budget: int | None = Field(default=None, ge=1, le=16777216)
    schema_byte_budget: int = Field(default=262144, ge=1, le=262144)
    model_name: str = Field(default="", max_length=200)


class AssetAssemblyBody(Contract):
    binding_ids: list[str] = Field(min_length=1, max_length=50)
    assembly: AssemblyRequest


class ReconciliationReviewBody(Contract):
    decision: str = Field(pattern="^(APPROVED|REJECTED)$")
    reason: str = Field(min_length=3, max_length=1000)


def install(app, require_action, schema_owner_context=nullcontext, *, prefix="/api"):
    from .edition_features import AGENT_EXTENSIONS_ENABLED
    if not AGENT_EXTENSIONS_ENABLED:
        return
    router = APIRouter()
    def invoke(operation, session, *args, **kwargs):
        try:
            from .continuity_bindings import authenticated_transport
            from .model_credentials import server_session
            with schema_owner_context(), authenticated_transport(session.get("continuity_transport")), server_session(session):
                return operation(str(session["principal_id"]), *args, **kwargs)
        except ContinuityError as exc:
            raise HTTPException(status_code=409 if exc.code in {"VERSION_CONFLICT", "STALE_VERSION", "IDEMPOTENCY_CONFLICT", "FENCING_MISMATCH", "LEASE_HELD", "UNKNOWN_SEND", "STALE_OUTPUT", "CAPACITY_DRAINING", "ALIAS_ALREADY_BOUND", "PROFILE_ALREADY_BOUND", "INVALID_TRANSITION"} else 422,
                                detail={"code": exc.code, "message": str(exc)}) from exc
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except (ValidationError, SchemaError, KeyError) as exc:
            raise HTTPException(status_code=422, detail="Integration request failed its data contract") from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except Exception as exc:
            raise HTTPException(status_code=503, detail="Agent integration service is unavailable") from exc

    @router.get(prefix + "/llm-provider-profiles/{profile_id}/capability-probes")
    def provider_probes(profile_id: str, session=Depends(require_action("platform.manage"))):
        return invoke(provider_capability_probes.list_probes, session, profile_id)

    capacity_root = prefix + "/model-endpoint-capacity"
    capacity_router = APIRouter()

    @capacity_router.get(capacity_root + "/groups")
    def capacity_groups(after: str = "", limit: int = Query(20, ge=1, le=50), session=Depends(require_action("model_gateway.manage"))):
        return invoke(model_endpoint_capacity.list_groups, session, after=after, limit=limit)

    @capacity_router.post(capacity_root + "/groups")
    def capacity_create(body: NewCapacityGroup, session=Depends(require_action("model_gateway.manage"))):
        return invoke(model_endpoint_capacity.create_group, session, body.model_dump(mode="json"))

    @capacity_router.get(capacity_root + "/groups/{group_id}")
    def capacity_group(group_id: str, session=Depends(require_action("model_gateway.manage"))):
        return invoke(model_endpoint_capacity.read_group, session, group_id)

    @capacity_router.get(capacity_root + "/groups/{group_id}/admissions")
    def capacity_requests(group_id: str, after_sequence: int = Query(0, ge=0), limit: int = Query(20, ge=1, le=50), session=Depends(require_action("model_gateway.manage"))):
        return invoke(model_endpoint_capacity.list_group_admissions, session, group_id, after_sequence=after_sequence, limit=limit)

    @capacity_router.post(capacity_root + "/groups/{group_id}/revisions")
    def capacity_revise(group_id: str, body: CapacityRevision, session=Depends(require_action("model_gateway.manage"))):
        return invoke(model_endpoint_capacity.revise_group, session, group_id, body.model_dump(mode="json"))

    @capacity_router.post(capacity_root + "/groups/{group_id}/origins")
    def capacity_origin(group_id: str, body: CapacityOrigin, session=Depends(require_action("model_gateway.manage"))):
        return invoke(model_endpoint_capacity.register_origin, session, group_id, body.model_dump(mode="json"))

    @capacity_router.post(capacity_root + "/groups/{group_id}/origins/{origin_id}/state")
    def capacity_origin_state(group_id: str, origin_id: str, body: CapacityOriginState, session=Depends(require_action("model_gateway.manage"))):
        return invoke(model_endpoint_capacity.change_origin, session, group_id, origin_id, body.model_dump(mode="json"))

    @capacity_router.post(capacity_root + "/groups/{group_id}/aliases")
    def capacity_alias(group_id: str, body: CapacityAlias, session=Depends(require_action("model_gateway.manage"))):
        return invoke(model_endpoint_capacity.register_alias, session, group_id, body.model_dump(mode="json"))

    @capacity_router.get(capacity_root + "/admissions/{admission_id}")
    def capacity_admission(admission_id: str, session=Depends(require_action("model_gateway.forward"))):
        return invoke(model_endpoint_capacity.read_admission, session, admission_id)

    @capacity_router.get(capacity_root + "/admin/admissions/{admission_id}")
    def capacity_admin_admission(admission_id: str, session=Depends(require_action("model_gateway.manage"))):
        return invoke(model_endpoint_capacity.read_admission, session, admission_id, administrator=True)

    @capacity_router.post(capacity_root + "/admissions/{admission_id}/cancel")
    def capacity_cancel(admission_id: str, body: CapacityCancellation, session=Depends(require_action("model_gateway.forward"))):
        return invoke(model_endpoint_capacity.cancel_admission, session, admission_id, body.model_dump(mode="json"))

    @capacity_router.post(capacity_root + "/admissions/{admission_id}/reconcile")
    def capacity_reconcile(admission_id: str, body: OperatorCapacityResolution, session=Depends(require_action("model_gateway.manage"))):
        return invoke(model_endpoint_capacity.observe_completion, session, admission_id, body.model_dump(mode="json"), reconcile=True)

    @router.post(prefix + "/llm-provider-profiles/{profile_id}/capability-probes")
    def provider_probe(profile_id: str, body: ProviderProbeBody, session=Depends(require_action("platform.manage"))):
        return invoke(provider_capability_probes.probe, session, profile_id, body.capability,
                      body.parameters, timeout=body.timeout_seconds)

    @router.post(prefix + "/llm-provider-profiles/{profile_id}/parameter-contracts")
    def provider_parameter_contract(profile_id: str, body: ProviderParameterBody, session=Depends(require_action("platform.manage"))):
        return invoke(provider_capability_probes.approve_parameters, session, profile_id, body.probe_id, body.parameters)

    root = prefix + "/agent-extensions"
    from .governed_model_http import install as install_governed_model_routes
    install_governed_model_routes(router, root, invoke, require_action)
    from .processing_recovery_http import install as install_processing_recovery_routes
    install_processing_recovery_routes(router, root, invoke, require_action)

    @router.get(root + "/directory")
    def directory(security_domain_id: str, family: str, query: str = "", after: str = "", limit: int = Query(20, ge=1, le=50), session=Depends(require_action("workspaces.read"))):
        return invoke(agent_directory.search, session, security_domain_id, family, query, after=after, limit=limit)

    @router.post(root + "/directory/recommend")
    def directory_recommend(body: RecommendationBody, session=Depends(require_action("workspaces.read"))):
        return invoke(agent_directory.recommend, session, body.security_domain_id, body.query,
                      limit=body.limit, candidate_limit=body.candidate_limit,
                      schema_token_budget=body.schema_token_budget, schema_byte_budget=body.schema_byte_budget,
                      model_name=body.model_name)

    @router.post(root + "/asset-bindings")
    def asset_binding(body: agent_assets.AssetBinding, session=Depends(require_action("agents.operate"))):
        return invoke(agent_assets.bind, session, body)

    @router.get(root + "/asset-bindings")
    def asset_bindings(security_domain_id: str, agent_id: str, limit: int = Query(20, ge=1, le=50), after: str = "", session=Depends(require_action("workspaces.read"))):
        return invoke(agent_assets.list_bindings, session, security_domain_id, agent_id, limit=limit, after=after)

    @router.post(root + "/asset-bindings/assemble")
    def asset_assemble(body: AssetAssemblyBody, session=Depends(require_action("workspaces.write"))):
        return invoke(agent_assets.assemble, session, body.binding_ids, body.assembly)

    @router.get(root + "/asset-bindings/{binding_id}")
    def asset_binding_read(binding_id: str, session=Depends(require_action("workspaces.read"))):
        return invoke(agent_assets.load, session, binding_id)

    @router.post(root + "/asset-bindings/{binding_id}/revisions")
    def asset_binding_revise(binding_id: str, body: agent_assets.AssetRevision, session=Depends(require_action("agents.operate"))):
        return invoke(agent_assets.revise, session, binding_id, body)

    @router.post(root + "/asset-bindings/{binding_id}/state")
    def asset_binding_state(binding_id: str, body: agent_assets.AssetState, session=Depends(require_action("agents.operate"))):
        return invoke(agent_assets.change_state, session, binding_id, body)

    @router.post(root + "/sources")
    def source_configure(body: agent_source_sync.SourceConfiguration, session=Depends(require_action("platform.manage"))):
        return invoke(agent_source_sync.configure, session, body)

    @router.get(root + "/sources")
    def sources(security_domain_id: str, agent_id: str, limit: int = Query(20, ge=1, le=50), after: str = "", session=Depends(require_action("workspaces.read"))):
        return invoke(agent_source_sync.list_sources, session, security_domain_id, agent_id, limit=limit, after=after)

    @router.get(root + "/sources/{source_id}")
    def source_read(source_id: str, session=Depends(require_action("workspaces.read"))):
        return invoke(agent_source_sync.read_source, session, source_id)

    @router.post(root + "/sources/{source_id}/state")
    def source_state(source_id: str, body: agent_source_sync.SourceState, session=Depends(require_action("platform.manage"))):
        return invoke(agent_source_sync.change_state, session, source_id, body)

    @router.post(root + "/sources/{source_id}/sync")
    def source_sync(source_id: str, body: agent_source_sync.SyncRequest, session=Depends(require_action("agents.operate"))):
        return invoke(agent_source_sync.enqueue, session, source_id, body)

    @router.post(root + "/sources/{source_id}/curated-import")
    def source_curated_import(source_id: str, body: knowledge_curated.Import, session=Depends(require_action('knowledge.write'))):
        return invoke(knowledge_curated.import_documents,session,source_id,body)

    @router.get(root + "/source-sync-jobs/{job_id}")
    def source_job(job_id: str, session=Depends(require_action("workspaces.read"))):
        return invoke(agent_source_sync.read_job, session, job_id)

    @router.post(root + "/source-sync-jobs/{job_id}/run")
    def source_job_run(job_id: str, session=Depends(require_action("agents.operate"))):
        return invoke(agent_source_sync.run, session, job_id)

    @router.post(root + "/works/{work_id}/worktrees")
    def worktree_change(work_id: str, body: worktree_bindings.Change, session=Depends(require_action("workspaces.write"))):
        return invoke(worktree_bindings.change, session, work_id, body)

    @router.post(root + "/works/{work_id}/worktrees/inspect")
    def worktree_inspect(work_id: str, body: worktree_bindings.Locator, session=Depends(require_action("workspaces.read"))):
        return invoke(worktree_bindings.inspect_binding, session, work_id, body)

    @router.post(root + "/works/{work_id}/worktrees/resume")
    def worktree_resume(work_id: str, body: worktree_bindings.Locator, session=Depends(require_action("workspaces.read"))):
        return invoke(worktree_bindings.resume, session, work_id, body)

    @router.post(root + "/works/{work_id}/notes")
    def work_note_create(work_id: str, body: continuity_notes.NewNote, session=Depends(require_action("workspaces.write"))):
        return invoke(continuity_notes.create_note, session, work_id, body)

    @router.get(root + "/works/{work_id}/notes")
    def work_notes(work_id: str, limit: int = Query(20, ge=1, le=100), after: str = "", session=Depends(require_action("workspaces.read"))):
        return invoke(continuity_notes.list_notes, session, work_id, limit=limit, after=after)

    @router.get(root + "/work-notes/{note_id}")
    def work_note(note_id: str, revision: int | None = Query(None, ge=1), session=Depends(require_action("workspaces.read"))):
        return invoke(continuity_notes.read_note, session, note_id, revision)

    @router.post(root + "/work-notes/{note_id}/revisions")
    def work_note_revise(note_id: str, body: continuity_notes.ReviseNote, session=Depends(require_action("workspaces.write"))):
        return invoke(continuity_notes.revise_note, session, note_id, body)

    @router.post(root + "/work-notes/{note_id}/state")
    def work_note_state(note_id: str, body: continuity_notes.NoteState, session=Depends(require_action("workspaces.write"))):
        return invoke(continuity_notes.change_state, session, note_id, body)

    @router.post(root + "/memory/extraction/history")
    def extraction_history(body: memory_extraction.Scope, session=Depends(require_action("workspaces.read"))):
        return invoke(memory_extraction.history, session, body)

    @router.post(root + "/memory/extraction/update")
    def extraction_update(body: memory_extraction.Update, session=Depends(require_action("workspaces.write"))):
        return invoke(memory_extraction.update, session, body)

    @router.post(root + "/memory/extraction/preview")
    def extraction_preview(body: memory_extraction.Preview, session=Depends(require_action("workspaces.write"))):
        return invoke(memory_extraction.preview, session, body)

    @router.post(root + "/memory/extraction/submit")
    def extraction_submit(body: memory_extraction.Submit, session=Depends(require_action("workspaces.write"))):
        return invoke(memory_extraction.submit, session, body)

    @router.post(root + "/memory/time-evidence")
    def memory_time(body: BoundedBody, session=Depends(require_action("workspaces.read"))):
        return invoke(memory_quality.read_time, session, bounded_json(body.value))

    @router.get(root + "/memory/{family_id}/restore-options")
    def memory_restore_options(family_id: str, session=Depends(require_action("workspaces.write"))):
        return invoke(memory_quality.restorable_versions, session, family_id)

    @router.get(root + "/memory/{family_id}/impact")
    def memory_impact(family_id: str, session=Depends(require_action("workspaces.write"))):
        return invoke(memory_quality.change_impact, session, family_id)

    @router.post(root + "/memory/{family_id}/change")
    def memory_change(family_id: str, body: BoundedBody, session=Depends(require_action("workspaces.write"))):
        return invoke(memory_quality.change_owned_memory, session, family_id, bounded_json(body.value))

    @router.post(root + "/memory/{family_id}/restore")
    def memory_restore(family_id: str, body: BoundedBody, session=Depends(require_action("workspaces.write"))):
        return invoke(memory_quality.restore_version, session, family_id, bounded_json(body.value))

    @router.post(root + "/memory/reconciliations")
    def memory_reconcile(body: BoundedBody, session=Depends(require_action("workspaces.write"))):
        return invoke(memory_quality.propose_reconciliation, session, bounded_json(body.value))

    @router.get(root + "/memory/reconciliations/{proposal_id}")
    def memory_reconciliation(proposal_id: str, session=Depends(require_action("workspaces.read"))):
        return invoke(memory_quality.read_reconciliation, session, proposal_id)

    @router.post(root + "/memory/reconciliations/{proposal_id}/reviews")
    def memory_reconciliation_review(proposal_id: str, body: ReconciliationReviewBody, session=Depends(require_action("workspaces.write"))):
        return invoke(memory_quality.review_reconciliation, session, proposal_id, decision=body.decision, reason=body.reason)

    @router.post(root + "/retrospectives")
    def retrospective_create(body: continuity_retrospectives.NewRetrospective, session=Depends(require_action("workspaces.write"))):
        return invoke(continuity_retrospectives.create_job, session, body)

    @router.get(root + "/retrospectives/{job_id}")
    def retrospective(job_id: str, session=Depends(require_action("workspaces.read"))):
        return invoke(continuity_retrospectives.read_job, session, job_id)

    @router.post(root + "/retrospectives/{job_id}/run")
    def retrospective_run(job_id: str, session=Depends(require_action("workspaces.write"))):
        return invoke(continuity_retrospectives.run_once, session, job_id, worker_id="retrospective-http-worker")

    @router.get(root + "/answer-evaluation/cases")
    def answer_eval_cases(include_retired: bool = False, limit: int = Query(100, ge=1, le=100), session=Depends(require_action("platform.manage"))):
        return invoke(answer_evaluation.list_cases, session, include_retired=include_retired, limit=limit)

    @router.post(root + "/answer-evaluation/cases")
    def answer_eval_case(body: AnswerEvalCaseBody, session=Depends(require_action("platform.manage"))):
        return invoke(answer_evaluation.register_case, session, body.case_id, body.query_text,
                      body.expected_mode, body.expected_entity_ids, reason=body.reason)

    @router.post(root + "/answer-evaluation/results")
    def answer_eval_result(body: AnswerEvalResultBody, session=Depends(require_action("platform.manage"))):
        return invoke(answer_evaluation.record_result, session, body.case_id, body.case_version,
                      body.profile_id, body.profile_version, body.entry_kind, body.observed_mode,
                      body.passed, body.latency_ms, body.policy_digest, body.detail)

    @router.post(root + "/answer-evaluation/rubrics")
    def answer_rubric(body: AnswerRubricBody, session=Depends(require_action("platform.manage"))):
        return invoke(answer_quality.register_rubric, session, body.case_id, body.case_version,
                      body.rubric.model_dump(mode="json"), body.reason)

    @router.post(root + "/answer-evaluation/runs")
    def answer_run(body: answer_quality.NewRun, session=Depends(require_action("platform.manage"))):
        return invoke(answer_quality.enqueue, session, body)

    @router.get(root + "/answer-evaluation/runs/{run_id}")
    def answer_run_read(run_id: str, session=Depends(require_action("platform.manage"))):
        return invoke(answer_quality.read_run, session, run_id)

    @router.post(root + "/answer-evaluation/runs/{run_id}/execute")
    def answer_run_execute(run_id: str, session=Depends(require_action("platform.manage"))):
        return invoke(answer_quality.execute, session, run_id)

    @router.post(root + "/answer-evaluation/runs/{run_id}/reviews")
    def answer_run_review(run_id: str, body: AnswerReviewBody, session=Depends(require_action("platform.manage"))):
        return invoke(answer_quality.review, session, run_id, body.output_digest, body.factual_correct,
                      body.citations_supported, body.reason)

    @router.post(root + "/directory/load")
    def directory_load(body: BoundedBody, session=Depends(require_action("workspaces.read"))):
        value = bounded_json(body.value)
        return invoke(agent_directory.load, session, value["security_domain_id"], value["family"], value["entity_id"], value["version"], value["content_digest"])

    @router.post(root + "/context/derive")
    def derive(body: BoundedBody, session=Depends(require_action("workspaces.read"))):
        return invoke(context_derivations.derive, session, body.value["assembly_id"], body.value["token_budget"])

    @router.get(root + "/context/derivations/{derivation_id}")
    def read_derivation(derivation_id: str, session=Depends(require_action("workspaces.read"))):
        return invoke(context_derivations.read, session, derivation_id)

    @router.post(root + "/context/budget")
    def context_budget(body: BoundedBody, session=Depends(require_action("workspaces.read"))):
        return invoke(lambda actor: context_derivations.budget_plan(**body.value), session)

    @router.get(root + "/graph/slo")
    def slo(limit: int = Query(20, ge=1, le=100), cursor: str = "", status: str = "", session=Depends(require_action("platform.manage"))):
        # Cursor-backed inventories use one shared page contract.  Normalize
        # here as well as in the service so HTTP clients receive the same
        # 20/50/100 boundary as every other SLO reader.
        return invoke(graph_inspection.slo_report, session, page_size=normalize_page_size(limit), cursor=cursor, status=status)

    @router.post(root + "/graph/import-preview")
    def import_preview(body: BoundedBody, session=Depends(require_action("platform.manage"))):
        return invoke(graph_inspection.manifest_preview, session, body.value["document"], body.value.get("target_graph_id"))

    @router.post(root + "/graph/import")
    def import_draft(body: BoundedBody, session=Depends(require_action("platform.manage"))):
        value = body.value
        return invoke(graph_inspection.import_draft, session, value["document"], value["preview_digest"], value.get("target_graph_id"), value.get("reason", "Authorized draft import"))

    @router.post(root + "/graph/runs/{run_id}/offline-replay")
    def offline_replay(run_id: str, session=Depends(require_action("platform.manage"))):
        return invoke(graph_inspection.offline_replay, session, run_id)

    @router.post(root + "/graph/runs/{run_id}/migration-preflight")
    def migration_preflight(run_id: str, body: BoundedBody, session=Depends(require_action("platform.manage"))):
        return invoke(graph_inspection.migration_preflight, session, run_id, body.value["target_version_id"], body.value.get("mapping", {}))

    @router.post(root + "/graph/runs/{run_id}/fork")
    def fork(run_id: str, body: BoundedBody, session=Depends(require_action("platform.manage"))):
        return invoke(graph_inspection.checkpoint_fork, session, run_id, body.value["checkpoint_id"], body.value["idempotency_key"], body.value["reason"])

    @router.post(root + "/graph/runs/{run_id}/resume")
    def resume_graph(run_id: str, body: BoundedBody, session=Depends(require_action("agents.operate"))):
        def operation(actor):
            effective_capabilities.require(actor, graph="graph_checkpoint_fork", action="agents.operate", approved_binding=True)
            from . import graph_runtime
            return {"run_id": run_id, "resumed": graph_runtime.resume_run(run_id, actor, body.value["reason"], body.value.get("resolution"))}
        from . import effective_capabilities
        return invoke(operation, session)

    @router.get(root + "/integrations")
    def integrations(security_domain_id: str, kind: str = "", session=Depends(require_action("workspaces.read"))):
        return invoke(registered_protocols.list_endpoints, session, security_domain_id, kind)

    @router.post(root + "/integrations")
    def register_integration(body: BoundedBody, session=Depends(require_action("platform.manage"))):
        return invoke(registered_protocols.register, session, bounded_json(body.value))

    @router.post(root + "/integrations/{endpoint_id}/revoke")
    def revoke_integration(endpoint_id: str, body: VersionBody, session=Depends(require_action("platform.manage"))):
        return invoke(registered_protocols.revoke, session, endpoint_id, body.expected_version, body.reason)

    @router.post(root + "/integrations/{endpoint_id}/discover")
    def discover(endpoint_id: str, session=Depends(require_action("tools.read"))):
        return invoke(registered_protocols.discover, session, endpoint_id)

    @router.post(root + "/integrations/{endpoint_id}/a2a-binding")
    def a2a_binding(endpoint_id: str, body: BoundedBody, session=Depends(require_action("platform.manage"))):
        from .a2a_http_binding import bind
        return invoke(bind, session, endpoint_id, body.value["graph_version_id"], body.value["plan_id"])

    @router.post(root + "/integrations/{endpoint_id}/tools/approve")
    def approve_tool(endpoint_id: str, body: BoundedBody, session=Depends(require_action("platform.manage"))):
        value = body.value
        return invoke(registered_protocols.approve_tool, session, endpoint_id, value["tool_name"], value["tool_digest"], value["expected_revision"])

    @router.post(root + "/integrations/{endpoint_id}/tools/withdraw")
    def withdraw_tool(endpoint_id: str, body: BoundedBody, session=Depends(require_action("platform.manage"))):
        value = body.value
        return invoke(registered_protocols.withdraw_tool, session, endpoint_id, value["tool_name"], value["tool_digest"], value["expected_revision"])

    @router.post(root + "/integrations/{endpoint_id}/tools/call")
    def call_tool(endpoint_id: str, body: BoundedBody, session=Depends(require_action("tools.read"))):
        value = bounded_json(body.value)
        return invoke(registered_protocols.call_tool, session, endpoint_id, value["tool_name"], value["tool_digest"], value["arguments"], value["idempotency_key"])

    @router.get(root + "/calls/{call_id}")
    def read_call(call_id: str, session=Depends(require_action("tools.read"))):
        return invoke(registered_protocols.read_call, session, call_id)

    @router.post(root + "/calls/{call_id}/cancel")
    def cancel_call(call_id: str, session=Depends(require_action("tools.read"))):
        return invoke(registered_protocols.cancel_call, session, call_id)

    @router.get(root + "/assets")
    def assets(security_domain_id: str, session=Depends(require_action("workspaces.read"))):
        return invoke(managed_inputs.list_assets, session, security_domain_id)

    @router.post(root + "/assets")
    def upload(body: ManagedInputBody, session=Depends(require_action("workspaces.write"))):
        return invoke(managed_inputs.upload, session, body.security_domain_id, body.filename, body.media_type, body.content_base64)

    @router.post(root + "/assets/{asset_id}/query")
    def query_asset(asset_id: str, body: InputQuestion, session=Depends(require_action("model_gateway.forward"))):
        return invoke(managed_inputs.query, session, asset_id, body.profile_id, body.question)

    @router.post(root + "/assets/{asset_id}/revoke")
    def revoke_asset(asset_id: str, body: VersionBody, session=Depends(require_action("workspaces.write"))):
        return invoke(managed_inputs.revoke, session, asset_id, body.expected_version)

    @router.get(root + "/executions/{execution_id}/progress")
    def execution_progress(execution_id: str, session=Depends(require_action("agents.operate"))):
        return invoke(agent_diagnostics.progress, session, execution_id)

    @router.post(root + "/framework/executions")
    def framework_execution(body: FrameworkExecutionBody, session=Depends(require_action("agents.operate"))):
        from . import framework_execution as service
        return invoke(service.enqueue, session, body.security_domain_id, body.agent_id,
                      body.messages, body.idempotency_key, body.reason)

    @router.post(root + "/executions/{execution_id}/cancel")
    def cancel_execution(execution_id: str, session=Depends(require_action("agents.operate"))):
        return invoke(agent_diagnostics.cancel, session, execution_id)

    @router.post(root + "/diagnostics")
    def diagnose(body: BoundedBody, session=Depends(require_action("platform.manage"))):
        return invoke(agent_diagnostics.run, session, body.value["security_domain_id"], body.value["check_kind"], body.value.get("resource_id", ""))

    @router.post(root + "/telemetry")
    def queue_telemetry(body: BoundedBody, session=Depends(require_action("platform.manage"))):
        return invoke(telemetry_delivery.queue, session, body.value["endpoint_id"], body.value["outbox_id"], body.value["trace_id"])

    @router.get(root + "/telemetry/{delivery_id}")
    def read_telemetry(delivery_id: str, session=Depends(require_action("platform.manage"))):
        return invoke(telemetry_delivery.read, session, delivery_id)

    from .edition_features import MODEL_RUNTIME_CONTEXT_ENABLED
    if MODEL_RUNTIME_CONTEXT_ENABLED:
        router.include_router(capacity_router)
    app.include_router(router)
