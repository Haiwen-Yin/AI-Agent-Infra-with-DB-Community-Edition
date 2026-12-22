"""Versioned code projections over the existing atomic source-sync ledger."""
from collections import defaultdict, deque
from hashlib import sha256
import json
import re
from pathlib import PurePosixPath

from . import agent_source_sync as sync, code_index, context_selection
from .continuity_contracts import CodeGraphQuery
from .continuity_state import ContinuityConflict


def _snapshot(tx, actor, domain, source_id, *, bodies):
    source = sync._source(tx, actor, source_id)
    if source['security_domain_id'] != domain or source['source_kind'] != 'GITHUB':
        raise PermissionError('Source access denied')
    # DB timestamps may tie. A random job id cannot establish event order.
    jobs = tx.query("SELECT STATUS,MAX(CREATED_AT) AS LAST_CREATED FROM CX_AGENT_SYNC_JOBS "
                    "WHERE SOURCE_ID=:source AND CONFIG_DIGEST=:config_digest GROUP BY STATUS",
                    dict(source=source_id, config_digest=source['config_digest']))
    latest = max((j['last_created'] for j in jobs), default=None)
    statuses = [j['status'] for j in jobs if j['last_created']==latest]
    job = tx.query_one("SELECT JOB_ID FROM CX_AGENT_SYNC_JOBS WHERE SOURCE_ID=:source "
                       "AND CONFIG_DIGEST=:config_digest AND STATUS='SUCCEEDED' "
                       "ORDER BY CREATED_AT DESC, JOB_ID DESC" + sync.identity_api._limit_clause('n'),
                       dict(source=source_id, config_digest=source['config_digest'], n=1))
    if not job or not source['checkpoint_digest']:
        raise ContinuityConflict('INDEX_UNAVAILABLE', 'No completed source snapshot')
    columns = ',r.CONTENT_CIPHER' if bodies else ''
    rows = tx.query("SELECT r.REVISION_ID,r.SOURCE_PATH,r.SOURCE_VERSION,r.CONTENT_DIGEST,"
                    "r.LIFECYCLE_STATE,r.OBSERVED_AT" + columns +
                    " FROM CX_AGENT_SOURCE_REVISIONS r JOIN CX_AGENT_SYNC_IMPORTS i ON i.REVISION_ID=r.REVISION_ID "
                    "WHERE i.JOB_ID=:job AND r.SOURCE_ID=:source ORDER BY r.SOURCE_PATH",
                    dict(job=job['job_id'], source=source_id))
    if not rows or len(rows) > 50:
        raise ContinuityConflict('INDEX_UNAVAILABLE', 'Incomplete source snapshot')
    items = sorted([r['source_path'], r['source_version'], r['content_digest']] for r in rows)
    if sync.digest(items) != source['checkpoint_digest']:
        raise ContinuityConflict('INDEX_UNAVAILABLE', 'Source checkpoint mismatch; resync pinned source')
    files = {}
    for row in rows:
        path = row['source_path']
        if (row['lifecycle_state'] != 'AVAILABLE' or row['source_version'] != source['pinned_commit']
                or path in files or 'git_file' not in sync._with_git_locator(source, row)):
            raise PermissionError('Source evidence unavailable')
        ref = dict(family='SOURCE', entity_id=source_id, revision_id=row['revision_id'],
                   content_digest=row['content_digest'])
        files[path] = dict(source=ref, observed_at=str(row['observed_at']))
        if bodies:
            cipher = row['content_cipher']
            value = sync.decrypt_section(cipher.read() if hasattr(cipher, 'read') else cipher)
            text = value['text']
            if sha256(text.encode()).hexdigest() != row['content_digest']:
                raise ContinuityConflict('INTEGRITY_ERROR', 'Source content mismatch')
            index = value.get('code_index', {})
            if index.get('parser') != code_index.VERSION:
                index = code_index.extract(path, text)
            files[path].update(index=index, lines=text.splitlines())
    return dict(id=source_id, repository=source['endpoint'], commit=source['pinned_commit'],
                checkpoint=source['checkpoint_digest'], latest_sync=statuses[0] if len(statuses)==1 else 'AMBIGUOUS',
                last_attempt_at=str(latest), job_id=job['job_id'],
                policy=source['content_policy_digest'], files=files)


