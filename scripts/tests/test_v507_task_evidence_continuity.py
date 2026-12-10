"""New continuity contracts use the same transactional fixture as existing Work."""
from datetime import datetime, timezone
import hashlib

import pytest

from lib import continuity_assembly as assembly, continuity_handoff as handoff, continuity_notes as notes
from lib import continuity_work as work, knowledge_intake
from lib.continuity_bindings import authenticated_transport
from lib.continuity_contracts import SourcePassage
from lib.continuity_state import ContinuityConflict
from .test_continuity_assembly import context_db, assembly_request
from .test_continuity_bindings import instance_db
from .test_continuity_handoff import fixture, decision, offer_request
from .test_continuity_work import database, request


def audit_fixture(db, monkeypatch):
    db.execute("CREATE TABLE CX_SECURITY_EVENTS(EVENT_ID TEXT,PRINCIPAL_ID TEXT,ACTOR_TYPE TEXT,"
               "ACTION_NAME TEXT,RESOURCE_TYPE TEXT,RESOURCE_ID TEXT,OUTCOME TEXT,REASON TEXT,DETAIL_JSON TEXT,"
               "CREATED_AT TIMESTAMP DEFAULT CURRENT_TIMESTAMP)")
    import json

    def audit(tx, actor, action, kind, identifier, outcome, reason, *, detail=None):
        tx.execute("INSERT INTO CX_SECURITY_EVENTS(EVENT_ID,PRINCIPAL_ID,ACTOR_TYPE,ACTION_NAME,RESOURCE_TYPE,"
                   "RESOURCE_ID,OUTCOME,REASON,DETAIL_JSON) VALUES(:id,:actor,'AGENT',:action,:kind,:object_id,"
                   ":outcome,:reason,:detail)",
                   {'id': work._id('SE'), 'actor': actor, 'action': action, 'kind': kind,
                    'object_id': identifier, 'outcome': outcome, 'reason': reason,
                    'detail': json.dumps(detail or {})})

    monkeypatch.setattr(assembly.identity_api, '_audit_tx', audit)


def test_preparation_reuse_preserves_input_and_creates_independent_receipts(context_db, monkeypatch):
    from lib import context_selection

    db, wid = context_db
    audit_fixture(db, monkeypatch)
    for statement in context_selection.schema_statements('pg'):
        db.execute(statement)
    db.commit()
    value = assembly_request(wid, allow_preparation_reuse=True, model_name='test-model',
                             tool_text='same results', token_budget=1000)
    original = assembly.assemble('owner', value)
    sent = assembly.consume('owner', original['assembly_id'], lambda text: text)
    next_value = dict(value, request_id='request-2', idempotency_key='assembly-2',
                      reuse_assembly_id=original['assembly_id'])
    reused = assembly.assemble('owner', next_value)
    assert reused['preparation']['state'] == 'REUSED'
    assert reused['assembly_id'] != original['assembly_id']
    assert reused['content_digest'] == original['content_digest']
    assert assembly.assemble('owner', next_value)['replayed']
    assert db.execute("SELECT COUNT(*) FROM CX_CONTEXT_INPUT_USES").fetchone()[0] == 1
    result = assembly.consume('owner', reused['assembly_id'], lambda text: text)
    assert result['result'] == sent['result']
    assert db.execute("SELECT COUNT(*) FROM CX_CONTEXT_INPUT_USES").fetchone()[0] == 2
    changed = assembly.assemble('owner', dict(next_value, idempotency_key='new-tools', tool_text='changed'))
    assert changed['preparation']['state'] == 'PREPARED'
    db.execute("UPDATE CX_PRINCIPALS SET PERMISSION_VERSION=2 WHERE PRINCIPAL_ID='owner'")
    db.commit()
    refreshed = assembly.assemble('owner', dict(next_value, idempotency_key='new-policy'))
    assert refreshed['preparation']['state'] == 'PREPARED'


def test_exact_passage_keeps_terminators_and_immutable_locator():
    text = '# 计划\r\n\r\n\x60\x60\x60\n# 假标题\n\x60\x60\x60\r\n最后一行'
    source = dict(family='SOURCE', entity_id='source', revision_id='previous', content_digest='a'*64)
    locator = SourcePassage(source=source, start_line=5, end_line=6)
    url = 'https://github.com/example/docs/blob/' + 'b'*40 + '/doc.md'
    result = knowledge_intake.resolve_passage(locator, [{'source': source, 'text': text, 'git_file': {'url': url}}])
    assert result['text'] == '\x60\x60\x60\r\n最后一行'
    assert result['passage_digest'] == hashlib.sha256(result['text'].encode()).hexdigest()
    assert result['heading_path'] == ['计划']
    assert result['git_url'] == url + '#L5-L6'
    with pytest.raises(ContinuityConflict, match='original snapshot'):
        knowledge_intake.resolve_passage(SourcePassage(source=source, start_line=7, end_line=7),
                                         [{'source': source, 'text': text}])


