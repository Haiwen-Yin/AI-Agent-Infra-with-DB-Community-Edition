"""Short-lived, budgeted context assemblies with exact input-use receipts.

The prepared rows are not long-term memory and are not delivery evidence.
Only consume() passes a freshly authorized payload to a trusted model adapter.
"""
from datetime import datetime, timedelta, timezone
import hashlib
import json
import logging

from . import connection, identity_api, continuity_work as work, continuity_handoff as handoff
from .continuity_contracts import AssemblyRequest, request_digest
from .continuity_sources import resolve,resolve_many
from .continuity_state import ContinuityError, ContinuityConflict, require_not_expired, require_idempotent_request
from . import context_selection
from . import knowledge_applicability

_logger = logging.getLogger(__name__)


def _write_batch(tx, statement, rows):
    """Use the adapter batch facade, retaining explicit legacy-reader support."""
    if not rows:
        return 0
    batch = getattr(tx, 'execute_many', None)
    if callable(batch):
        return batch(statement, rows)
    _logger.info('batch_dml method=serial_fallback reason=legacy_transaction rows=%d', len(rows))
    return sum(tx.execute(statement, params) for params in rows)


def schema_statements(dialect):
    if dialect not in {'pg','postgresql','oracle','yashandb'}:
        raise ValueError('unsupported database adapter')
    return [
        "CREATE TABLE CX_CONTEXT_ASSEMBLIES (ASSEMBLY_ID VARCHAR(128) PRIMARY KEY, REQUEST_ID VARCHAR(128) NOT NULL, "
        "PRINCIPAL_ID VARCHAR(128) NOT NULL REFERENCES CX_PRINCIPALS(PRINCIPAL_ID), "
        "SECURITY_DOMAIN_ID VARCHAR(128) NOT NULL REFERENCES CX_SECURITY_DOMAINS(SECURITY_DOMAIN_ID), "
        "POLICY_VERSION INTEGER NOT NULL, RETRIEVAL_POLICY VARCHAR(64) NOT NULL, TOKEN_BUDGET INTEGER NOT NULL CHECK(TOKEN_BUDGET>0), "
        "ENTRY_LIMIT INTEGER NOT NULL CHECK(ENTRY_LIMIT>=0), CONTENT_DIGEST VARCHAR(64) NOT NULL, "
        "STATUS VARCHAR(24) NOT NULL CHECK(STATUS IN ('PREPARED','SENDING','SENT','UNOBSERVED')), "
        "PURPOSE VARCHAR(1000) NOT NULL, EXPIRES_AT TIMESTAMP NOT NULL, CREATED_AT TIMESTAMP DEFAULT CURRENT_TIMESTAMP NOT NULL, "
        "IDEMPOTENCY_KEY VARCHAR(128) NOT NULL, REQUEST_DIGEST VARCHAR(64) NOT NULL, UNIQUE(PRINCIPAL_ID,IDEMPOTENCY_KEY))",
        "CREATE TABLE CX_CONTEXT_ASSEMBLY_ITEMS (ASSEMBLY_ID VARCHAR(128) NOT NULL REFERENCES CX_CONTEXT_ASSEMBLIES(ASSEMBLY_ID), "
        "ITEM_NO INTEGER NOT NULL CHECK(ITEM_NO>0), FAMILY VARCHAR(24) NOT NULL, ENTITY_ID VARCHAR(128) NOT NULL, "
        "REVISION_ID VARCHAR(128) NOT NULL, CONTENT_DIGEST VARCHAR(64) NOT NULL, RENDERED_DIGEST VARCHAR(64) NOT NULL, "
        "RENDERED_TOKENS INTEGER NOT NULL CHECK(RENDERED_TOKENS>=0), AUTHORIZED_SCOPE VARCHAR(128) NOT NULL, "
        "SELECTION_REASON VARCHAR(64) NOT NULL, RANK_SCORE INTEGER NOT NULL, REDACTION_STATE VARCHAR(24) NOT NULL, "
        "PRIMARY KEY(ASSEMBLY_ID,ITEM_NO))",
        "CREATE TABLE CX_CONTEXT_ITEM_GRANTS (ASSEMBLY_ID VARCHAR(128) NOT NULL, ITEM_NO INTEGER NOT NULL, "
        "PUBLICATION_ID VARCHAR(128) NOT NULL, PRIMARY KEY(ASSEMBLY_ID,ITEM_NO), "
        "FOREIGN KEY(ASSEMBLY_ID,ITEM_NO) REFERENCES CX_CONTEXT_ASSEMBLY_ITEMS(ASSEMBLY_ID,ITEM_NO))",
        "CREATE TABLE CX_CONTEXT_INPUT_USES (USE_ID VARCHAR(128) PRIMARY KEY, "
        "ASSEMBLY_ID VARCHAR(128) NOT NULL UNIQUE REFERENCES CX_CONTEXT_ASSEMBLIES(ASSEMBLY_ID), "
        "PRINCIPAL_ID VARCHAR(128) NOT NULL REFERENCES CX_PRINCIPALS(PRINCIPAL_ID), "
        "CONTENT_DIGEST VARCHAR(64) NOT NULL, ITEM_COUNT INTEGER NOT NULL CHECK(ITEM_COUNT>=0), "
        "STATUS VARCHAR(24) NOT NULL CHECK(STATUS IN ('SENDING','SENT','UNOBSERVED')), "
        "CREATED_AT TIMESTAMP DEFAULT CURRENT_TIMESTAMP NOT NULL, COMPLETED_AT TIMESTAMP)",
    ]