def _metadata(snapshot):
    return {**snapshot, 'files': {path: {k: file[k] for k in ('source', 'observed_at')}
                                 for path, file in snapshot['files'].items()}}


def _delta(before, after):
    if before['repository'] != after['repository'] or before['policy'] != after['policy']:
        raise ContinuityConflict('INCOMPATIBLE_SCOPE', 'Comparison requires the same repository and selection')
    old, new = before['files'], after['files']
    def digest(file):
        return file['source']['content_digest']
    removed, added = set(old) - set(new), set(new) - set(old)
    for path in sorted(removed):
        matches = [p for p in added if digest(new[p]) == digest(old[path])]
        if len(matches) == 1 and sum(digest(old[p]) == digest(old[path]) for p in removed) == 1:
            yield dict(change='MOVE_CANDIDATE', path=matches[0], previous_path=path)
            added.remove(matches[0])
        else:
            yield dict(change='REMOVED', path=path)
    for path in sorted(added):
        yield dict(change='ADDED', path=path)
    for path in sorted(set(old) & set(new)):
        if digest(old[path]) != digest(new[path]):
            yield dict(change='MODIFIED', path=path)


def _execution(tx, actor, snapshot, item, raw):
    """Return a recorded outcome only for an independently readable, matching run artifact."""
    from . import lineage_api as lineage
    if (item['status'] != 'VALID' or item['evidence_type'] not in {'TEST_RESULT', 'COVERAGE'}
            or not re.fullmatch('[a-f0-9]{64}', item['artifact_digest'] or '')):
        return {}
    raw = raw.read() if hasattr(raw, 'read') else raw
    try:
        if isinstance(raw, str) and len(raw) > 8192:
            return {}
        data = json.loads(raw) if isinstance(raw, str) else raw
    except (ValueError, RecursionError):
        return {}
    if (not isinstance(data, dict) or data.get('commit') != snapshot['commit']
            or data.get('source_id') != snapshot['id'] or data.get('result') not in ('PASS','FAIL')
            or any(not isinstance(data.get(k), str) or not re.fullmatch(r'[a-zA-Z0-9_.:-]{1,128}', data[k])
                   for k in ('environment', 'artifact_id', 'run_id'))):
        return {}
    try:
        artifact, _ = lineage._read(tx, actor, lineage.Ref('SDD_ARTIFACT', data['artifact_id']))
        run, _ = lineage._read(tx, actor, lineage.Ref('SDD_RUN', data['run_id']))
    except PermissionError:
        return {}
    if (artifact['status'] != 'VALID' or artifact['content_digest'] != item['artifact_digest']
            or artifact['run_id'] != data['run_id'] or artifact['task_id'] != item['task_id']
            or artifact['artifact_kind'] != item['evidence_type']
            or run['revision_id'] != item['revision_id'] or run['status'] not in ('COMPLETED','SUCCEEDED','FAILED')):
        return {}
    record = dict(execution='REPORTED', result=data['result'], environment=data['environment'],
                  run_id=data['run_id'], artifact_id=data['artifact_id'], run_status=run['status'])
    if item['evidence_type'] == 'COVERAGE' and isinstance(data.get('path'), str):
        file = snapshot['files'].get(data['path'])
        if file and file['source']['content_digest'] == data.get('content_digest'):
            record.update(coverage='REPORTED_FOR_FILE', path=data['path'])
    return record