def test_replacement_requires_current_instance_and_checkpoint_read(instance_db, monkeypatch):
    from lib import agent_gateway_api, continuity_publications, task_continuity

    db, _ = instance_db
    audit_fixture(db, monkeypatch)
    monkeypatch.setattr(assembly.connection, 'DATABASE_DIALECT', 'pg')
    for statement in (*notes.schema_statements('pg'), *task_continuity.schema_statements('pg'),
                      *continuity_publications.schema_statements('pg')):
        db.execute(statement)
    db.execute("CREATE TABLE CX_AGENT_ACCESS_TOKENS(TOKEN_DIGEST TEXT PRIMARY KEY,AGENT_ID TEXT,INSTANCE_ID TEXT,"
               "FENCING_TOKEN INTEGER,REVOKED_AT TEXT,EXPIRES_AT TEXT)")
    db.execute("INSERT INTO CX_AGENT_ACCESS_TOKENS VALUES('digest','agent','new',2,NULL,'2099-01-01')")
    db.commit()
    monkeypatch.setattr(agent_gateway_api, '_authenticate_access_token_digest',
                        lambda *args, **kwargs: dict(security_domain_id='domain', fencing_token=2))
    wid = work.create_work('agent', dict(request('agent-work'), owner_principal_id='agent'))['work_contract_id']
    note = notes.create_note('agent', wid, dict(expected_work_version=1, reason='checkpoint', idempotency_key='note',
        content=dict(note_type='NEXT_ACTION', title='Next step', body='Verify the pending result')))
    read = notes.read_note('agent', note['note_id'])
    checkpoint = dict(family='WORKING_NOTE', entity_id=note['note_id'], revision_id='1',
                      content_digest=read['content_digest'])
    value = dict(offer_request(), kind='WORKER_REPLACEMENT', sender_instance_id='old', recipient_instance_id='new',
                 resume_checkpoint=checkpoint)
    value['content']['evidence'] = [checkpoint]
    with pytest.raises(PermissionError):
        handoff.offer('agent', wid, value)
    with authenticated_transport(dict(instance_id='new', token_digest='digest', fencing_token=2)):
        payload = handoff.NewHandoff.model_validate(value)
        assert handoff.preflight_replacement('agent', wid, payload)['checkpoint'] == checkpoint
        hid = handoff.offer('agent', wid, value)['handoff_id']
        acceptance = dict(decision(), expected_checkpoint_digest=read['content_digest'])
        assert not handoff.read_handoff('agent', hid)['executable']
        with pytest.raises(ContinuityConflict, match='Read and acknowledge'):
            handoff.decide('agent', hid, acceptance)
        assert handoff.read_replacement_checkpoint('agent', hid)['checkpoint_content'] == read['content']
        assert handoff.decide('agent', hid, acceptance)['version'] == 2
        assert handoff.decide('agent', hid, acceptance)['replayed']
        assert handoff.read_handoff('agent', hid)['executable']
        assert work.read_work('agent', wid)['owner_principal_id'] == 'agent'
    with authenticated_transport(dict(instance_id='old', token_digest='old', fencing_token=1)):
        with pytest.raises(PermissionError):
            handoff.decide('agent', hid, acceptance)


def test_defect_review_binds_latest_pass_to_selected_zip_and_keeps_failed_history(fixture, monkeypatch):
    from lib import defect_evidence as defects

    db, _ = fixture
    audit_fixture(db, monkeypatch)
    monkeypatch.setattr(assembly.connection, 'DATABASE_DIALECT', 'pg')
    monkeypatch.setattr(defects.identity_api, '_require', lambda *_: None)
    monkeypatch.setattr(assembly.connection, 'normalize_execution_reference',
                        lambda _kind, value: int(value), raising=False)
    monkeypatch.setattr(defects.lineage_api, '_read_task', lambda *args, **kwargs:
                        dict(plan_id=500, agent_id='agent'))
    db.execute("CREATE TABLE TASK_STEPS(STEP_ID INTEGER,PLAN_ID INTEGER,STATUS TEXT)")
    db.executemany("INSERT INTO TASK_STEPS VALUES(?,500,?)",
                   [(1, 'SUCCESS'), (2, 'SUCCESS'), (3, 'FAILED'), (4, 'SUCCESS'), (5, 'SUCCESS')])
    db.commit()

    def step(number):
        return dict(step_id=str(number), reference=f'evidence/observation-{number}.json', sha256='a'*64)

    commit = 'b'*40
    digest = 'c'*64
    target = dict(target='pg-enterprise-pg', track='UPGRADE', package_sha256=digest)
    failed = dict(step(3), **target, installation='isolated-pg', commit=commit, outcome='FAILED')
    older = dict(step(4), **{**target, 'package_sha256': 'd'*64}, installation='isolated-pg',
                 commit=commit, outcome='PASSED')
    patched = dict(step(5), **target, installation='isolated-pg', commit=commit, outcome='PASSED')
    body = dict(defect_id='DEFECT-500', security_domain_id='domain', affected_version='5.0.6', reproduction=step(1),
                fix=step(2), fix_commit=commit, spec_scenario='OpenSpec scenario 1', spec_sha256='e'*64,
                required=[target], regression=[failed, older])
    first = defects.record('agent', '500', defects.Record(evidence=body, reason='Isolated observations'))
    verify = defects.Close(expected_revision=1, expected_digest=first['digest'], reason='Independent decision')
    with pytest.raises(ContinuityConflict, match='passing evidence'):
        defects.inspect('owner', '500', verify)
    with pytest.raises(ContinuityConflict, match='original defect history'):
        defects.record('agent', '500', defects.Record(expected_previous_digest=first['digest'],
            evidence=dict(body, regression=[patched]), reason='Discard earlier results'))
    second = defects.record('agent', '500', defects.Record(expected_previous_digest=first['digest'],
        evidence=dict(body, regression=[failed, older, patched]), reason='Retest exact archive'))
    verify = defects.Close(expected_revision=2, expected_digest=second['digest'], reason='Independent decision')
    with pytest.raises(PermissionError):
        defects.inspect('agent', '500', verify)
    result = defects.inspect('owner', '500', verify)
    assert result['status'] == 'APPROVED'
    assert result['evidence']['regression'][0]['outcome'] == 'FAILED'
    assert defects.inspect('owner', '500', verify) == result
    assert db.execute("SELECT count(*) FROM CX_SECURITY_EVENTS WHERE ACTION_NAME='DEFECT_EVIDENCE_APPROVED'").fetchone()[0] == 1