def _digest(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def _render(value):
    return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':'))


def _planned_policy(policy):
    return policy.endswith(('QUERY_METADATA_BUDGET_V1','QUERY_METADATA_BUDGET_SOURCE_CONTEXT_V2',
        'QUERY_HYBRID_BUDGET_SOURCE_CONTEXT_V3'))


def _intent_policy(policy):
    return policy.removeprefix('ASSET_').startswith('INTENT_')


def _source_context_policy(policy):
    return policy.endswith(('SOURCE_CONTEXT_V2','SOURCE_CONTEXT_V3'))


def _source_text(resolved,*,include_context):
    # Exact source bytes remain unchanged. New assemblies bind their separate
    # applicability envelope into rendered text and budget/receipt digests.
    # Historical assemblies retain their original rendering contract.
    if include_context and resolved.get('source_context'):
        return _render(dict(source=resolved['source'],source_context=resolved['source_context'],
            content=resolved['text']))
    return resolved['text']


def _item(family,entity,revision,digest,text,domain):
    return dict(family=family,entity_id=entity,revision_id=str(revision),content_digest=digest,text=text,
                authorized_scope=domain,rendered_digest=_digest(text),rendered_tokens=len(text.encode('utf-8')))


def _work_item(tx,actor,domain,work_id,revision=None,*,anchor=False):
    record=work._read_work(tx,actor,work_id,revision)
    if record['security_domain_id']!=domain:
        raise PermissionError('An explicit context publication is required')
    content = record['content']
    if anchor and int(record['revision_no']) > 1:
        first = work._read_work(tx,actor,work_id,1)
        if first['security_domain_id'] != domain or first['version'] != record['version']:
            raise ContinuityConflict('STALE_CONTENT','Work changed during intent review')
        original = first['content']
        # A historical objective is evidence, never an instruction to revert a later revision.
        changes = {key: original[key] for key in ('objective','criteria','constraints')
                   if original[key] != content[key]}
        if changes:
            content = dict(current_requirements=content, current_revision=record['revision_no'],
                           historical_only_revision_1=changes,
                           original_digest=first['content_digest'])
    return _item('WORK',work_id,record['revision_no'],record['content_digest'],_render(content),domain)


def _handoff_item(tx,actor,domain,handoff_id,revision=None):
    record=handoff._read_handoff(tx,actor,handoff_id,revision)
    if record['expired']:
        raise ContinuityConflict('EXPIRED','The handoff expired')
    if record.get('resume_checkpoint') and not record['executable']:
        raise ContinuityConflict('REPLACEMENT_UNAVAILABLE', 'The replacement handoff requires a current acceptance')
    source=dict(family='HANDOFF',entity_id=handoff_id,revision_id=str(record['revision_no']),content_digest=record['content_digest'])
    resolved=resolve(tx,actor,domain,source)
    return _item('HANDOFF',handoff_id,record['revision_no'],record['content_digest'],resolved['text'],domain)


def _reuse_eligible(request, *, asset_scope, source_reader):
    # Candidate discovery has no durable corpus revision. A hybrid query must
    # run again so newly published or newly authorized knowledge can participate.
    return (not asset_scope and source_reader is None and bool(request.work_contract_id)
            and bool(request.model_name) and not request.handoff_id and request.knowledge_retrieval is None
            and all(source.family.value == 'SOURCE' for source in (*request.sources, *request.mandatory_sources)))


def _preparation_digest(request, scope):
    fields = request.model_dump(mode='json', exclude={'request_id', 'idempotency_key', 'reuse_assembly_id'})
    return _digest(_render({'request': fields, 'runtime': scope, 'work_rendering': 'intent-v1'}))


def _observation(tx, actor, assembly_id, action):
    row = tx.query_one(
        "SELECT DETAIL_JSON FROM CX_SECURITY_EVENTS WHERE PRINCIPAL_ID=:actor AND RESOURCE_ID=:assembly "
        "AND RESOURCE_TYPE='CONTEXT_ASSEMBLY' AND ACTION_NAME=:action_name",
        {'actor': actor, 'assembly': assembly_id, 'action_name': action})
    if not row:
        return None
    detail = row['detail_json']
    return json.loads(detail.read() if hasattr(detail, 'read') else detail)


def preparation_evidence(tx, actor, assembly_id):
    return _observation(tx, actor, assembly_id, 'CONTEXT_PREPARATION_OBSERVED')


