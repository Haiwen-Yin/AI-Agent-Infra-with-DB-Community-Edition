"""Append-only defect evidence and independent decisions on an existing Task."""
import json
from typing import Annotated, Literal

from pydantic import Field, StringConstraints, model_validator

from . import connection, context_merge, continuity_work, identity_api, lineage_api, task_origins
from .continuity_contracts import Contract, Identifier, Reason, Revision, content_digest
from .continuity_state import ContinuityConflict

Digest = Annotated[str, StringConstraints(pattern=r'^[0-9a-f]{64}$')]
Commit = Annotated[str, StringConstraints(pattern=r'^(?:[0-9a-f]{40}|[0-9a-f]{64})$')]
Version = Annotated[str, StringConstraints(pattern=r'^[0-9]+\.[0-9]+\.[0-9]+$')]


class StepEvidence(Contract):
    step_id: Identifier
    reference: Annotated[str, StringConstraints(min_length=1, max_length=500)]
    sha256: Digest


class Verification(Contract):
    target: Identifier
    track: Literal['SOURCE', 'FRESH', 'UPGRADE']
    package_sha256: Digest | None = None

    @model_validator(mode='after')
    def check_track(self):
        if (self.track == 'SOURCE') != (self.package_sha256 is None):
            raise ValueError('Installed verification requires an exact package digest')
        return self


class Regression(StepEvidence):
    target: Identifier
    track: Literal['SOURCE', 'FRESH', 'UPGRADE']
    package_sha256: Digest | None = None
    commit: Commit
    outcome: Literal['PASSED', 'FAILED', 'SKIPPED', 'BLOCKED', 'UNKNOWN']
    installation: Identifier | None = None

    @model_validator(mode='after')
    def check_track(self):
        if self.track == 'SOURCE':
            if self.package_sha256 is not None or self.installation is not None:
                raise ValueError('Source regression has no installation or archive')
        elif self.package_sha256 is None or self.installation is None:
            raise ValueError('Installation regression requires package and installation identities')
        return self


class Defect(Contract):
    defect_id: Identifier
    security_domain_id: Identifier
    affected_version: Version
    reproduction: StepEvidence
    duplicate_reports: Annotated[tuple[StepEvidence, ...], Field(max_length=16)] = ()
    spec_scenario: Annotated[str, StringConstraints(min_length=1, max_length=500)]
    spec_sha256: Digest
    fix: StepEvidence
    fix_commit: Commit
    required: Annotated[tuple[Verification, ...], Field(min_length=1, max_length=24)]
    regression: Annotated[tuple[Regression, ...], Field(max_length=48)] = ()

    @model_validator(mode='after')
    def scope_is_unambiguous(self):
        keys = {(record.target, record.track) for record in self.required}
        if len(keys) != len(self.required):
            raise ValueError('Each required target and track must be unique')
        if any((record.target, record.track) not in keys for record in self.regression):
            raise ValueError('Every regression belongs to a declared target and track')
        steps = (self.reproduction, self.fix, *self.duplicate_reports, *self.regression)
        if len({record.step_id for record in steps}) != len(steps):
            raise ValueError('Each distinct evidence observation requires its own Step')
        return self


class Record(Contract):
    expected_previous_digest: Digest | None = None
    evidence: Defect
    reason: Reason


class Close(Contract):
    expected_revision: Revision
    expected_digest: Digest
    reason: Reason


def _events(tx, task_id, action):
    return tx.query(
        "SELECT EVENT_ID,PRINCIPAL_ID,DETAIL_JSON FROM CX_SECURITY_EVENTS WHERE RESOURCE_TYPE='DEFECT_TASK' "
        "AND RESOURCE_ID=:task_id AND ACTION_NAME=:action_name AND OUTCOME='ALLOW' "
        "ORDER BY CREATED_AT DESC,EVENT_ID DESC" + identity_api._limit_clause('page_limit'),
        {'task_id': task_id, 'action_name': action, 'page_limit': 65})


def _detail(event):
    body = event['detail_json']
    return json.loads(body.read() if hasattr(body, 'read') else body)


def _authorize_domain(tx, actor, task, domain, *, write):
    continuity_work._authorize(tx, actor, domain, write=write)
    if not task_origins._domain_member(tx, task['agent_id'], domain):
        raise PermissionError('Task owner is outside the evidence domain')


def _steps(tx, task, evidence, *, check_status=False):
    expected = [(evidence.reproduction, 'SUCCESS'), (evidence.fix, 'SUCCESS')]
    expected.extend((item, None) for item in evidence.duplicate_reports)
    expected.extend((item, 'SUCCESS' if item.outcome == 'PASSED' else None) for item in evidence.regression)
    for item, status in sorted(expected, key=lambda entry: entry[0].step_id):
        row = tx.query_one("SELECT STATUS FROM TASK_STEPS WHERE STEP_ID=:step_id AND PLAN_ID=:plan_id"
            + (" FOR UPDATE" if check_status else ""),
            {'step_id': context_merge.native_id(item.step_id), 'plan_id': task['plan_id']})
        if not row or (check_status and status is not None and row['status'] != status):
            raise ContinuityConflict('STEP_EVIDENCE_UNAVAILABLE', 'A required Step or its passing result is unavailable')


