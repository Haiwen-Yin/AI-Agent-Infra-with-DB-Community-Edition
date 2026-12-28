"""Explicit, scoped extraction from a reviewed work note into a pending candidate."""
import json
from typing import Annotated, Literal

from pydantic import Field, StrictInt, StringConstraints, model_validator

from . import connection, continuity_candidates as candidates, continuity_notes as notes
from . import continuity_work as work, identity_api, memory_lifecycle as memory
from .agent_extension_contracts import digest
from .continuity_contracts import Contract, Identifier, NewCandidate, Reason, Revision
from .continuity_state import ContinuityConflict, ContinuityError


class Scope(Contract):
    security_domain_id: Identifier
    scope: Literal['PERSONAL', 'PROJECT', 'TEAM']
    workspace_id: Identifier | None = None

    @model_validator(mode='after')
    def project_only(self):
        if (self.scope == 'PROJECT') != bool(self.workspace_id):
            raise ValueError('Only a project rule requires a workspace')
        return self


class Rule(Contract):
    note_type: Literal['FINDING', 'VALIDATION', 'REJECTED_APPROACH']
    memory_type: Literal['EPISODIC', 'FACT', 'PREFERENCE', 'DECISION', 'PROCEDURAL']
    max_chars: Annotated[StrictInt, Field(ge=1, le=4000)]


class Update(Scope):
    expected_version: Annotated[StrictInt, Field(ge=0)]
    reason: Reason
    rule: Rule | None = None
    restore_version: Revision | None = None
    operation: Literal['BIND', 'REVOKE', 'ROLLBACK']

    @model_validator(mode='after')
    def exact_operation(self):
        if ((self.operation == 'BIND') != bool(self.rule)
                or (self.operation == 'ROLLBACK') != bool(self.restore_version)):
            raise ValueError('Specify only the fields needed for this operation')
        return self


class Preview(Scope):
    expected_version: Revision
    note_id: Identifier


class Submit(Preview):
    preview_digest: Annotated[str, StringConstraints(pattern='^[0-9a-f]{64}$')]
    idempotency_key: Identifier
    reason: Reason


def _scope(tx, actor, request, *, change=False):
    domain = request.security_domain_id
    work._authorize(tx, actor, domain, write=change)
    action = 'memory.write' if change else 'memory.read'
    if identity_api.effective_access(actor, action, resource={'security_domain_id': domain}).get('decision') != 'ALLOW':
        raise PermissionError('Memory policy unavailable')
    subject = actor
    if request.scope != 'PERSONAL':
        subject = domain
        if change and not tx.query_one(
                "SELECT PRINCIPAL_ID FROM CX_DOMAIN_MEMBERS WHERE SECURITY_DOMAIN_ID=:domain "
                "AND PRINCIPAL_ID=:actor AND STATUS='ACTIVE' AND MEMBERSHIP_TIER IN ('OWNER','ADMIN') "
                "AND (VALID_UNTIL IS NULL OR VALID_UNTIL>CURRENT_TIMESTAMP)", dict(domain=domain, actor=actor)):
            raise PermissionError('Shared policy changes require domain administration')
    if request.scope == 'PROJECT':
        from .continuity_execution_links import authorize
        subject = request.workspace_id
        authorize(tx, actor, domain, 'WORKSPACE', subject)
        native_id = getattr(connection, 'normalize_execution_reference', lambda _, value: value)('WORKSPACE', subject)
        if not tx.query_one("SELECT WORKSPACE_ID FROM WORKSPACES WHERE WORKSPACE_ID=:ws "
                            "AND WORKSPACE_TYPE='PROJECT' AND STATUS='ACTIVE'", dict(ws=native_id)):
            raise PermissionError('Project unavailable')
    # Serialize shared edits and candidate submission against the same domain.
    if change or isinstance(request, Submit):
        if not tx.query_one("SELECT SECURITY_DOMAIN_ID FROM CX_SECURITY_DOMAINS "
                            "WHERE SECURITY_DOMAIN_ID=:domain AND STATUS='ACTIVE' FOR UPDATE", dict(domain=domain)):
            raise PermissionError('Inactive policy domain')
    return 'EXTRACT-' + digest([domain, request.scope, subject]) + '-'


def _history(tx, prefix, revision=None):
    if revision is None:
        sql = "POLICY_NAME LIKE :pattern ORDER BY POLICY_NAME DESC" + identity_api._limit_clause('lim')
        params = dict(pattern=prefix+'%', lim=20)
    else:
        sql = "POLICY_NAME=:policy_name"
        params = dict(policy_name=prefix + f'{revision:012d}')
    rows = tx.query("SELECT POLICY_ID,POLICY_NAME,POLICY_JSON,POLICY_VERSION,CREATED_AT FROM CX_MEMORY_POLICIES WHERE " +
                    sql, params)
    items = []
    for row in rows:
        raw = row['policy_json']
        value = json.loads(raw.read() if hasattr(raw, 'read') else raw)
        version = int(row['policy_version'])
        if (row['policy_name'] != prefix + f'{version:012d}' or
                row['policy_id'] != 'EP-' + digest([row['policy_name'], value])):
            raise ContinuityError('INTEGRITY_ERROR', 'Memory rule history failed validation')
        items.append(dict(value, version=version, policy_id=row['policy_id'], created_at=row['created_at']))
    return items


