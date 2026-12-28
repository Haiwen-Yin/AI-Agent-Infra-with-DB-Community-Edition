import base64
import hashlib
import json

import pytest

from lib import code_index, code_graph, agent_source_sync as sync
from lib.continuity_state import ContinuityConflict
from .test_v501_context_assets import store, configuration
from .test_continuity_candidates import candidate_db
from .test_continuity_handoff import fixture
from .test_continuity_work import database


def publish(commit, files, repo='orders'):
    config = configuration()
    config.update(kind='GITHUB', endpoint='https://github.com/example/' + repo, pinned_commit=commit*40,
                  idempotency_key='src-' + commit)
    key = sync.configure('owner', config)['source_id']
    job = sync.enqueue('owner', key, dict(reason='Pinned code', idempotency_key='sync-' + commit))['job_id']
    blobs, tree = {}, []
    for path, body in files.items():
        raw = body.encode()
        sha = hashlib.sha1(b'blob ' + str(len(raw)).encode() + b'\0' + raw).hexdigest()
        blobs[sha] = base64.b64encode(raw).decode()
        tree.append(dict(path=path, mode='100644', type='blob', sha=sha))

    def get(url, **kwargs):
        result = dict(tree=tree) if '/trees/' in url else dict(encoding='base64', content=blobs[url.split('/')[-1]])
        return dict(status=200, body=json.dumps(result).encode())

    assert sync.run('owner', job, get=get)['status'] == 'SUCCEEDED'
    return key


def read(*sources, **kwargs):
    return code_graph.query('owner', dict(security_domain_id='domain', source_ids=sources, **kwargs))


def test_large_file_preserves_late_definitions_and_truncation(store, monkeypatch):
    audits = []
    monkeypatch.setattr(sync.identity_api, '_audit_tx', lambda *args, **kwargs: audits.append(args[2]))
    body = 'def early():\n' + '    log(x)\n' * 300 + 'def late():\n    pass\n'
    index = code_index.extract('large.py', body)
    assert index['incomplete'] and len(index['facts']) == code_index.MAX_FACTS
    assert index['facts'][-1]['name'] == 'late'
    assert index['facts'][1]['line'] == 2
    assert index['facts'][-2]['line'] == code_index.MAX_FACTS - 1
    source = publish('d', {'large.py': body})
    result = read(source, symbol='late')
    assert result['incomplete']
    assert [(f['name'], f['line']) for f in result['evidence']] == [('late', 302)]
    assert 'CODE_GRAPH_READ' in audits


def test_excess_definitions_keep_first_occurrences():
    body = ''.join(f'def f{i}(): pass\n' for i in range(300))
    index = code_index.extract('large.py', body)
    assert index['incomplete']
    assert [f['name'] for f in index['facts']] == [f'f{i}' for i in range(code_index.MAX_FACTS)]


def test_callers_diff_and_revocation(store, monkeypatch):
    audits = []
    monkeypatch.setattr(sync.identity_api, '_audit_tx', lambda *args, **kwargs: audits.append(args[2]))
    files = {'orders.py': 'def price(amount):\n    return amount\n',
             'api.py': 'from orders import price\n\ndef order():\n    return price(5)\n',
             'test_api.py': 'from api import order\n\ndef test_order():\n    assert order() == 5\n'}
    first = publish('a', files)
    report = read(first, symbol='price', depth=4)
    assert report['snapshots'][0]['commit'] == 'a'*40
    assert any(item.get('test_evidence') == 'SUGGESTED_ONLY' for item in report['evidence'])
    assert any(item.get('target', {}).get('path') == 'orders.py' and item['line'] == 4
               for item in report['evidence'])
    assert 'CODE_GRAPH_READ' in audits
    files.pop('orders.py')
    files['billing.py'] = 'def quote(amount):\n    return amount\n'
    second = publish('b', files)
    delta = read(second, previous_source_id=first)
    assert {d['change'] for d in delta['changes']} == {'REMOVED', 'ADDED'}
    assert [(d['source_id'],d['path'],d['name']) for d in delta['previous_definitions']] == [
        (first,'orders.py','price')]
    assert any(item.get('resolution') == 'UNRESOLVED' and item['name'] == 'price'
               for item in delta['evidence'])
    limited = read(first, symbol='price', byte_budget=600)
    assert limited['truncated'] and len(json.dumps(limited).encode()) <= 600
    with pytest.raises(ContinuityConflict):
        read(first, symbol='price', token_budget=1)
    sync.change_state('owner', first, dict(expected_version=1, status='REVOKED',
                      reason='Withdraw source access', idempotency_key='withdraw'))
    with pytest.raises(PermissionError):
        read(first, symbol='price')
    assert first not in str(read(second, first, symbol='price'))