def retrieval_evidence(tx, actor, assembly_id):
    return _observation(tx, actor, assembly_id, 'CONTEXT_RETRIEVAL_OBSERVED')


def _record_preparation(tx, actor, request, assembly_id, digest, *, previous=None, eligible=False):
    report = {'state': 'REUSED' if previous else 'PREPARED', 'eligible': eligible,
              'candidate_selection_skipped': bool(previous), 'budget_selection_skipped': bool(previous),
              'embedding_retrieval_requested': request.knowledge_retrieval is not None}
    if previous:
        report['prior_assembly_id'] = previous
    identity_api._audit_tx(tx, actor, 'CONTEXT_PREPARATION_OBSERVED', 'CONTEXT_ASSEMBLY', assembly_id,
                          'ALLOW', request.purpose, detail={**report, 'preparation_digest': digest})
    return report


def _reuse_authorized(tx, actor, request, digest):
    """Use only the actor and domain just locked and authorized by assemble."""
    previous_id = request.reuse_assembly_id
    evidence = preparation_evidence(tx, actor, previous_id)
    # Scope is part of the preparation digest. A previous hit may be used
    # only in that same explicit turn and branch. Unscoped clients retain
    # their original one-hop contract.
    allowed_states = ('PREPARED', 'REUSED') if request.reuse_scope else ('PREPARED',)
    if (not evidence or evidence['state'] not in allowed_states or not evidence['eligible']
            or evidence['preparation_digest'] != digest):
        return None
    # Keep the scope in the lookup itself. Independent reads and sends enter
    # through _read and perform their own authorization in their transaction.
    prior = tx.query_one(
        "SELECT a.*,p.PERMISSION_VERSION AS CURRENT_PERMISSION_VERSION FROM CX_CONTEXT_ASSEMBLIES a "
        "JOIN CX_PRINCIPALS p ON p.PRINCIPAL_ID=a.PRINCIPAL_ID WHERE a.ASSEMBLY_ID=:assembly "
        "AND a.PRINCIPAL_ID=:actor AND a.SECURITY_DOMAIN_ID=:domain AND p.STATUS='ACTIVE'",
        dict(assembly=previous_id,actor=actor,domain=request.security_domain_id))
    if (not prior or prior['status'] not in {'PREPARED', 'SENT'}
            or int(prior['policy_version']) != int(prior['current_permission_version'])):
        return None
    try:
        record = _read_content(tx, actor, previous_id, prior, historical=False)
    except PermissionError:
        return None
    except ContinuityConflict as exc:
        if exc.code in {'EXPIRED', 'STALE_CONTENT', 'RETIRED', 'REVISION_UNAVAILABLE'}:
            return None
        raise
    if (record['unavailable_representation_count'] or any(
                item['representation'] != 'COMPLETE' for item in record['representations'])):
        return None
    root = tx.query_one(
        "SELECT VERSION,STATUS,SECURITY_DOMAIN_ID FROM CX_WORK_CONTRACTS WHERE WORK_CONTRACT_ID=:work_id FOR UPDATE",
        {'work_id': request.work_contract_id})
    original_work = next((item for item in record['items'] if item['family'] == 'WORK'), None)
    if (not root or root['security_domain_id'] != request.security_domain_id
            or root['status'] not in {'OPEN', 'IN_PROGRESS', 'BLOCKED'} or not original_work
            or str(root['version']) != str(original_work['revision_id'])):
        return None

    assembly_id = work._id('CA')
    tx.execute("INSERT INTO CX_CONTEXT_ASSEMBLIES(ASSEMBLY_ID,REQUEST_ID,PRINCIPAL_ID,SECURITY_DOMAIN_ID,"
               "POLICY_VERSION,RETRIEVAL_POLICY,TOKEN_BUDGET,ENTRY_LIMIT,CONTENT_DIGEST,STATUS,PURPOSE,EXPIRES_AT,"
               "IDEMPOTENCY_KEY,REQUEST_DIGEST) SELECT :fresh,:request_id,PRINCIPAL_ID,SECURITY_DOMAIN_ID,"
               "POLICY_VERSION,RETRIEVAL_POLICY,TOKEN_BUDGET,ENTRY_LIMIT,CONTENT_DIGEST,'PREPARED',PURPOSE,"
               "EXPIRES_AT,:idem_key,:digest FROM CX_CONTEXT_ASSEMBLIES WHERE ASSEMBLY_ID=:previous",
               {'fresh': assembly_id, 'request_id': request.request_id, 'idem_key': request.idempotency_key,
                'digest': request_digest(actor, 'CONTEXT_ASSEMBLE', request), 'previous': previous_id})
    for table, fields, projection in (
        ('CX_CONTEXT_ASSEMBLY_ITEMS', 'ITEM_NO,FAMILY,ENTITY_ID,REVISION_ID,CONTENT_DIGEST,RENDERED_DIGEST,'
         'RENDERED_TOKENS,AUTHORIZED_SCOPE,SELECTION_REASON,RANK_SCORE,REDACTION_STATE', None),
        ('CX_CONTEXT_ITEM_GRANTS', 'ITEM_NO,PUBLICATION_ID', None),
        ('CX_CONTEXT_BUDGETS', 'COUNT_METHOD,MODEL_NAME,CONTEXT_WINDOW,OUTPUT_RESERVE,SYSTEM_TOKENS,'
         'TOOL_TOKENS,SOURCE_BUDGET,BYTE_BUDGET,QUERY_DIGEST', None),
        ('CX_CONTEXT_REPRESENTATIONS', 'SOURCE_NO,ITEM_NO,FAMILY,ENTITY_ID,REVISION_ID,CONTENT_DIGEST,'
         'RENDERED_DIGEST,REPRESENTATION,SELECTION_REASON,RANK_SCORE,TOKEN_COUNT,BYTE_COUNT', "'PREPARED'"),
    ):
        extra_column = ',DELIVERY_STATUS' if projection else ''
        extra_value = ',' + projection if projection else ''
        tx.execute(f"INSERT INTO {table}(ASSEMBLY_ID,{fields}{extra_column}) "
                   f"SELECT :fresh,{fields}{extra_value} FROM {table} WHERE ASSEMBLY_ID=:previous",
                   {'fresh': assembly_id, 'previous': previous_id})
    preparation = _record_preparation(tx, actor, request, assembly_id, digest,
                                      previous=previous_id, eligible=request.reuse_scope is not None)
    count, _ = context_selection.counter(request.model_name)
    rendered_tokens = sum(int(item['rendered_tokens']) for item in record['items'])
    rendered_tokens += max(0, record['item_count'] - 1) * count('\n\n')
    return {'assembly_id': assembly_id, 'status': 'PREPARED', 'content_digest': record['content_digest'],
            'item_count': record['item_count'], 'rendered_tokens': rendered_tokens,
            'token_count_method': record['token_count_method'], 'omitted_count': 0, 'replayed': False,
            'preparation': preparation}