def history(actor, request: Scope):
    def perform(tx):
        items = _history(tx, _scope(tx, actor, request))
        return dict(version=items[0]['version'] if items else 0, items=items)
    return connection.execute_transaction_callback(perform)


def update(actor, request: Update):
    def perform(tx):
        prefix = _scope(tx, actor, request, change=True)
        items = _history(tx, prefix)
        version = items[0]['version'] if items else 0
        if request.expected_version != version:
            raise ContinuityConflict('STALE_VERSION', 'Memory policy changed')
        rule = request.rule
        if request.operation == 'ROLLBACK':
            prior = _history(tx, prefix, request.restore_version)
            if not prior or request.restore_version >= version or not prior[0]['rule']:
                raise ValueError('Select a previous bound rule')
            rule = Rule.model_validate(prior[0]['rule'])
        elif request.operation == 'REVOKE' and (not items or not items[0]['rule']):
            raise ContinuityConflict('INVALID_TRANSITION', 'No active rule')
        value = dict(scope=request.scope, operation=request.operation, restore_version=request.restore_version,
                     rule=rule.model_dump() if rule else None)
        name = prefix + f'{version+1:012d}'
        policy_id = 'EP-' + digest([name, value])
        tx.execute("INSERT INTO CX_MEMORY_POLICIES(POLICY_ID,POLICY_NAME,POLICY_VERSION,POLICY_JSON,STATUS,CREATED_BY) "
                   "VALUES(:pid,:pname,:revision,:payload,:state,:actor)",
                   dict(pid=policy_id, pname=name, revision=str(version+1), payload=json.dumps(value),
                        state='ACTIVE' if rule else 'REVOKED', actor=actor))
        identity_api._audit_tx(tx, actor, 'MEMORY_POLICY_' + request.operation, 'MEMORY_POLICY',
                               policy_id, 'ALLOW', request.reason)
        return dict(version=version+1, policy_id=policy_id)
    return connection.execute_transaction_callback(perform)


def _preview(tx, actor, request):
    domain = request.security_domain_id
    candidates._authority(tx, actor, domain, 'MEMORY')
    items = _history(tx, _scope(tx, actor, request))
    if not items or not items[0]['rule'] or items[0]['version'] != request.expected_version:
        raise ContinuityConflict('STALE_VERSION', 'Select a current active rule')
    rule = Rule.model_validate(items[0]['rule'])
    note = notes._read_note(tx, actor, request.note_id, consume=True)
    if note['security_domain_id'] != domain:
        raise PermissionError('Note domain unavailable')
    if request.scope == 'PROJECT' and not tx.query_one(
            "SELECT ENTITY_ID FROM CX_WORK_EXECUTION_LINKS WHERE WORK_CONTRACT_ID=:work "
            "AND LINK_KIND='WORKSPACE' AND ENTITY_ID=:ws", dict(work=note['work_contract_id'], ws=request.workspace_id)):
        raise PermissionError('Note project unavailable')
    content = note['content']
    if (content['note_type'] != rule.note_type or len(content['body']) > rule.max_chars
            or len(content['title']) > 500
            or memory.inspect_ingestion(content['title'] + '\n' + content['body'])['quarantine_recommended']):
        raise ContinuityConflict('INELIGIBLE_NOTE', 'The note does not meet the current extraction policy')
    source = dict(family='WORKING_NOTE', entity_id=request.note_id, revision_id=str(note['revision_no']),
                  content_digest=note['content_digest'])
    proposal = dict(family='MEMORY', title=content['title'], body=content['body'], memory_type=rule.memory_type)
    result = dict(policy_id=items[0]['policy_id'], scope=request.scope,
                  version=request.expected_version, source=source, content=proposal)
    return dict(result, preview_digest=digest([actor, result]))


def preview(actor, request: Preview):
    return connection.execute_transaction_callback(lambda tx: _preview(tx, actor, request))


def submit(actor, request: Submit):
    def perform(tx):
        result = _preview(tx, actor, request)
        if result['preview_digest'] != request.preview_digest:
            raise ContinuityConflict('STALE_VERSION', 'Preview the current note again')
        reason = f"{request.scope} {result['policy_id']} v{result['version']} {request.reason}"
        if len(reason) > 1000:
            raise ValueError('Shorten the proposal reason')
        candidate = candidates._create_candidate(tx, actor, NewCandidate(
            security_domain_id=request.security_domain_id, content=result['content'], sources=[result['source']],
            reason=reason, idempotency_key=request.idempotency_key))
        return dict(candidate, scope=request.scope, policy_id=result['policy_id'], policy_version=result['version'])
    return connection.execute_transaction_callback(perform)