def test_incremental_and_overlap(store, monkeypatch):
    monkeypatch.setattr(sync.identity_api, '_audit_tx', lambda *args, **kwargs: None)
    parsed = []
    extract = code_index.extract
    def record(path, text):
        parsed.append(path)
        return extract(path, text)
    monkeypatch.setattr(code_index, 'extract', record)
    def version(tag, amount):
        return publish(tag, {'order.py': f'def amount(): return {amount}',
                             'app.py': 'from order import amount\namount()'})
    base = version('a', 0)
    first = version('b', 1)
    second = version('c', 2)
    assert parsed.count('app.py') == 1 and parsed.count('order.py') == 3
    result = read(first, second, previous_source_id=base)
    assert result['overlaps'] == [dict(path='order.py', left=first, right=second, status='POTENTIAL_CONFLICT')]
    assert {d['source_id'] for d in result['changes']} == {first, second}
    assert {f['source_id'] for f in result['evidence'] if f['kind']=='definition'} == {first, second}
    assert all(d['previous_source_id']==base for d in result['changes'])
    assert all(not f.get('target') for f in result['evidence'] if f['kind']=='call')
    old = read(first, symbol='amount')
    assert any(f.get('target') for f in old['evidence'])
    job = sync.enqueue('owner',first,dict(reason='Failure test',idempotency_key='bad'))['job_id']
    with pytest.raises(ValueError):
        sync.run('owner',job,get=lambda *a,**kw:dict(status=200,body=b'{"truncated":true}'))
    db, _ = store
    db.execute("UPDATE CX_AGENT_SYNC_JOBS SET CREATED_AT='2026-01-01 00:00:00' WHERE SOURCE_ID=?", (first,))
    assert read(first, symbol='amount')['snapshots'][0]['latest_sync']=='AMBIGUOUS'
    db.execute("UPDATE CX_AGENT_SYNC_JOBS SET CREATED_AT='2026-01-01 00:00:01' WHERE JOB_ID=?", (job,))
    stale = read(first, symbol='amount')
    assert stale['snapshots'][0]['latest_sync']=='FAILED'
    assert stale['evidence']==old['evidence']


def test_cross_repository_and_sql_scope(store, monkeypatch):
    monkeypatch.setattr(sync.identity_api, '_audit_tx', lambda *args, **kwargs: None)
    main = publish('a', {'app.py':'from prices import rate\nrate()',
                         'pg/131.sql':'ALTER TABLE orders ADD amount int;',
                         'oracle/129.sql':'ALTER TABLE orders ADD amount int;'})
    service = publish('b', {'prices.py':'def rate(): return 1'}, repo='prices')
    assert any(f.get('target',{}).get('source_id')==service for f in read(main,service,symbol='rate')['evidence'])
    other = publish('c', {'prices.py':'def rate(): return 2'}, repo='other')
    assert not any(f.get('target') for f in read(main,service,other,symbol='rate')['evidence'])
    report = read(main, symbol='orders', adapter='pg')
    assert [f['path'] for f in report['evidence']] == ['pg/131.sql']


def test_lexical_limits():
    ts = code_index.extract('demo.ts', 'interface Order {}\nclass Cart implements Order {}\ncart.price()')
    assert [r['name'] for r in ts['facts']] == ['Order', 'Cart', 'Order', 'cart.price']
    assert ts['facts'][-1]['dynamic']
    sql = code_index.extract('pg/01.sql', "-- FROM other\nALTER TABLE orders ADD cost int;\nEXECUTE IMMEDIATE 'DROP TABLE orders';")
    assert [r['name'] for r in sql['facts']] == ['orders', '?']
    assert code_index.extract('a.py', 'def incomplete(')['incomplete']
    assert code_index.extract('a.py', 'getattr(x, "price")()')['facts'][0]['dynamic']
    assert code_index.extract('demo.bin', 'content')['incomplete']


def test_interface_declarations_are_not_dispatch():
    from tools.v513_model_study import cases
    _, _, _, current, _, params, _ = next(c for c in cases() if c[0]=='T1')
    request = code_graph.CodeGraphQuery(security_domain_id='synthetic', source_ids=['T'], depth=4, **params)
    rows = code_graph.project(request, current)['evidence']
    assert [(r['name'], r['line']) for r in rows if r['kind']=='call'] == [('cart.price', 6)]
    assert {r['line'] for r in rows if r['kind']=='method'} == {1, 3, 4}
    assert all(r['resolution']=='UNRESOLVED' for r in rows if r['kind']=='call')


