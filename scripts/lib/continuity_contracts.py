"""Typed contracts shared by continuity HTTP, Agent and database services.

These models validate structure, never authority. A source reference is a
locator; every resolver must separately authorize the current reader.
"""
from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
import hashlib
import json
import unicodedata
from typing import Annotated, Literal, Any

from pydantic import BaseModel, ConfigDict, Field, StrictInt, StrictBool, StringConstraints, field_validator, model_validator

Identifier = Annotated[str, StringConstraints(strict=True, strip_whitespace=True, min_length=1, max_length=128)]
Text = Annotated[str, StringConstraints(strict=True, strip_whitespace=True, min_length=1, max_length=4000)]
Reason = Annotated[str, StringConstraints(strict=True, strip_whitespace=True, min_length=1, max_length=1000)]
Revision = Annotated[StrictInt, Field(ge=1)]


class Contract(BaseModel):
    model_config = ConfigDict(extra='forbid', frozen=True)


class Family(str, Enum):
    MEMORY = 'MEMORY'
    KNOWLEDGE = 'KNOWLEDGE'
    EXPERIENCE = 'EXPERIENCE'
    SKILL = 'SKILL'
    HANDOFF = 'HANDOFF'
    HANDOFF_OUTCOME = 'HANDOFF_OUTCOME'
    TASK = 'TASK'
    GRAPH = 'GRAPH'
    DB4A2A = 'DB4A2A'
    AUDIT = 'AUDIT'
    WORKING_NOTE = 'WORKING_NOTE'
    SOURCE = 'SOURCE'


class SourceRef(Contract):
    family: Family
    entity_id: Identifier
    revision_id: Identifier
    content_digest: Annotated[str, StringConstraints(pattern=r'^[0-9a-f]{64}$')]


class ToolInvocation(Contract):
    security_domain_id: Identifier
    arguments: dict[str, Any] = Field(default_factory=dict)
    timeout: Annotated[StrictInt, Field(ge=1, le=120)] = 30
    reason: Reason
    idempotency_key: Identifier

    @field_validator('arguments')
    @classmethod
    def bounded_arguments(cls, value):
        if len(json.dumps(value,ensure_ascii=False,allow_nan=False).encode('utf-8'))>65536:
            raise ValueError('Tool arguments exceed the supported size')
        return value


class Criterion(Contract):
    criterion_id: Identifier
    description: Text
    verification: Text


class WorkContent(Contract):
    objective: Text
    criteria: Annotated[tuple[Criterion, ...], Field(min_length=1, max_length=100)]
    constraints: Annotated[tuple[Text, ...], Field(max_length=100)] = ()
    sources: Annotated[tuple[SourceRef, ...], Field(max_length=100)] = ()

    @model_validator(mode='after')
    def unique_criteria(self):
        keys = [item.criterion_id for item in self.criteria]
        if len(set(keys)) != len(keys):
            raise ValueError('criterion IDs must be unique')
        return self


class NewWork(Contract):
    security_domain_id: Identifier
    owner_principal_id: Identifier
    workspace_id: Identifier | None = None
    task_id: Identifier | None = None
    graph_run_id: Identifier | None = None
    content: WorkContent
    reason: Reason
    idempotency_key: Identifier


class WorkRevision(Contract):
    expected_version: Revision
    content: WorkContent
    reason: Reason
    idempotency_key: Identifier


class WorkStateChange(Contract):
    expected_version: Revision
    status: Literal['IN_PROGRESS', 'BLOCKED', 'COMPLETED', 'CANCELLED', 'EXPIRED']
    reason: Reason
    idempotency_key: Identifier


class NextAction(Contract):
    action_id: Identifier
    description: Text
    responsible_principal_id: Identifier
    prerequisites: Annotated[tuple[Text, ...], Field(max_length=30)] = ()
    acceptance: Text


class HandoffContent(Contract):
    summary: Text
    decisions: Annotated[tuple[Text, ...], Field(max_length=100)] = ()
    constraints: Annotated[tuple[Text, ...], Field(max_length=100)] = ()
    evidence: Annotated[tuple[SourceRef, ...], Field(max_length=100)] = ()
    next_actions: Annotated[tuple[NextAction, ...], Field(min_length=1, max_length=100)]
    open_questions: Annotated[tuple[Text, ...], Field(max_length=100)] = ()
    risks_and_blockers: Annotated[tuple[Text, ...], Field(max_length=100)] = ()

    @model_validator(mode='after')
    def unique_actions(self):
        keys = [item.action_id for item in self.next_actions]
        if len(set(keys)) != len(keys):
            raise ValueError('action IDs must be unique')
        return self


