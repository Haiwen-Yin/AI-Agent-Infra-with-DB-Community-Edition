import json
import pytest
from lib import continuity_work as work, continuity_assembly as assembly
from lib.continuity_state import ContinuityConflict
from .test_continuity_work import database, request
from .test_continuity_handoff import fixture
from .test_continuity_assembly import context_db, assembly_request
from .test_continuity_runtime import runtime_db, request as execution_request, claimed


def test_delegated_revision_authorizes_same_rendering_for_both_principals(runtime_db):
    from lib import continuity_runtime as runtime
    db,wid = runtime_db
    first = work.read_work('owner',wid)['content']
    work.revise_work('owner',wid,dict(expected_version=1,
        content=dict(first,objective='current goal'),reason='review',idempotency_key='revision'))
    payload = execution_request(wid)
    payload['context']['token_budget'] = 4096
    receipt = runtime.enqueue('owner',payload)
    assert runtime.enqueue('owner',payload)['replayed']
    detail = runtime.read_execution('owner',receipt['execution_id'])
    assert detail['agent_id'] == 'agent'
    assert detail['input_sources'][0] == dict(family='WORK',entity_id=wid,revision_id='2')
    sent = []
    runtime.execute(claimed(db,receipt),runtime.binding(receipt['execution_id']),
                    lambda messages:sent.append(messages) or {'content':'done'})
    assert len(sent) == 1 and 'historical_only_revision_1' in str(sent)
    assert 'current goal' in str(sent)


def test_resumed_work_carries_only_changed_historical_fields(context_db):
    db,wid=context_db
    original=work.read_work('owner',wid)['content']
    work.revise_work('owner',wid,dict(expected_version=1,
        content=dict(original,objective='revised goal'),reason='correct scope',idempotency_key='revision'))
    result=assembly.assemble('owner',assembly_request(wid,token_budget=4096))
    text=assembly.consume('owner',result['assembly_id'],lambda body:body)
    assert 'INTENT_' in db.execute("SELECT RETRIEVAL_POLICY FROM CX_CONTEXT_ASSEMBLIES").fetchone()[0]
    assert 'historical_only_revision_1' in str(text)
    with pytest.raises(ContinuityConflict):
        assembly.assemble('owner',dict(assembly_request(wid,token_budget=2),idempotency_key='small'))


def test_legacy_rendering_and_recheck(monkeypatch):
    def read(tx,actor,wid,revision):
        if revision==1:
            raise PermissionError('lost source')
        return dict(security_domain_id='d',content={'objective':'active'},content_digest='a'*64,
                    revision_no=2,version=2)
    monkeypatch.setattr(work,'_read_work',read)
    assert json.loads(assembly._work_item(None,'a','d','w',2)['text'])=={'objective':'active'}
    with pytest.raises(PermissionError):
        assembly._work_item(None,'a','d','w',2,anchor=True)