def test_snapshot_rejects_missing_import(store, monkeypatch):
    monkeypatch.setattr(sync.identity_api, '_audit_tx', lambda *args, **kwargs: None)
    main = publish('a', {'z.py':'def rate(): return 3', 'a.py':'from z import rate\nrate()'})
    assert read(main, symbol='rate')['evidence']
    db, _ = store
    db.execute("DELETE FROM CX_AGENT_SYNC_IMPORTS WHERE REVISION_ID IN "
               "(SELECT REVISION_ID FROM CX_AGENT_SOURCE_REVISIONS WHERE SOURCE_PATH='a.py')")
    with pytest.raises(ContinuityConflict, match='checkpoint'):
        read(main, symbol='rate')


def test_call_is_not_a_second_reference():
    facts = code_index.extract('demo.py', 'price(3)\ncallback = price')['facts']
    assert [(r['kind'], r['line']) for r in facts if r['name']=='price'] == [('call', 1), ('reference', 2)]


def test_recipient_scope_is_rechecked_before_delivery(store, monkeypatch):
    db, _ = store
    monkeypatch.setattr(sync.identity_api, '_audit_tx', lambda *args, **kwargs: None)
    shared = publish('a', {'api.py':'from taxes import price\nprice()'})
    other = publish('b', {'taxes.py':'def price(): return 2'}, repo='private')
    assert any(f.get('target') for f in read(shared, other, symbol='price')['evidence'])
    db.execute("INSERT INTO CX_PRINCIPALS(PRINCIPAL_ID,STATUS,PRINCIPAL_TYPE) VALUES('other','ACTIVE','AGENT')")
    db.execute("INSERT INTO CX_DOMAIN_MEMBERS VALUES('domain','other','ACTIVE','MEMBER',NULL)")
    db.execute("UPDATE CX_AGENT_SOURCES SET AGENT_ID='other' WHERE SOURCE_ID=?", (other,))
    monkeypatch.setattr(sync.identity_api,'effective_access',lambda *a,**k:dict(decision='ALLOW',scopes=['ASSIGNED']))
    query = dict(security_domain_id='domain', source_ids=[shared,other], symbol='price')
    result = code_graph.query('agent', query)
    assert result == code_graph.query('agent', dict(query,source_ids=[shared]))
    assert other not in json.dumps(result) and not any(f.get('target') for f in result['evidence'])
    project = code_graph.project
    def revoke(*args):
        response = project(*args)
        db.execute("UPDATE CX_DOMAIN_MEMBERS SET STATUS='REVOKED' WHERE PRINCIPAL_ID='agent'")
        return response
    monkeypatch.setattr(code_graph,'project',revoke)
    with pytest.raises(PermissionError):
        code_graph.query('agent', query)


def test_reported_coverage_is_bound_to_revision_file_and_current_authority(monkeypatch):
    from lib import lineage_api
    snapshot = dict(id='S', commit='a'*40, files={'price.py':dict(source=dict(content_digest='b'*64))})
    data = dict(source_id='S', commit='a'*40, environment='test-x86', path='price.py', content_digest='b'*64,
                result='PASS', artifact_id='A', run_id='R')
    item = dict(evidence_type='COVERAGE', status='VALID', artifact_digest='c'*64, revision_id='V', task_id='T')
    artifact = dict(artifact_kind='COVERAGE', status='VALID', content_digest='c'*64, run_id='R', task_id='T')
    run = dict(revision_id='V', status='COMPLETED')
    def read(tx, actor, ref):
        if actor != 'reviewer':
            raise PermissionError()
        return {'SDD_ARTIFACT:A': artifact, 'SDD_RUN:R':run}[ref.key], {}
    monkeypatch.setattr(lineage_api, '_read', read)
    def project(details=data, evidence=item, actor='reviewer'):
        return code_graph._execution(None, actor, snapshot, evidence, json.dumps(details))
    assert project()['coverage']=='REPORTED_FOR_FILE'
    assert project(dict(data,result='FAIL'))['result']=='FAIL'
    assert 'coverage' not in project(dict(data,content_digest='x'*64))
    assert not project(actor='other')
    assert not project(evidence=dict(item,status='STALE'))
    assert not project(dict(data,commit='f'*40))
    assert not project(dict(data,environment=''))
    assert not project(dict(data,source_id='other'))
    artifact['status']='STALE'
    assert not project()
    artifact['status']='VALID'
    run['status']='RUNNING'
    assert not project()
    run.update(status='COMPLETED',revision_id='other')
    assert not project()