class NewHandoff(Contract):
    expected_work_version: Revision
    recipient_principal_id: Identifier
    sender_instance_id: Identifier | None = None
    recipient_instance_id: Identifier | None = None
    kind: Literal['HUMAN_TO_AGENT', 'AGENT_TO_AGENT', 'AGENT_TO_HUMAN', 'WORKER_REPLACEMENT']
    content: HandoffContent
    resume_checkpoint: SourceRef | None = Field(default=None, exclude_if=lambda value: value is None)
    expires_at: datetime
    reason: Reason
    idempotency_key: Identifier

    @field_validator('expires_at')
    @classmethod
    def explicit_timezone(cls, value):
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError('expires_at must include a timezone')
        return value.astimezone(timezone.utc)


class HandoffDecision(Contract):
    expected_version: Revision
    expected_revision_no: Revision
    decision: Literal['ACKNOWLEDGED', 'REJECTED', 'IN_PROGRESS']
    expected_checkpoint_digest: Annotated[str, StringConstraints(pattern=r'^[0-9a-f]{64}$')] | None = Field(
        default=None, exclude_if=lambda value: value is None)
    reason: Reason
    idempotency_key: Identifier


class HandoffRevision(Contract):
    expected_version: Revision
    expected_revision_no: Revision
    expected_work_version: Revision
    content: HandoffContent
    reason: Reason
    idempotency_key: Identifier


class HandoffOutcome(Contract):
    expected_version: Revision
    expected_revision_no: Revision
    result: Literal['COMPLETED', 'BLOCKED', 'FAILED']
    summary: Text
    satisfied_criteria: Annotated[tuple[Identifier, ...], Field(max_length=100)] = ()
    evidence: Annotated[tuple[SourceRef, ...], Field(max_length=100)] = ()
    reason: Reason
    idempotency_key: Identifier


class KnowledgeRetrievalScope(Contract):
    product: Identifier | None = None
    version: Identifier | None = None
    as_of: datetime | None = None
    decision_statuses: tuple[Literal['CURRENT', 'PROPOSED', 'REJECTED', 'SUPERSEDED', 'HISTORICAL'], ...] = Field(default=(), max_length=5)

    @field_validator('as_of', mode='before')
    @classmethod
    def explicit_instant(cls, value):
        if value is not None and not isinstance(value, (str, datetime)):
            raise ValueError('An applicability instant must be an explicit datetime')
        return value

    @field_validator('as_of')
    @classmethod
    def timezone_required(cls, value):
        if value is not None and (value.tzinfo is None or value.utcoffset() is None):
            raise ValueError('An applicability instant requires an explicit timezone')
        return value

    @field_validator('decision_statuses')
    @classmethod
    def unique_decisions(cls, values):
        return tuple(dict.fromkeys(values))


class PreparationScope(Contract):
    """Additional reuse boundaries, never credentials or task authorization."""
    turn_id: Identifier
    branch_id: Identifier