def assemble(actor,value,*,transaction=None,_asset_scope=False,_source_reader=None,_runtime_scope=None,
             _reuse_previous=True):
    request=value if isinstance(value,AssemblyRequest) else AssemblyRequest.model_validate(value)
    planned=bool(request.query_text or request.context_window or request.mandatory_sources or request.allow_partial or request.model_name
                 or request.system_text or request.tool_text or request.output_reserve or request.byte_budget != 1048576
                 or request.applicability is not None or request.knowledge_retrieval is not None)
    applicability=knowledge_applicability.constraints(request.query_text,request.applicability)
    operation='ASSET_CONTEXT_ASSEMBLE' if _asset_scope else 'CONTEXT_ASSEMBLE'
    eligible=request.allow_preparation_reuse and _reuse_eligible(
        request, asset_scope=_asset_scope, source_reader=_source_reader)
    preparation_digest=_preparation_digest(request, _runtime_scope) if request.allow_preparation_reuse else None
    def perform(tx):
        # Repeated reads of the same Work and its sources share only this
        # preparation's decisions. Never share them with consume or the next hop.
        if eligible:
            with identity_api.cached_authorization():
                return prepare(tx)
        return prepare(tx)

    def prepare(tx):
        work._authorize(tx,actor,request.security_domain_id,write=False)
        existing=tx.query_one("SELECT ASSEMBLY_ID,REQUEST_DIGEST FROM CX_CONTEXT_ASSEMBLIES WHERE PRINCIPAL_ID=:actor AND IDEMPOTENCY_KEY=:key",
                              {'actor':actor,'key':request.idempotency_key})
        if existing:
            require_idempotent_request(existing['request_digest'],request_digest(actor,operation,request))
            # Replay cannot extend TTL or bypass current source authorization.
            return dict(_read(tx,actor,existing['assembly_id']),replayed=True)
        if eligible and _reuse_previous and request.reuse_assembly_id:
            reused = _reuse_authorized(tx, actor, request, preparation_digest)
            if reused:
                return reused
        available=[]
        if request.work_contract_id:
            available.append({**_work_item(tx,actor,request.security_domain_id,request.work_contract_id,anchor=True), 'mandatory': True})
        if request.handoff_id:
            available.append({**_handoff_item(tx,actor,request.security_domain_id,request.handoff_id), 'mandatory': True})
        plan=context_selection.budget(request) if planned else None
        selection_options={'reader':_source_reader} if _source_reader is not None else {}
        retrieval = {}
        if request.knowledge_retrieval:
            selection_options['observation'] = retrieval
        candidates=context_selection.select_sources(tx,actor,request,**selection_options) if planned else [dict(source=source,mandatory=False,rank_score=1) for source in request.sources]
        excluded=[];load_candidates=[]
        for candidate in candidates:
            source=candidate['source']
            if planned and not candidate['mandatory'] and candidate['rank_score']==0:
                excluded.append(dict(family=source.family.value,entity_id=source.entity_id,revision_id=source.revision_id,
                                     content_digest=source.content_digest,representation='OMITTED',selection_reason='NO_RELEVANCE',rank_score=0))
                continue
            load_candidates.append(candidate)
        resolved_sources=resolve_many(tx,actor,request.security_domain_id,[item['source'] for item in load_candidates],purpose=request.purpose)
        for candidate,resolved in zip(load_candidates,resolved_sources):
            source=candidate['source']
            if (source.family.value in {'KNOWLEDGE','MEMORY','EXPERIENCE','SKILL','SOURCE'}
                    and not knowledge_applicability.matches(dict(content=resolved['text'],source_context=resolved.get('source_context')),applicability)):
                if candidate['mandatory']:
                    raise ContinuityConflict('SOURCE_NOT_APPLICABLE','A mandatory source does not satisfy the requested applicability')
                excluded.append(dict(family=source.family.value,entity_id=source.entity_id,revision_id=source.revision_id,
                    content_digest=source.content_digest,representation='OMITTED',selection_reason='SOURCE_NOT_APPLICABLE',rank_score=candidate['rank_score']))
                continue
            available.append(dict(_item(source.family.value,source.entity_id,source.revision_id,source.content_digest,
                                   _source_text(resolved,include_context=True),request.security_domain_id),
                                   complete_required=bool(resolved.get('source_context')),publication_id=resolved.get('publication_id'),
                                   mandatory=candidate['mandatory'],rank_score=candidate['rank_score'],
                                   **({'selection_reason':candidate['selection_reason']} if 'selection_reason' in candidate else {})))
        selected=[]
        seen=set()
        used=0
        used_bytes=0
        count=plan['count'] if planned else lambda text:len(text.encode('utf-8'))
        limit=plan['source_budget'] if planned else request.token_budget
        for item in sorted(available, key=lambda value: (not value.get('mandatory', False), available.index(value))):
            key=(item['family'],item['entity_id'],item['revision_id'])
            cost=count(item['text'])+(count('\n\n') if selected else 0)
            byte_cost=len(item['text'].encode('utf-8'))+(2 if selected else 0)
            if key in seen:
                continue
            if item.get('mandatory') and (len(selected) >= request.entry_limit or used + cost > limit or used_bytes + byte_cost > request.byte_budget):
                raise ContinuityConflict('MANDATORY_CONTEXT_EXCEEDS_BUDGET','A mandatory Work or Handoff source does not fit the requested context budget')
            if len(selected)>=request.entry_limit or used+cost>limit or used_bytes+byte_cost>request.byte_budget:
                excerpt=None
                if planned and request.allow_partial and not item.get('complete_required') and len(selected)<request.entry_limit:
                    excerpt=context_selection.partial(item['text'],count,limit-used-(count('\n\n') if selected else 0),
                                                       request.byte_budget-used_bytes-(2 if selected else 0))
                if excerpt:
                    item=dict(item,text=excerpt,rendered_digest=_digest(excerpt),rendered_tokens=count(excerpt),representation='PARTIAL')
                    cost=count(excerpt)+(count('\n\n') if selected else 0)
                    byte_cost=len(excerpt.encode('utf-8'))+(2 if selected else 0)
                else:
                    if planned:
                        excluded.append(dict(item,representation='OMITTED',selection_reason='BUDGET_OR_ENTRY_LIMIT'))
                    continue
            if not planned and used+cost>request.token_budget:
                continue
            item=dict(item,rendered_tokens=count(item['text']))
            selected.append(item)
            seen.add(key)
            used+=cost
            used_bytes+=byte_cost
        body='\n\n'.join(item['text'] for item in selected)
        assembly_id=work._id('CA')
        policy=tx.query_one("SELECT PERMISSION_VERSION FROM CX_PRINCIPALS WHERE PRINCIPAL_ID=:actor",{'actor':actor})
        tx.execute("INSERT INTO CX_CONTEXT_ASSEMBLIES(ASSEMBLY_ID,REQUEST_ID,PRINCIPAL_ID,SECURITY_DOMAIN_ID,POLICY_VERSION,RETRIEVAL_POLICY,"
                   "TOKEN_BUDGET,ENTRY_LIMIT,CONTENT_DIGEST,STATUS,PURPOSE,EXPIRES_AT,IDEMPOTENCY_KEY,REQUEST_DIGEST) "
                   "VALUES(:assembly,:request_id,:actor,:domain,:policy,:retrieval_policy,:budget,:entries,:digest,'PREPARED',:purpose,:expires,:key,:request_digest)",
                   {'assembly':assembly_id,'request_id':request.request_id,'actor':actor,'domain':request.security_domain_id,
                    'policy':int(policy['permission_version']),'budget':request.token_budget,'entries':request.entry_limit,'digest':_digest(body),
                    'purpose':request.purpose,'expires':(datetime.now(timezone.utc)+timedelta(seconds=request.ttl_seconds)).replace(tzinfo=None),
                    'key':request.idempotency_key,'request_digest':request_digest(actor,operation,request),
                    'retrieval_policy':('ASSET_' if _asset_scope else '')+('INTENT_' if request.work_contract_id else '')+('QUERY_HYBRID_BUDGET_SOURCE_CONTEXT_V3' if request.knowledge_retrieval else
                        'QUERY_METADATA_BUDGET_SOURCE_CONTEXT_V2' if planned else 'EXPLICIT_SOURCE_CONTEXT_V2')})
        _write_batch(tx,"INSERT INTO CX_CONTEXT_ASSEMBLY_ITEMS(ASSEMBLY_ID,ITEM_NO,FAMILY,ENTITY_ID,REVISION_ID,CONTENT_DIGEST,RENDERED_DIGEST,"
                       "RENDERED_TOKENS,AUTHORIZED_SCOPE,SELECTION_REASON,RANK_SCORE,REDACTION_STATE) "
                       "VALUES(:assembly,:v_item_no,:family,:entity,:revision,:digest,:rendered,:tokens,:scope,'EXPLICIT_REQUEST',:v_rank_score,'NONE')",
                       [{'assembly':assembly_id,'v_item_no':number,'family':item['family'],'entity':item['entity_id'],'revision':item['revision_id'],
                        'digest':item['content_digest'],'rendered':item['rendered_digest'],'tokens':item['rendered_tokens'],
                        'scope':item['authorized_scope'],'v_rank_score':len(selected)-number+1}
                        for number,item in enumerate(selected,1)])
        _write_batch(tx,"INSERT INTO CX_CONTEXT_ITEM_GRANTS(ASSEMBLY_ID,ITEM_NO,PUBLICATION_ID) VALUES(:assembly,:item_no,:publication)",
                     [{'assembly':assembly_id,'item_no':number,'publication':item['publication_id']}
                      for number,item in enumerate(selected,1) if item.get('publication_id')])
        identity_api._audit_tx(tx,actor,'CONTEXT_PREPARED','CONTEXT_ASSEMBLY',assembly_id,'ALLOW',request.purpose)
        if retrieval:
            identity_api._audit_tx(tx, actor, 'CONTEXT_RETRIEVAL_OBSERVED', 'CONTEXT_ASSEMBLY', assembly_id,
                                  'ALLOW', request.purpose, detail=retrieval)
        if planned:
            tx.execute("INSERT INTO CX_CONTEXT_BUDGETS(ASSEMBLY_ID,COUNT_METHOD,MODEL_NAME,CONTEXT_WINDOW,OUTPUT_RESERVE,SYSTEM_TOKENS,TOOL_TOKENS,SOURCE_BUDGET,BYTE_BUDGET,QUERY_DIGEST) "
                       "VALUES(:assembly,:method,:model,:window,:output_tokens,:system_tokens,:tool_tokens,:source_budget,:byte_budget,:query_digest)",
                       {'assembly':assembly_id,'method':plan['count_method'],'model':request.model_name or None,'window':plan['context_window'],
                        'output_tokens':plan['output_reserve'],'system_tokens':plan['system_tokens'],'tool_tokens':plan['tool_tokens'],
                        'source_budget':plan['source_budget'],'byte_budget':plan['byte_budget'],'query_digest':_digest(request.query_text)})
            representation_rows=[]
            for number,item in enumerate([*selected,*excluded],1):
                representation=item.get('representation','COMPLETE')
                omitted=representation=='OMITTED'
                representation_rows.append({'assembly':assembly_id,'source_no':number,'item_no':None if omitted else number,'family':item['family'],
                            'entity':item['entity_id'],'revision':item['revision_id'],'digest':item['content_digest'],
                            'rendered':None if omitted else item['rendered_digest'],'representation':representation,
                            'reason':item.get('selection_reason','MANDATORY_SOURCE' if item.get('mandatory') else 'QUERY_RELEVANCE'),
                            'rank_score':item.get('rank_score',1),'tokens':0 if omitted else item['rendered_tokens'],
                            'bytes_used':0 if omitted else len(item['text'].encode('utf-8')),'delivery':'OMITTED' if omitted else 'PREPARED'})
            _write_batch(tx,"INSERT INTO CX_CONTEXT_REPRESENTATIONS(ASSEMBLY_ID,SOURCE_NO,ITEM_NO,FAMILY,ENTITY_ID,REVISION_ID,CONTENT_DIGEST,RENDERED_DIGEST,REPRESENTATION,SELECTION_REASON,RANK_SCORE,TOKEN_COUNT,BYTE_COUNT,DELIVERY_STATUS) "
                         "VALUES(:assembly,:source_no,:item_no,:family,:entity,:revision,:digest,:rendered,:representation,:reason,:rank_score,:tokens,:bytes_used,:delivery)",
                         representation_rows)
        preparation = {}
        if preparation_digest:
            preparation['preparation'] = _record_preparation(
                tx, actor, request, assembly_id, preparation_digest, eligible=bool(eligible and not excluded))
        return {'assembly_id':assembly_id,'status':'PREPARED','content_digest':_digest(body),'item_count':len(selected),
                'rendered_tokens':used,'token_count_method':plan['count_method'] if planned else 'UTF8_UPPER_BOUND',
                'omitted_count':len(excluded),'replayed':False,**preparation}
    return perform(transaction) if transaction is not None else connection.execute_transaction_callback(perform)