def _lineage(tx, actor, domain, snapshot):
    """Resolve the canonical sync task separately. Never infer coverage from task success."""
    from . import lineage_api as lineage
    link = tx.query_one(
        "SELECT l.CANONICAL_TASK_ID FROM CX_AGENT_SYNC_JOBS j JOIN CX_TASK_CONTINUITY_LINKS l "
        "ON l.CONTINUITY_ID=j.CONTINUITY_ID WHERE j.JOB_ID=:job AND j.SOURCE_ID=:source "
        "AND l.SECURITY_DOMAIN_ID=:domain AND l.LINK_ID=j.JOB_ID",
        dict(job=snapshot['job_id'], source=snapshot['id'], domain=domain))
    if not link or not link['canonical_task_id']:
        return []
    key = str(link['canonical_task_id'])
    try:
        task = lineage._read_task(tx, actor, key)
        principal = tx.query_one("SELECT PRINCIPAL_TYPE FROM CX_PRINCIPALS WHERE PRINCIPAL_ID=:actor",
                                 dict(actor=actor))
        if not principal or (principal['principal_type']=='AGENT'
                             and not lineage._agent_task_in_domain(tx, actor, domain, task)):
            return []
    except PermissionError:
        return []
    result = [dict(kind='TASK', id=key, source_id=snapshot['id'], status=task['status'],
                   goal=str(task['goal'])[:256], coverage='UNVERIFIED')]
    try:
        origin, node = lineage._read(tx, actor, lineage.Ref('TASK_SOURCE', key))
        if origin['security_domain_id'] == domain:
            result.append(dict(kind='TASK_SOURCE', task=key, digest=node['digest'],
                               revision=node['revision_id'], family=node['source_kind']))
    except PermissionError:
        pass
    if principal['principal_type'] != 'HUMAN':
        return result
    for entry in tx.query("SELECT REVISION_ID,REVISION_DIGEST FROM CX_TASK_SDD_LINKS "
                          "WHERE PLAN_ID=:plan ORDER BY REVISION_ID FETCH FIRST 4 ROWS ONLY",
                          dict(plan=task['plan_id'])):
        revision = entry['revision_id']
        try:
            row, node = lineage._read(tx, actor, lineage.Ref('SDD_REVISION', revision))
            if row['content_digest'] != entry['revision_digest']:
                continue
            result.append(dict(kind='SDD_REVISION', task=key, id=revision, digest=row['content_digest']))
            for evidence in tx.query("SELECT EVIDENCE_ID,DETAIL_JSON FROM CX_SDD_EVIDENCE WHERE REVISION_ID=:revision "
                                     "ORDER BY CREATED_AT DESC,EVIDENCE_ID FETCH FIRST 4 ROWS ONLY", dict(revision=revision)):
                evidence_id = evidence['evidence_id']
                item, _ = lineage._read(tx, actor, lineage.Ref('SDD_EVIDENCE', evidence_id))
                if item['revision_id'] != revision:
                    continue
                record = dict(kind='SDD_EVIDENCE', id=evidence_id, revision=revision, source_id=snapshot['id'],
                              evidence_type=item['evidence_type'], status=item['status'],
                              digest=item['artifact_digest'], coverage='UNVERIFIED')
                record.update(_execution(tx, actor, snapshot, item, evidence['detail_json']))
                result.append(record)
            for gate in tx.query("SELECT g.GATE_ID FROM CX_SDD_GATES g JOIN CX_SDD_RUNS r ON r.RUN_ID=g.RUN_ID "
                                 "WHERE r.REVISION_ID=:revision ORDER BY g.CREATED_AT DESC,g.GATE_ID "
                                 "FETCH FIRST 4 ROWS ONLY", dict(revision=revision)):
                decision, _ = lineage._read(tx, actor, lineage.Ref('SDD_GATE', gate['gate_id']))
                run, _ = lineage._read(tx, actor, lineage.Ref('SDD_RUN', decision['run_id']))
                if run['revision_id'] == revision:
                    result.append(dict(kind='SDD_GATE', revision=revision, id=gate['gate_id'],
                                       run_id=decision['run_id'], gate_kind=decision['gate_kind'],
                                       status=decision['status'], decision=decision['decision']))
        except PermissionError:
            continue
    return result


def _overlaps(before, snapshots):
    if not before:
        return []
    changes = {}
    overlaps = []
    for snapshot in snapshots:
        if (snapshot['repository'], snapshot['policy']) != (before['repository'], before['policy']):
            continue
        for change in _delta(before, snapshot):
            for path in {change['path'], change.get('previous_path', change['path'])}:
                current = snapshot['files'].get(path)
                digest = current['source']['content_digest'] if current else None
                for prior, other in changes.get(path, []):
                    if digest != other:
                        overlaps.append(dict(path=path, left=prior, right=snapshot['id'], status='POTENTIAL_CONFLICT'))
                changes.setdefault(path, []).append((snapshot['id'], digest))
    return overlaps


def _facts(snapshots):
    for snapshot in snapshots:
        for path, file in snapshot['files'].items():
            parts = PurePosixPath(path).parts
            adapter = next((p for p in parts if p in ('pg', 'oracle', 'yashandb')), None)
            for fact in file['index']['facts']:
                yield dict(**fact, path=path, source_id=snapshot['id'], adapter=adapter)