class AssemblyRequest(Contract):
    request_id: Identifier
    security_domain_id: Identifier
    work_contract_id: Identifier | None = None
    handoff_id: Identifier | None = None
    sources: Annotated[tuple[SourceRef, ...], Field(max_length=100)] = ()
    mandatory_sources: Annotated[tuple[SourceRef, ...], Field(max_length=100)] = ()
    query_text: Annotated[str, StringConstraints(strict=True, max_length=4000)] = ''
    knowledge_retrieval: Literal['hybrid'] | None = Field(default=None, exclude_if=lambda value: value is None)
    applicability: KnowledgeRetrievalScope | None = Field(default=None, exclude_if=lambda value: value is None)
    allow_preparation_reuse: StrictBool = Field(default=False, exclude_if=lambda value: not value)
    reuse_assembly_id: Identifier | None = Field(default=None, exclude_if=lambda value: value is None)
    reuse_scope: PreparationScope | None = Field(default=None, exclude_if=lambda value: value is None)
    context_window: Annotated[StrictInt, Field(ge=1, le=1000000)] | None = None
    output_reserve: Annotated[StrictInt, Field(ge=0, le=999999)] = 0
    system_text: Annotated[str, StringConstraints(strict=True, max_length=16000)] = ''
    tool_text: Annotated[str, StringConstraints(strict=True, max_length=16000)] = ''
    model_name: Annotated[str, StringConstraints(strict=True, max_length=200)] = ''
    byte_budget: Annotated[StrictInt, Field(ge=1, le=1048576)] = 1048576
    allow_partial: StrictBool = False
    token_budget: Annotated[StrictInt, Field(ge=1, le=131072)] = 4096
    entry_limit: Annotated[StrictInt, Field(ge=0, le=100)] = 20
    ttl_seconds: Annotated[StrictInt, Field(ge=30, le=3600)] = 300
    purpose: Reason
    idempotency_key: Identifier

    @model_validator(mode='after')
    def knowledge_query(self):
        if self.knowledge_retrieval is not None and (not self.query_text.strip() or len(self.query_text)>2000):
            raise ValueError('Hybrid Knowledge context needs an explicit query of at most 2000 characters')
        if self.reuse_assembly_id is not None and not self.allow_preparation_reuse:
            raise ValueError('Preparation reuse requires explicit opt-in')
        if self.reuse_scope is not None and not (self.allow_preparation_reuse and self.work_contract_id):
            raise ValueError('Turn-scoped preparation requires opt-in and a work contract')
        return self


class MemoryProposal(Contract):
    family: Literal['MEMORY']
    title: Text
    body: Text
    memory_type: Literal['EPISODIC', 'FACT', 'PREFERENCE', 'DECISION', 'PROCEDURAL']


class KnowledgeProposal(Contract):
    family: Literal['KNOWLEDGE']
    title: Text
    body: Text


class ExperienceProposal(Contract):
    family: Literal['EXPERIENCE']
    title: Text
    problem: Text = Field(description=(
        'Describe the problem evidenced by the sources; label an inferred need or generalized scenario '
        'as a proposal, not an observed event.'))
    solution: Text = Field(description=(
        'Separate source-recorded actions from proposed steps. Do not infer an implemented method, '
        'determinism or absence of side effects from trigger, strategy or status labels.'))
    validation: Text = Field(description=(
        'Report only validation and outcomes evidenced by the sources. If absent, state that they are '
        'unverified and describe proposed checks without implying they ran.'))
    applicability: Text = Field(description=(
        'Describe evidenced scope and conditional reuse. Broader applications are suggestions, not '
        'proof of applicability, successful execution or validated results.'))


class OutcomeContent(Contract):
    outcome_id: Identifier
    handoff_id: Identifier
    revision_no: Revision
    submitted_by: Identifier
    result: Literal['COMPLETED','BLOCKED','FAILED']
    summary: Text
    evidence: tuple[SourceRef,...]
    satisfied_criteria: tuple[Identifier,...]


class OutcomeProposal(Contract):
    expected_outcome_id: Identifier
    expected_digest: Annotated[str, StringConstraints(pattern=r'^[0-9a-f]{64}$')]
    content: ExperienceProposal
    reason: Reason
    idempotency_key: Identifier


class SkillProposal(Contract):
    family: Literal['SKILL']
    title: Text
    instructions: Text
    input_contract: Text
    output_contract: Text
    required_actions: Annotated[tuple[Identifier, ...], Field(max_length=100)] = ()


Proposal = Annotated[MemoryProposal | KnowledgeProposal | ExperienceProposal | SkillProposal, Field(discriminator='family')]


class SourcePassage(Contract):
    """A range in one immutable Source snapshot."""
    source: SourceRef
    start_line: Annotated[StrictInt, Field(ge=1, le=1000000)]
    end_line: Annotated[StrictInt, Field(ge=1, le=1000000)]

    @model_validator(mode='after')
    def validate_range(self):
        if self.source.family != Family.SOURCE:
            raise ValueError('A passage requires a text Source snapshot')
        if not self.start_line <= self.end_line < self.start_line + 120:
            raise ValueError('A passage must cover between one and 120 lines')
        return self


