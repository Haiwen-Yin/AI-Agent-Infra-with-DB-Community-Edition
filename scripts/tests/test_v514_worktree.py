from pathlib import Path

import pytest

from lib import continuity_notes as notes, continuity_work as work, worktree_bindings as trees
from lib.continuity_state import ContinuityConflict
from .test_continuity_work import database
from .test_continuity_handoff import fixture
from .test_continuity_execution_links import linked_db, linked_request


@pytest.fixture
def project(linked_db, monkeypatch):
    db = linked_db
    monkeypatch.setattr(trees.connection, 'DATABASE_DIALECT', 'sqlite')
    monkeypatch.setattr(trees.identity_api, '_limit_clause', lambda name: ' LIMIT :' + name)
    audit = trees.identity_api._audit_tx
    monkeypatch.setattr(trees.identity_api, '_audit_tx', lambda *args, **kwargs: audit(*args))
    for statement in notes.schema_statements('pg'):
        db.execute(statement)
    sql = Path(__file__).resolve().parents[2] / 'adapters/pg/deploy/133_v5_1_4_worktree_bindings.sql'
    db.execute(sql.read_text().split(';')[0])
    db.executescript("""
        ALTER TABLE WORKSPACES ADD COLUMN WORKSPACE_TYPE TEXT DEFAULT 'PROJECT';
        ALTER TABLE WORKSPACES ADD COLUMN STATUS TEXT DEFAULT 'ACTIVE';
        ALTER TABLE TASK_PLANS ADD COLUMN BRANCH_ID TEXT;
        CREATE TABLE CONTEXT_BRANCHES(BRANCH_ID TEXT,WORKSPACE_ID TEXT,AGENT_ID TEXT,BRANCH_STATUS TEXT);
        INSERT INTO CONTEXT_BRANCHES VALUES('main','1','agent','ACTIVE'),('fork','1','agent','ACTIVE');
        CREATE TABLE CX_TASK_CONTINUITY_LINKS(CONTINUITY_ID TEXT,CANONICAL_TASK_ID TEXT);
        CREATE TABLE CX_TASK_CONTINUITY_ATTEMPTS(ATTEMPT_ID TEXT,CONTINUITY_ID TEXT,STATUS TEXT);
        INSERT INTO CX_TASK_CONTINUITY_LINKS VALUES('link','2');
    """)
    wid = work.create_work('owner', linked_request())['work_contract_id']
    note = notes.create_note('owner', wid, dict(expected_work_version=1, idempotency_key='next', reason='checkpoint',
        content=dict(note_type='NEXT_ACTION', title='Resume', body='Verify remaining tests')))
    nid = note['note_id']
    change = trees.Change(scope='SHARED', tree_digest='a'*64, expected_version=0, expected_work_version=1,
        destination=dict(branch_id='main', note_id=nid, note_revision=1,
                         note_digest=notes.read_note('owner', nid)['content_digest']), reason='Bind')
    return db, wid, change


def test_personal_override_unbind_and_shared_read(project):
    db, wid, shared = project
    assert trees.inspect_binding('owner', wid, shared)['version'] == 0
    with pytest.raises(PermissionError):
        trees.change('agent', wid, shared)
    assert trees.change('owner', wid, shared)['version'] == 1
    with pytest.raises(ContinuityConflict):
        trees.change('owner', wid, shared)
    personal = shared.model_copy(update=dict(scope='PERSONAL',
        destination=shared.destination.model_copy(update=dict(branch_id='fork'))))
    trees.change('agent', wid, personal)
    with pytest.raises(PermissionError):
        trees.resume('owner', wid, personal)
    result = trees.resume('agent', wid, shared)
    assert result['original_goal'] == 'finish task' and result['destination']['branch_id'] == 'main'
    assert result['checkpoint']['body'] == 'Verify remaining tests'
    assert trees.resume('agent', wid, personal)['destination']['branch_id'] == 'fork'
    assert trees.change('agent', wid, personal.model_copy(update=dict(expected_version=1, destination=None)))['version'] == 2
    assert trees.inspect_binding('agent', wid, personal)['version'] == 2
    with pytest.raises(PermissionError):
        trees.resume('agent', wid, personal)
    assert trees.resume('agent', wid, shared)['version'] == 1
    assert db.execute("SELECT COUNT(*) FROM AUDIT WHERE ACTION='WORKTREE_RESUME' AND ACTOR='agent'").fetchone()[0] == 3


@pytest.mark.parametrize('statement', [
    "UPDATE CX_DOMAIN_MEMBERS SET STATUS='REVOKED' WHERE PRINCIPAL_ID='agent'",
    "UPDATE CONTEXT_BRANCHES SET BRANCH_STATUS='MERGED'",
    "UPDATE TASK_PLANS SET AGENT_ID='outsider'",
    "UPDATE TASK_PLANS SET BRANCH_ID='fork'",
    "UPDATE TASK_PLANS SET STATUS='SUCCESS'",
    "UPDATE WORKSPACES SET STATUS='PAUSED'",
    "UPDATE WORKSPACES SET CURRENT_AGENT_ID='reader'",
    "INSERT INTO CX_TASK_CONTINUITY_ATTEMPTS VALUES('a','link','UNOBSERVED')",
    "UPDATE CX_WORK_NOTES SET CURRENT_REVISION_NO=2",
])
def test_revalidate_each_resume(project, statement):
    db, wid, shared = project
    trees.change('owner', wid, shared)
    db.execute(statement)
    db.commit()
    with pytest.raises((PermissionError, ContinuityConflict)):
        trees.resume('agent', wid, shared)
    assert db.execute("SELECT COUNT(*) FROM AUDIT WHERE ACTION='WORKTREE_RESUME'").fetchone()[0] == 0


def test_rebinding_and_audit_rollback(project, monkeypatch):
    db, wid, shared = project
    trees.change('owner', wid, shared)
    update = shared.model_copy(update=dict(expected_version=1,
        destination=shared.destination.model_copy(update=dict(branch_id='fork'))))
    with monkeypatch.context() as scoped:
        def fail(*args, **kwargs):
            raise RuntimeError('audit unavailable')
        scoped.setattr(trees.identity_api, '_audit_tx', fail)
        with pytest.raises(RuntimeError):
            trees.change('owner', wid, update)
    assert trees.resume('agent', wid, shared)['destination']['branch_id'] == 'main'
    trees.change('owner', wid, update)
    assert trees.resume('agent', wid, shared)['destination']['branch_id'] == 'fork'
    assert db.execute('SELECT COUNT(*) FROM CX_WORKTREE_BINDINGS').fetchone()[0] == 2


def test_framework_transport_rechecks_domain_and_fence(project, monkeypatch):
    from lib import agent_gateway_api
    _, wid, shared = project
    trees.change('owner', wid, shared)
    current = dict(security_domain_id='domain', fencing_token=3)

    def authenticate(digest, actor, instance, action, **kwargs):
        assert actor == 'agent' and instance == 'second' and action == 'workspaces.read'
        return current

    monkeypatch.setattr(agent_gateway_api, '_authenticate_access_token_digest', authenticate)
    with trees.continuity_bindings.authenticated_transport(
            dict(instance_id='second', token_digest='fixture', fencing_token=3)):
        result = trees.resume('agent', wid, shared)
        assert 'token_digest' not in str(result) and 'instance_id' not in str(result)
        current['fencing_token'] = 4
        with pytest.raises(PermissionError):
            trees.resume('agent', wid, shared)
        current.update(fencing_token=3, security_domain_id='elsewhere')
        with pytest.raises(PermissionError):
            trees.resume('agent', wid, shared)