def _previous_definitions(before, changes, adapter):
    """Keep retired definitions separate from current resolution candidates."""
    if not before:
        return
    paths = {c.get('previous_path', c['path']) for c in changes if c['change'] != 'ADDED'}
    for f in _facts([before]):
        if (f['path'] in paths and f['kind'] in ('definition', 'method')
                and (not adapter or f['adapter'] in (None, adapter))):
            file = before['files'][f['path']]
            yield dict(**f, source=file['source'], observed_at=file['observed_at'])


def _edges(facts):
    definitions, imports = defaultdict(list), defaultdict(list)
    for i, fact in enumerate(facts):
        key = fact['source_id'], fact['path']
        if fact['kind'] == 'definition':
            definitions[fact['name']].append(i)
        elif fact['kind'] in ('import', 'module'):
            imports[key + (fact['name'],)].append(fact)
    for i, fact in enumerate(facts):
        if fact['kind'] not in ('call', 'inherits', 'reference') or fact.get('dynamic'):
            continue
        name = fact['name']
        root, _, member = name.partition('.')
        key = fact['source_id'], fact['path']
        bindings = imports[key + (root,)]
        if len(bindings) > 1:
            continue
        if bindings:
            binding = bindings[0]
            if binding['module'].startswith('.') or bool(member) != (binding['kind'] == 'module'):
                continue
            name = member or binding['original']
            module = binding['module'].replace('.', '/')
            paths = {module + '.py', module + '/__init__.py'}
            matches = [j for j in definitions[name] if facts[j]['path'] in paths and not facts[j]['scope']]
        else:
            matches = [j for j in definitions[name] if (facts[j]['source_id'], facts[j]['path']) == key]
        if len(matches) == 1:
            yield i, matches[0]