class CodeGraphQuery(Contract):
    security_domain_id: Identifier
    source_ids: Annotated[tuple[Identifier, ...], Field(min_length=1, max_length=4)]
    previous_source_id: Identifier | None = None
    include_lineage: StrictBool = False
    adapter: Literal['pg', 'oracle', 'yashandb'] | None = None
    symbol: Identifier | None = None
    depth: Annotated[StrictInt, Field(ge=0, le=4)] = 2
    limit: Annotated[StrictInt, Field(ge=1, le=80)] = 24
    byte_budget: Annotated[StrictInt, Field(ge=1, le=65536)] = 8192
    token_budget: Annotated[StrictInt, Field(ge=1, le=65536)] = 8192

    @model_validator(mode='after')
    def validate_comparison(self):
        if len(set(self.source_ids)) != len(self.source_ids) or self.previous_source_id in self.source_ids:
            raise ValueError('Provide distinct repository snapshots')
        if not self.symbol and not self.previous_source_id:
            raise ValueError('Provide a symbol or a comparison snapshot')
        return self


class SourcePassageRead(Contract):
    security_domain_id: Identifier
    passage: SourcePassage
    expected_digest: Annotated[str, StringConstraints(pattern=r'^[0-9a-f]{64}$')]


class KnowledgeIntake(Contract):
    """Declared applicability, never inferred from ingestion time or a manual."""
    purpose: Text | None = None
    source_locator: Text | None = None
    source_passage: SourcePassage | None = Field(default=None, exclude_if=lambda value: value is None)
    responsible_principal_id: Identifier | None = None
    subject: Annotated[str, StringConstraints(strict=True, strip_whitespace=True, min_length=1, max_length=256)] | None = None
    applicable_product: Identifier | None = None
    applicable_version: Identifier | None = None
    effective_from: datetime | None = None
    effective_until: datetime | None = None
    classification: Literal['PUBLIC', 'INTERNAL', 'CONFIDENTIAL', 'RESTRICTED'] | None = None
    audience: Literal['PRINCIPAL_PRIVATE', 'DOMAIN', 'ORGANIZATION', 'PUBLIC'] | None = None
    decision_status: Literal['CURRENT', 'PROPOSED', 'REJECTED', 'SUPERSEDED', 'HISTORICAL'] = 'PROPOSED'

    @field_validator('effective_from', 'effective_until')
    @classmethod
    def explicit_timezone(cls, value):
        return NewHandoff.explicit_timezone(value) if value is not None else None

    @model_validator(mode='after')
    def valid_interval(self):
        if self.effective_until and (not self.effective_from or self.effective_until <= self.effective_from):
            raise ValueError('Effective end requires a later time than effective start')
        return self


class LearningDiscovery(Contract):
    role: Literal['HUMAN', 'ADMIN', 'AGENT'] | None = None
    goal: Literal['onboarding', 'collaboration', 'access', 'tasks', 'workflow', 'knowledge', 'memory',
                  'integration', 'capabilities', 'handoff', 'answers', 'recovery', 'models'] | None = None


class LearningRead(Contract):
    expected_digest: Annotated[str, StringConstraints(pattern=r'^[0-9a-f]{64}$')]


class NewCandidate(Contract):
    security_domain_id: Identifier
    content: Proposal
    sources: Annotated[tuple[SourceRef, ...], Field(min_length=1, max_length=100)]
    replaces: SourceRef | None = None
    reason: Reason
    idempotency_key: Identifier
    # Absent intake must preserve exact historical request/content digests.
    intake: KnowledgeIntake | None = Field(default=None, exclude_if=lambda value: value is None)

    @model_validator(mode='after')
    def replacement_family(self):
        if self.replaces and self.replaces.family.value != self.content.family:
            raise ValueError('replacement must belong to the same artifact family')
        if self.intake is not None and self.content.family != 'KNOWLEDGE':
            raise ValueError('Knowledge intake belongs to Knowledge candidates')
        return self


class CandidateReview(Contract):
    expected_version: Revision
    expected_digest: Annotated[str, StringConstraints(pattern=r'^[0-9a-f]{64}$')]
    decision: Literal['APPROVED', 'REJECTED']
    reason: Reason
    idempotency_key: Identifier


class CandidatePayload(Contract):
    content: Proposal
    sources: Annotated[tuple[SourceRef, ...], Field(min_length=1, max_length=100)]
    replaces: SourceRef | None = None
    intake: KnowledgeIntake | None = Field(default=None, exclude_if=lambda value: value is None)