def _read(tx,actor,assembly_id,*,historical=False):
    work._lock_actor(tx,actor)
    record=tx.query_one("SELECT * FROM CX_CONTEXT_ASSEMBLIES WHERE ASSEMBLY_ID=:assembly AND PRINCIPAL_ID=:actor",
                        {'assembly':assembly_id,'actor':actor})
    if not record:
        raise PermissionError('Context assembly access denied')
    work._authorize(tx,actor,record['security_domain_id'],write=False)
    return _read_content(tx,actor,assembly_id,record,historical=historical)


def _read_content(tx,actor,assembly_id,record,*,historical):
    if not historical:
        require_not_expired(handoff._utc(record['expires_at']),datetime.now(timezone.utc))
    items=tx.query("SELECT * FROM CX_CONTEXT_ASSEMBLY_ITEMS WHERE ASSEMBLY_ID=:assembly ORDER BY ITEM_NO",{'assembly':assembly_id})
    if record['retrieval_policy'].startswith('ASSET_'):
        from .agent_assets import revalidate_assembly
        revalidate_assembly(tx,actor,assembly_id)
    planned=_planned_policy(record['retrieval_policy'])
    budget=tx.query_one("SELECT * FROM CX_CONTEXT_BUDGETS WHERE ASSEMBLY_ID=:assembly",{'assembly':assembly_id}) if planned else None
    if planned and not budget:
        raise ContinuityError('INTEGRITY_ERROR','Stored context budget is missing')
    representations=tx.query("SELECT * FROM CX_CONTEXT_REPRESENTATIONS WHERE ASSEMBLY_ID=:assembly ORDER BY SOURCE_NO",{'assembly':assembly_id}) if planned else []
    by_item={int(item['item_no']):item for item in representations if item['item_no'] is not None}
    if planned and set(by_item)!={int(item['item_no']) for item in items}:
        raise ContinuityError('INTEGRITY_ERROR','Stored context representations are inconsistent')
    count,method=context_selection.counter(budget.get('model_name') or '') if planned else (lambda text:len(text.encode('utf-8')),'UTF8_UPPER_BOUND')
    if planned and method!=budget['count_method']:
        raise ContinuityError('TOKENIZER_UNAVAILABLE','The original context tokenizer is unavailable')
    # These identifiers bind each item to its original publication. They are
    # metadata only: resolve still rechecks current authority for every source.
    grants={int(row['item_no']):row['publication_id'] for row in tx.query(
        "SELECT ITEM_NO,PUBLICATION_ID FROM CX_CONTEXT_ITEM_GRANTS WHERE ASSEMBLY_ID=:assembly",
        {'assembly':assembly_id})} if any(item['family']!='WORK' for item in items) else {}
    if any(item['authorized_scope']!=record['security_domain_id'] for item in items):
        raise ContinuityError('INTEGRITY_ERROR','Stored assembly scope is inconsistent')
    source_items=[item for item in items if item['family']!='WORK']
    loaded=iter(resolve_many(tx,actor,record['security_domain_id'],
        [{name:item[name] for name in ('family','entity_id','revision_id','content_digest')} for item in source_items],
        purpose=record['purpose'],publication_ids=[grants.get(int(item['item_no'])) for item in source_items],
        require_publication_binding=True))
    texts=[]
    for item in items:
        if item['family']=='WORK':
            resolved=_work_item(tx,actor,record['security_domain_id'],item['entity_id'],int(item['revision_id']),
                                anchor=_intent_policy(record['retrieval_policy']))
        else:
            resolved=next(loaded)
        text=_source_text(resolved,include_context=_source_context_policy(record['retrieval_policy']))
        if planned and by_item[int(item['item_no'])]['representation']=='PARTIAL':
            try:
                text=text.encode('utf-8')[:int(by_item[int(item['item_no'])]['byte_count'])].decode('utf-8')
            except UnicodeDecodeError as exc:
                raise ContinuityError('INTEGRITY_ERROR','Invalid partial context boundary') from exc
        if resolved['content_digest']!=item['content_digest'] or _digest(text)!=item['rendered_digest'] or count(text)!=int(item['rendered_tokens']):
            raise ContinuityError('INTEGRITY_ERROR','Stored assembly item failed integrity validation')
        texts.append(text)
    body='\n\n'.join(texts)
    # Count each chunk and framing separately, matching preparation. Some
    # tokenizers merge across boundaries, so a later whole-text count is not
    # an interchangeable accounting contract.
    tokens=sum(count(text) for text in texts)+max(0,len(texts)-1)*count('\n\n')
    source_limit=int(budget['source_budget']) if planned else int(record['token_budget'])
    if _digest(body)!=record['content_digest'] or len(items)>int(record['entry_limit']) or tokens>source_limit or (planned and len(body.encode('utf-8'))>int(budget['byte_budget'])):
        raise ContinuityError('INTEGRITY_ERROR','Stored assembly failed integrity validation')
    # Omitted entries were not resolved above. Their historical identifiers
    # are still protected metadata: recheck authority before displaying them.
    omitted = [row for row in representations if row['representation']=='OMITTED']
    visible = context_selection.metadata_many(tx, actor, record['security_domain_id'],
        [{key:row[key] for key in ('family','entity_id','revision_id','content_digest')} for row in omitted],
        omit_denied=True) if omitted else []
    denied = {int(row['source_no']) for row, current in zip(omitted, visible) if current is None}
    representations = [row for row in representations if int(row['source_no']) not in denied]
    return {'assembly_id':assembly_id,'status':record['status'],'content_digest':record['content_digest'],
            'request_id':record['request_id'],'expires_at':record['expires_at'],'purpose':record['purpose'],
            'policy_version':int(record['policy_version']),'retrieval_policy':record['retrieval_policy'],
            'token_budget':int(record['token_budget']),'entry_limit':int(record['entry_limit']),
            'item_count':len(items),'items':items,'text':body,'token_count_method':method,
            'budget':budget,'representations':representations,
            'unavailable_representation_count':len(denied)}