def _latest(events):
    if not events:
        return None
    revisions = [_detail(event) for event in events]
    return max(revisions, key=lambda revision: revision['revision'])


def _verdict(evidence):
    last = {(item.target, item.track): item for item in evidence.regression}
    missing = []
    for required in evidence.required:
        record = last.get((required.target, required.track))
        if (not record or record.outcome != 'PASSED' or record.commit != evidence.fix_commit
                or record.package_sha256 != required.package_sha256):
            missing.append({'target': required.target, 'track': required.track})
    return missing


def record(actor, task_id, request):
    def perform(tx):
        identity_api._require(actor, 'tasks.write')
        continuity_work._lock_actor(tx, actor)
        task = lineage_api._read_task(tx, actor, task_id, lock=True)
        task_key = str(task['plan_id'])
        evidence = request.evidence
        _authorize_domain(tx, actor, task, evidence.security_domain_id, write=True)
        events = _events(tx, task_key, 'DEFECT_EVIDENCE_RECORDED')
        current = _latest(events)
        digest = content_digest(evidence)
        if current:
            previous = Defect.model_validate(current['evidence'])
            _authorize_domain(tx, actor, task, previous.security_domain_id, write=True)
            if digest == current['digest']:
                return {'digest': digest, 'revision': current['revision'], 'replayed': True}
            if (evidence.defect_id, evidence.security_domain_id, evidence.affected_version, evidence.reproduction) != (
                    previous.defect_id, previous.security_domain_id, previous.affected_version, previous.reproduction
            ) or (evidence.regression[:len(previous.regression)] != previous.regression
                  or evidence.duplicate_reports[:len(previous.duplicate_reports)] != previous.duplicate_reports):
                raise ContinuityConflict('DEFECT_HISTORY_CHANGED', 'Append observations to the original defect history')
            if not {(item.target, item.track) for item in previous.required}.issubset(
                    {(item.target, item.track) for item in evidence.required}):
                raise ContinuityConflict('DEFECT_SCOPE_CHANGED', 'Previously required scope remains part of review')
        if request.expected_previous_digest != (current['digest'] if current else None) or len(events) >= 64:
            raise ContinuityConflict('DEFECT_REVISION_CHANGED', 'Refresh the expected evidence revision')
        _steps(tx, task, evidence)
        detail = {'revision': current['revision'] + 1 if current else 1, 'digest': digest,
                  'evidence': evidence.model_dump(mode='json')}
        if len(json.dumps(detail, ensure_ascii=True).encode()) > 28_000:
            raise ValueError('Defect evidence exceeds its record limit')
        identity_api._audit_tx(tx, actor, 'DEFECT_EVIDENCE_RECORDED', 'DEFECT_TASK', task_key, 'ALLOW',
                               request.reason, detail=detail)
        return {'digest': digest, 'revision': detail['revision'], 'replayed': False}

    return connection.execute_transaction_callback(perform)


def inspect(actor, task_id, request=None):
    def perform(tx):
        if request:
            identity_api._require(actor, 'tasks.write')
            continuity_work._lock_actor(tx, actor)
        task = lineage_api._read_task(tx, actor, task_id, lock=request is not None)
        task_key = str(task['plan_id'])
        events = _events(tx, task_key, 'DEFECT_EVIDENCE_RECORDED')
        current = _latest(events)
        if current is None:
            return {'status': 'UNOBSERVED'}
        evidence = Defect.model_validate(current['evidence'])
        _authorize_domain(tx, actor, task, evidence.security_domain_id, write=request is not None)
        missing = _verdict(evidence)
        decisions = [_detail(event) for event in _events(tx, task_key, 'DEFECT_EVIDENCE_APPROVED')]
        approved = any((decision['revision'], decision['digest']) == (current['revision'], current['digest'])
                       for decision in decisions)
        if request:
            member = tx.query_one("SELECT MEMBERSHIP_TIER FROM CX_DOMAIN_MEMBERS "
                "WHERE SECURITY_DOMAIN_ID=:domain AND PRINCIPAL_ID=:actor",
                {'domain': evidence.security_domain_id, 'actor': actor})
            if (not member or member['membership_tier'] not in {'OWNER', 'ADMIN'}
                    or actor == task['agent_id'] or any(event['principal_id'] == actor for event in events)):
                raise PermissionError('An independent domain administrator must review the defect')
            if (request.expected_revision, request.expected_digest) != (current['revision'], current['digest']) or missing:
                raise ContinuityConflict('DEFECT_EVIDENCE_INCOMPLETE', 'Review requires current passing evidence on every declared target')
            _steps(tx, task, evidence, check_status=True)
            if not approved:
                identity_api._audit_tx(tx, actor, 'DEFECT_EVIDENCE_APPROVED', 'DEFECT_TASK', task_key, 'ALLOW',
                                       request.reason, detail={'revision': current['revision'], 'digest': current['digest']})
                approved = True
        return {**current, 'status': 'APPROVED' if approved else 'PENDING_REVIEW', 'missing': missing}

    return connection.execute_transaction_callback(perform)