class CandidateRevision(NewCandidate):
    expected_version: Revision


class CandidatePromotion(Contract):
    expected_version: Revision
    expected_digest: Annotated[str, StringConstraints(pattern=r'^[0-9a-f]{64}$')]
    reason: Reason
    idempotency_key: Identifier


class NewPublication(Contract):
    source: SourceRef
    target_security_domain_id: Identifier
    purpose: Reason
    classification: Literal['PUBLIC', 'INTERNAL', 'CONFIDENTIAL', 'RESTRICTED']
    expires_at: datetime
    reason: Reason
    idempotency_key: Identifier

    @field_validator('expires_at')
    @classmethod
    def explicit_timezone(cls, value):
        return NewHandoff.explicit_timezone(value)


class PublicationRevocation(Contract):
    expected_version: Revision
    reason: Reason
    idempotency_key: Identifier


class ArtifactRetirement(Contract):
    source: SourceRef
    expected_version: Revision
    reason: Reason
    idempotency_key: Identifier

    @model_validator(mode='after')
    def formal_family(self):
        if self.source.family.value not in {'MEMORY','KNOWLEDGE','EXPERIENCE','SKILL'}:
            raise ValueError('Only formal artifact families can be retired')
        return self


class DiagnosticCheck(Contract):
    check_code: Identifier
    status: Literal['PASS', 'FAIL', 'UNAVAILABLE', 'UNOBSERVED']
    observed: StrictBool
    detail_code: Identifier
    evidence: Annotated[tuple[SourceRef, ...], Field(max_length=20)] = ()

    @model_validator(mode='after')
    def observation_required(self):
        if self.status in {'PASS', 'FAIL'} and not self.observed:
            raise ValueError('an unexecuted check cannot pass or fail')
        if self.status == 'UNOBSERVED' and self.observed:
            raise ValueError('UNOBSERVED cannot claim an observation')
        return self


DiagnosticCode=Literal['PRINCIPAL','DOMAIN','DATABASE','SOURCE_ACCESS','CONTEXT_INPUT','INSTANCE','SKILL_DELIVERY','ENTRYPOINT_PARITY']


class CapabilitiesRequest(Contract):
    security_domain_id: Identifier


class InventoryPage(Contract):
    cursor: Identifier | None = None
    limit: Annotated[StrictInt,Field(ge=1,le=100)] = 50


class InventoryRequest(InventoryPage):
    security_domain_id: Identifier


class NewDiagnosticRun(Contract):
    request_id: Identifier
    security_domain_id: Identifier
    checks: Annotated[tuple[DiagnosticCode, ...], Field(min_length=1,max_length=8)] = ('PRINCIPAL','DOMAIN','DATABASE','SOURCE_ACCESS','CONTEXT_INPUT','INSTANCE','SKILL_DELIVERY','ENTRYPOINT_PARITY')
    sources: Annotated[tuple[SourceRef, ...], Field(max_length=100)] = ()
    assembly_id: Identifier | None = None
    instance_id: Identifier | None = None
    distribution_id: Identifier | None = None
    purpose: Reason
    idempotency_key: Identifier

    @model_validator(mode='after')
    def unique_checks(self):
        if len(set(self.checks))!=len(self.checks):
            raise ValueError('diagnostic checks must be unique')
        return self


def canonical_content(value: Contract) -> str:
    """Portable JSON for exact-version hashing; list order is meaningful."""
    def normalize(item):
        if isinstance(item, str):
            return unicodedata.normalize('NFC', item)
        if isinstance(item, list):
            return [normalize(child) for child in item]
        if isinstance(item, dict):
            return {key: normalize(child) for key, child in item.items()}
        return item
    return json.dumps(normalize(value.model_dump(mode='json')), ensure_ascii=True,
                      sort_keys=True, separators=(',', ':'), allow_nan=False)


def content_digest(value: Contract) -> str:
    return hashlib.sha256(canonical_content(value).encode('utf-8')).hexdigest()


def request_digest(actor: str, operation: str, value: Contract) -> str:
    """Bind retries to actor, operation and exact validated request content."""
    payload = json.dumps([actor, operation, canonical_content(value)], ensure_ascii=True, separators=(',', ':'))
    return hashlib.sha256(payload.encode('utf-8')).hexdigest()
