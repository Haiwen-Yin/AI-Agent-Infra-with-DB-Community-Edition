"""Versioned workspace locators. Only existing work and native grants confer access."""
from typing import Annotated, Literal

from pydantic import Field, StrictInt, StringConstraints

from . import connection, continuity_bindings, continuity_notes, continuity_work as work, identity_api
from .continuity_contracts import Contract, Identifier, Reason, Revision
from .continuity_state import ContinuityConflict

Digest = Annotated[str, StringConstraints(pattern=r'^[0-9a-f]{64}$')]


class Locator(Contract):
    tree_digest: Digest
    scope: Literal['PERSONAL', 'SHARED']


class Destination(Contract):
    branch_id: Identifier
    note_id: Identifier
    note_revision: Revision
    note_digest: Digest


class Change(Locator):
    expected_version: Annotated[StrictInt, Field(ge=0)]
    expected_work_version: Revision
    destination: Destination | None
    reason: Reason


def _locked_work(tx, actor, work_id, *, write):
    work._lock_actor(tx, actor)
    root = tx.query_one("SELECT SECURITY_DOMAIN_ID FROM CX_WORK_CONTRACTS "
                        "WHERE WORK_CONTRACT_ID=:work FOR UPDATE", {'work': work_id})
    if not root:
        raise PermissionError('Worktree unavailable')
    domain = root['security_domain_id']
    transport = continuity_bindings._transport.get()
    if transport is not None:
        from .agent_gateway_api import _authenticate_access_token_digest
        action = 'workspaces.write' if write else 'workspaces.read'
        current = _authenticate_access_token_digest(transport['token_digest'], actor, transport['instance_id'],
            action, operation=action, query_one=tx.query_one)
        if (not current or current['security_domain_id'] != domain
                or int(current['fencing_token']) != int(transport['fencing_token'])):
            raise PermissionError('Worktree instance unavailable')
    if write:
        work._authorize(tx, actor, domain, write=True)
    record = work._read_work(tx, actor, work_id)
    links = {row['link_kind']: row for row in record['execution_links']}
    if not {'TASK', 'WORKSPACE'} <= links.keys():
        raise PermissionError('Worktree requires a linked workspace and task')
    return record, links


def _target(tx, actor, record, links, destination):
    if record['status'] not in ('OPEN', 'IN_PROGRESS', 'BLOCKED'):
        raise ContinuityConflict('TERMINAL_WORK', 'Work is closed')
    work_id = record['work_contract_id']
    from .continuity_handoff import require_reconciled_task
    require_reconciled_task(tx, work_id)
    workspace = links['WORKSPACE']['entity_id']
    task = links['TASK']['entity_id']
    branch = destination.branch_id
    state = 'BRANCH_STATUS'
    if connection.DATABASE_DIALECT in ('pg', 'postgresql'):
        workspace = connection.normalize_execution_reference('WORKSPACE', workspace)
        task = connection.normalize_execution_reference('TASK', task)
        branch = connection.normalize_execution_reference('WORKSPACE', branch)
        state = 'STATUS'
    if not tx.query_one("SELECT WORKSPACE_ID FROM WORKSPACES WHERE WORKSPACE_ID=:workspace "
                        "AND WORKSPACE_TYPE='PROJECT' AND STATUS='ACTIVE' FOR UPDATE", dict(workspace=workspace)):
        raise PermissionError('Project workspace unavailable')
    plans = tx.query("SELECT BRANCH_ID,STATUS,AGENT_ID FROM TASK_PLANS WHERE PLAN_ID=:plan FOR UPDATE", dict(plan=task))
    if (len(plans) != 1 or plans[0]['status'] not in ('PENDING', 'RUNNING', 'BLOCKED')
            or plans[0]['agent_id'] != links['TASK']['source_principal_id']
            or plans[0].get('branch_id') not in (None, branch)):
        raise PermissionError('Task branch unavailable')
    active = tx.query_one("SELECT AGENT_ID FROM CONTEXT_BRANCHES WHERE WORKSPACE_ID=:workspace "
                          "AND BRANCH_ID=:branch AND " + state + "='ACTIVE' FOR UPDATE",
                          dict(workspace=workspace, branch=branch))
    if not active or active.get('agent_id') not in (None, links['TASK']['source_principal_id']):
        raise PermissionError('Worktree branch unavailable')
    note = continuity_notes._read_note(tx, actor, destination.note_id, destination.note_revision, consume=True)
    if (note['work_contract_id'] != work_id or note['security_domain_id'] != record['security_domain_id']
            or note['content_digest'] != destination.note_digest
            or int(note['current_revision_no']) != destination.note_revision
            or note['content']['note_type'] != 'NEXT_ACTION'):
        raise ContinuityConflict('STALE_CHECKPOINT', 'Select a current next-action checkpoint')
    return note['content']