def project(request, snapshots, before=None, lineage=()):
    changes = []
    if before:
        for position, snapshot in enumerate(snapshots):
            if position and (snapshot['repository'], snapshot['policy']) != (before['repository'], before['policy']):
                continue
            changes.extend(dict(change, source_id=snapshot['id'], previous_source_id=before['id'])
                           for change in _delta(before, snapshot))
    affected = {(d['source_id'], d['path']) for d in changes}
    facts = [f for f in _facts(snapshots) if not request.adapter or f['adapter'] in (None, request.adapter)]
    links = dict(_edges(facts))
    callers = defaultdict(list)
    for i, j in links.items():
        callers[j].append(i)
    locations = defaultdict(list)
    for i, f in enumerate(facts):
        locations[f['source_id'], f['path'], f['scope']].append(i)
    old_names = defaultdict(set)
    if before:
        definitions = defaultdict(set)
        for f in _facts([before]):
            if f['kind'] == 'definition':
                definitions[f['path']].add(f['name'])
        for change in changes:
            old_names[change['source_id']].update(definitions[change.get('previous_path', change['path'])])
    def seed(i):
        f = facts[i]
        if request.symbol and f['kind']=='sql':
            return f['name'] == request.symbol.lower() or (request.adapter and f['dynamic'])
        return (f['name'] == request.symbol if request.symbol else
                ((f['source_id'], f['path']) in affected or f['name'] in old_names[f['source_id']]))
    queue = deque((i, 0) for i in sorted(filter(seed, range(len(facts))),
                  key=lambda i: facts[i]['kind'] != 'definition'))
    visited, evidence = set(), []
    fanout_limited = False
    by_id = {s['id']: s for s in snapshots}
    dispatch = defaultdict(list)
    for j, fact in enumerate(facts):
        if fact['kind'] == 'call' and fact['precision'] == 'LEXICAL' and '.' in fact['name']:
            dispatch[fact['source_id'], fact['path'], fact['name'].rsplit('.', 1)[1]].append(j)
    while queue and len(evidence) < request.limit:
        i, depth = queue.popleft()
        if i in visited:
            continue
        visited.add(i)
        f = facts[i]
        file = by_id[f['source_id']]['files'][f['path']]
        line = f['line']
        record = dict(**f, depth=depth, source=file['source'], observed_at=file['observed_at'],
                      excerpt=file['lines'][line-1] if line <= len(file['lines']) else '')
        if i in links:
            target = facts[links[i]]
            record['target'] = {k:target[k] for k in ('source_id', 'path', 'name', 'line')}
            record['resolution'] = 'INFERRED'
        elif f.get('dynamic') or f['kind'] in {'call', 'inherits', 'implements', 'extends'}:
            record['resolution'] = 'UNRESOLVED'
        if f['kind']=='sql':
            stem = PurePosixPath(f['path']).stem.split('_')[0]
            if stem.isdecimal() and f['path'].lower().endswith('.sql'):
                record['migration'] = stem
            record['coverage'] = 'UNVERIFIED'
        if 'test' in f['path'].lower():
            record['test_evidence'] = 'SUGGESTED_ONLY'
        evidence.append(record)
        if depth >= request.depth:
            continue
        neighbors = list(callers[i])
        if f['kind'] == 'method':
            # Same-file name matches surface possible calls, never a resolved target.
            neighbors.extend(dispatch[f['source_id'], f['path'], f['name']])
        if i in links:
            neighbors.append(links[i])
        if f['scope']:
            parent, _, name = f['scope'].rpartition('.')
            neighbors.extend(j for j in locations[f['source_id'], f['path'], parent]
                             if facts[j]['kind'] == 'definition' and facts[j]['name'] == name)
        if f['kind'] == 'definition':
            scope = (f['scope'] + '.' + f['name']).strip('.')
            neighbors.extend(j for j in locations[f['source_id'], f['path'], scope]
                             if facts[j]['kind'] in {'call','method','implements','extends'})
        if len(neighbors)>request.limit:
            fanout_limited = True
        queue.extend((j, depth+1) for j in neighbors[:request.limit] if j not in visited)
    count, method = context_selection.counter()
    output = dict(parser=code_index.VERSION, token_count_method=method, snapshots=[
        {k:s[k] for k in ('id', 'repository', 'commit', 'latest_sync', 'last_attempt_at')}
        for s in snapshots + ([before] if before else [])],
        changes=[], evidence=[], lineage=[], overlaps=[], truncated=fanout_limited or any(i not in visited for i,_ in queue),
        incomplete=any(file['index']['incomplete'] for s in snapshots + ([before] if before else [])
                       for file in s['files'].values()))
    def fits():
        body = json.dumps(output, ensure_ascii=False)
        return len(body.encode()) <= request.byte_budget and count(body) <= request.token_budget
    for key, rows in [('overlaps', _overlaps(before, snapshots)), ('lineage', lineage),
                      ('changes', changes), ('evidence', evidence)]:
        for row in rows:
            output[key].append(row)
            if not fits():
                output[key].pop()
                output['truncated'] = True
    if before:
        for index, item in enumerate(_previous_definitions(before, changes, request.adapter)):
            if index >= request.limit:
                output['truncated'] = True
                break
            output.setdefault('previous_definitions', []).append(item)
            if not fits():
                output['previous_definitions'].pop()
                if not output['previous_definitions']:
                    del output['previous_definitions']
                output['truncated'] = True
                break
    if not fits():
        raise ContinuityConflict('CODE_BUDGET_TOO_SMALL', 'Snapshot metadata exceeds the context budget')
    return output


def query(actor, value):
    request = CodeGraphQuery.model_validate(value)
    def perform(tx):
        def load(key, bodies):
            return _snapshot(tx, actor, request.security_domain_id, key, bodies=bodies)
        current = load(request.source_ids[0], True)
        snapshots = [current]
        for key in request.source_ids[1:]:
            try:
                snapshots.append(load(key, True))
            except PermissionError:
                continue
        before = load(request.previous_source_id, True) if request.previous_source_id else None
        def history():
            if not request.include_lineage:
                return []
            return [item for s in snapshots for item in _lineage(tx, actor, request.security_domain_id, s)]
        lineage = history()
        result = project(request, snapshots, before, lineage)
        if lineage != history():
            raise ContinuityConflict('STALE_CONTENT', 'Task evidence changed during traversal')
        for snapshot in snapshots + ([before] if before else []):
            if load(snapshot['id'], False) != _metadata(snapshot):
                raise ContinuityConflict('STALE_CONTENT', 'Source changed during traversal')
        sync.identity_api._audit_tx(tx, actor, 'CODE_GRAPH_READ', 'AGENT_SOURCE', current['id'],
                                    'ALLOW', 'Authorized revision-bound code projection',
                                    detail={'commit': current['commit'], 'truncated': result['truncated']})
        return result
    return sync.connection.execute_transaction_callback(perform)