def read_assembly(actor,assembly_id):
    return connection.execute_transaction_callback(lambda tx:_read(tx,actor,assembly_id))


def confirmed_complete_sources(actor,assembly_id):
    """Only a currently authorized, confirmed full receipt can suppress input."""
    def perform(tx):
        record=_read(tx,actor,assembly_id)
        return [{key:item[key] for key in ('family','entity_id','revision_id','content_digest')}
                for item in record['representations']
                if item['representation']=='COMPLETE' and item['delivery_status']=='CONFIRMED']
    return connection.execute_transaction_callback(perform)


def consume(actor,assembly_id,send,*,authorize=None,on_reserved=None):
    """Call a trusted adapter with the exact freshly authorized context text.

    send is server code, never a user-supplied URL or executable. A send failure
    leaves UNOBSERVED because the remote service may have received the request.
    It is deliberately not automatically retried under a new receipt.
    """
    def reserve(tx):
        if authorize is not None:
            authorize(tx)
        record=_read(tx,actor,assembly_id)
        changed=tx.execute("UPDATE CX_CONTEXT_ASSEMBLIES SET STATUS='SENDING' WHERE ASSEMBLY_ID=:assembly AND STATUS='PREPARED'",
                           {'assembly':assembly_id})
        if changed!=1:
            raise ContinuityConflict('CONTEXT_ALREADY_USED','The assembly already has a model-input attempt')
        use_id=work._id('CU')
        tx.execute("INSERT INTO CX_CONTEXT_INPUT_USES(USE_ID,ASSEMBLY_ID,PRINCIPAL_ID,CONTENT_DIGEST,ITEM_COUNT,STATUS) "
                   "VALUES(:use_id,:assembly,:actor,:digest,:count,'SENDING')",
                   {'use_id':use_id,'assembly':assembly_id,'actor':actor,'digest':record['content_digest'],'count':record['item_count']})
        identity_api._audit_tx(tx,actor,'CONTEXT_INPUT_RESERVED','CONTEXT_ASSEMBLY',assembly_id,'ALLOW','Exact context input reserved')
        if on_reserved is not None:
            on_reserved(tx,record,use_id)
        return record,use_id
    record,use_id=connection.execute_transaction_callback(reserve)
    def finish(status):
        def commit(tx):
            tx.execute("UPDATE CX_CONTEXT_ASSEMBLIES SET STATUS=:status WHERE ASSEMBLY_ID=:assembly AND STATUS='SENDING'",
                       {'assembly':assembly_id,'status':status})
            tx.execute("UPDATE CX_CONTEXT_INPUT_USES SET STATUS=:status,COMPLETED_AT=CURRENT_TIMESTAMP WHERE USE_ID=:use_id AND STATUS='SENDING'",
                       {'use_id':use_id,'status':status})
            if _planned_policy(record['retrieval_policy']):
                tx.execute("UPDATE CX_CONTEXT_REPRESENTATIONS SET DELIVERY_STATUS=:delivery WHERE ASSEMBLY_ID=:assembly AND DELIVERY_STATUS='PREPARED'",
                           {'assembly':assembly_id,'delivery':'CONFIRMED' if status=='SENT' else 'UNOBSERVED'})
            identity_api._audit_tx(tx,actor,'CONTEXT_INPUT_'+status,'CONTEXT_ASSEMBLY',assembly_id,'ALLOW','Context delivery observation')
        connection.execute_transaction_callback(commit)
    try:
        result=send(record['text'])
    except Exception:
        finish('UNOBSERVED')
        raise
    finish('SENT')
    return {'assembly_id':assembly_id,'use_id':use_id,'status':'SENT','content_digest':record['content_digest'],'result':result}