def _latest(tx, actor, work_id, locator):
    params = dict(work=work_id, tree=locator.tree_digest,
                  scope_key='SHARED' if locator.scope == 'SHARED' else 'PERSONAL:' + actor)
    row = tx.query_one("SELECT * FROM CX_WORKTREE_BINDINGS WHERE WORK_CONTRACT_ID=:work "
                       "AND TREE_DIGEST=:tree AND SCOPE_KEY=:scope_key ORDER BY BINDING_VERSION DESC" +
                       identity_api._limit_clause('lim'), dict(params, lim=1))
    return params, row


def inspect_binding(actor, work_id, locator: Locator):
    """Return the revision needed to rebind even after branch closure or unlink."""
    def perform(tx):
        record, _ = _locked_work(tx, actor, work_id, write=False)
        _, row = _latest(tx, actor, work_id, locator)
        return dict(work_contract_id=work_id, work_version=record['version'], scope=locator.scope,
                    version=int(row['binding_version']) if row else 0,
                    state=row['binding_state'] if row else 'UNBOUND')
    return connection.execute_transaction_callback(perform)


def change(actor, work_id, request: Change):
    def perform(tx):
        record, links = _locked_work(tx, actor, work_id, write=True)
        if request.scope == 'SHARED' and actor != record['owner_principal_id']:
            raise PermissionError('Only the work owner can change a shared binding')
        params, previous = _latest(tx, actor, work_id, request)
        version = int(previous['binding_version']) if previous else 0
        if request.expected_version != version or request.expected_work_version != int(record['version']):
            raise ContinuityConflict('STALE_VERSION', 'Work or binding changed')
        target = request.destination
        if target:
            _target(tx, actor, record, links, target)
        elif not previous or previous['binding_state'] != 'BOUND':
            raise ContinuityConflict('INVALID_TRANSITION', 'No active binding')
        state = 'BOUND' if target else 'UNBOUND'
        fields = target.model_dump() if target else dict.fromkeys(Destination.model_fields)
        tx.execute("INSERT INTO CX_WORKTREE_BINDINGS(WORK_CONTRACT_ID,TREE_DIGEST,SCOPE_KEY,BINDING_VERSION,"
                   "WORK_VERSION,BRANCH_ID,NOTE_ID,NOTE_REVISION,NOTE_DIGEST,BINDING_STATE,CREATED_BY) "
                   "VALUES(:work,:tree,:scope_key,:revision,:work_version,:branch_id,:note_id,:note_revision,"
                   ":note_digest,:binding_state,:actor)", dict(params, **fields, revision=version+1,
                   work_version=request.expected_work_version, binding_state=state, actor=actor))
        identity_api._audit_tx(tx, actor, 'WORKTREE_' + state, 'WORK', work_id, 'ALLOW', request.reason,
                               detail=dict(scope=request.scope, tree_digest=request.tree_digest, version=version+1))
        return dict(work_contract_id=work_id, scope=request.scope, version=version+1, state=state)
    return connection.execute_transaction_callback(perform)


def resume(actor, work_id, locator: Locator):
    def perform(tx):
        record, links = _locked_work(tx, actor, work_id, write=False)
        _, row = _latest(tx, actor, work_id, locator)
        if not row or row['binding_state'] != 'BOUND':
            raise PermissionError('Worktree unavailable')
        if (int(row['work_version']) != int(record['version']) or
                (locator.scope == 'SHARED' and row['created_by'] != record['owner_principal_id'])):
            raise ContinuityConflict('STALE_VERSION', 'Rebind after work changes')
        target = Destination(**{key: row[key] for key in Destination.model_fields})
        checkpoint = _target(tx, actor, record, links, target)
        original = work._read_work(tx, actor, work_id, revision=1)
        version = int(row['binding_version'])
        identity_api._audit_tx(tx, actor, 'WORKTREE_RESUME', 'WORK', work_id, 'ALLOW', 'Read checkpoint',
                               detail=dict(scope=locator.scope, tree_digest=locator.tree_digest, version=version))
        return dict(work_contract_id=work_id, version=version, work_version=record['version'],
                    workspace_id=links['WORKSPACE']['entity_id'], task_id=links['TASK']['entity_id'],
                    original_goal=original['content']['objective'], current=record['content'],
                    destination=target.model_dump(), checkpoint=checkpoint)
    return connection.execute_transaction_callback(perform)
