"""A turn may carry fresh receipts forward without extending their lifetime."""
import pytest
from pydantic import ValidationError

from lib import context_selection, continuity_assembly as assembly
from lib.continuity_contracts import AssemblyRequest
from .test_continuity_work import database
from .test_continuity_handoff import fixture
from .test_continuity_assembly import context_db, assembly_request
from .test_v507_task_evidence_continuity import audit_fixture


@pytest.fixture
def turn(context_db, monkeypatch):
    db, work = context_db
    audit_fixture(db, monkeypatch)
    for statement in context_selection.schema_statements('pg'):
        db.execute(statement)
    db.commit()
    request = assembly_request(work, allow_preparation_reuse=True, model_name='test-model',
                               tool_text='read complete', token_budget=1000,
                               reuse_scope={'turn_id': 'turn-1', 'branch_id': 'review'})
    return db, request


def advance(request, prior, key, **changes):
    return assembly.assemble('owner', dict(request, idempotency_key=key, request_id=key,
                                           reuse_assembly_id=prior['assembly_id'], **changes))


def test_same_turn_reuses_successive_receipts_without_renewal(turn, monkeypatch):
    db, request = turn
    first = assembly.assemble('owner', request)
    def unexpected(*args, **kwargs):
        pytest.fail('candidate selection repeated')
    monkeypatch.setattr(context_selection, 'select_sources', unexpected)
    prior = first
    for index in range(3):
        assembly.consume('owner', prior['assembly_id'], lambda body: body)
        current = advance(request, prior, f'next-{index}')
        assert current['preparation']['state'] == 'REUSED'
        assert current['preparation']['prior_assembly_id'] == prior['assembly_id']
        assert current['content_digest'] == first['content_digest']
        prior = current
    assert db.execute('SELECT COUNT(*),COUNT(DISTINCT EXPIRES_AT) FROM CX_CONTEXT_ASSEMBLIES').fetchone()[:] == (4, 1)
    assert db.execute('SELECT COUNT(*) FROM CX_CONTEXT_INPUT_USES').fetchone()[0] == 3


@pytest.mark.parametrize('changes', [
    {'reuse_scope': {'turn_id': 'turn-2', 'branch_id': 'review'}},
    {'reuse_scope': {'turn_id': 'turn-1', 'branch_id': 'other'}},
    {'tool_text': 'test failed'}, {'query_text': 'new question'}, {'reuse_scope': None},
])
def test_changed_scope_or_inputs_reprepare(turn, changes):
    _, request = turn
    first = assembly.assemble('owner', request)
    second = advance(request, first, 'second')
    assert advance(request, second, 'changed', **changes)['preparation']['state'] == 'PREPARED'


def test_authority_checked_at_every_hop(turn):
    db, request = turn
    first = assembly.assemble('owner', request)
    second = advance(request, first, 'second')
    db.execute("UPDATE CX_PRINCIPALS SET PERMISSION_VERSION=2 WHERE PRINCIPAL_ID='owner'")
    db.commit()
    third = advance(request, second, 'third')
    assert third['preparation']['state'] == 'PREPARED'
    db.execute("UPDATE CX_DOMAIN_MEMBERS SET STATUS='REVOKED' WHERE PRINCIPAL_ID='owner'")
    db.commit()
    with pytest.raises(PermissionError):
        advance(request, third, 'denied')


def test_scope_requires_opt_in_and_work(turn):
    _, request = turn
    for changes in ({'allow_preparation_reuse': False}, {'work_contract_id': None},
                    {'reuse_scope': {'turn_id': 'no-branch'}}):
        with pytest.raises(ValidationError):
            AssemblyRequest.model_validate(dict(request, **changes))


@pytest.mark.parametrize("column,other", [
    ("SECURITY_DOMAIN_ID", "other"), ("PRINCIPAL_ID", "agent"),
])
def test_previous_receipt_must_match_current_authorized_scope(turn, column, other):
    db, request = turn
    prior = assembly.assemble("owner", request)
    db.execute("INSERT INTO CX_SECURITY_DOMAINS(SECURITY_DOMAIN_ID,STATUS) VALUES('other','ACTIVE')")
    db.execute(f"UPDATE CX_CONTEXT_ASSEMBLIES SET {column}=? WHERE ASSEMBLY_ID=?",
               (other, prior["assembly_id"]))
    db.commit()
    current = advance(request, prior, "replacement")
    assert current["preparation"]["state"] == "PREPARED"
    assert current["assembly_id"] != prior["assembly_id"]


def test_preparation_authorization_never_reaches_send(turn):
    db, request = turn
    prior = assembly.assemble("owner", request)
    current = advance(request, prior, "next")
    db.execute("UPDATE CX_DOMAIN_MEMBERS SET STATUS='REVOKED' WHERE PRINCIPAL_ID='owner'")
    db.commit()
    with pytest.raises(PermissionError):
        assembly.consume("owner", current["assembly_id"], lambda text: pytest.fail("Unauthorized send"))
    assert db.execute("SELECT COUNT(*) FROM CX_CONTEXT_INPUT_USES").fetchone()[0] == 0


def test_expired_receipt_cannot_extend_a_turn(turn):
    db, request = turn
    first = assembly.assemble('owner', request)
    prior = advance(request, first, 'second')
    db.execute("UPDATE CX_CONTEXT_ASSEMBLIES SET EXPIRES_AT='2001-01-01 00:00:00'")
    db.commit()
    assert advance(request, prior, 'third')['preparation']['state'] == 'PREPARED'


def test_unscoped_requests_keep_single_hop_and_wire_shape(turn):
    _, request = turn
    request.pop('reuse_scope')
    assert 'reuse_scope' not in AssemblyRequest.model_validate(request).model_dump(mode='json')
    first = assembly.assemble('owner', request)
    prior = advance(request, first, 'second')
    assert prior['preparation']['state'] == 'REUSED'
    assert advance(request, prior, 'third')['preparation']['state'] == 'PREPARED'
