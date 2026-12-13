"""Bound graph projection reads to the exact preauthorized window."""
import sqlite3
import pytest

from lib import knowledge_api


@pytest.mark.parametrize("dialect", ["oracle", "postgresql", "yashandb"])
def test_graph_order_uses_only_visible_knowledge_neighbours(monkeypatch, dialect):
    from lib import continuity_promotions

    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    db.create_function("TO_CHAR", 2, lambda v, fmt: v)
    db.executescript("""
        CREATE TABLE entities(entity_id,entity_type,title,content,summary,category,importance,status,
            owned_by_agent,source_agent,visibility,retrieval_count,created_at,updated_at);
        CREATE TABLE knowledge_meta(entity_id,entity_type,domain,topic,difficulty,review_count,last_reviewed,next_review);
        CREATE TABLE entity_edges(source_id,target_id);
        INSERT INTO entities(entity_id,entity_type,created_at,visibility) VALUES
            ('a','KNOWLEDGE',1,'PUBLIC'),('b','KNOWLEDGE',2,'PUBLIC'),
            ('c','KNOWLEDGE',3,'PUBLIC'),('d','KNOWLEDGE',4,'PUBLIC'),
            ('x','KNOWLEDGE',5,'PRIVATE'),('m','MEMORY',6,'PUBLIC');
        INSERT INTO knowledge_meta(entity_id,entity_type) SELECT entity_id,entity_type FROM entities;
        INSERT INTO entity_edges VALUES ('a','b'),('b','a'),('b','b'),('x','c'),('d','m');
    """)
    def query(sql, params):
        sql = sql.replace("OFFSET :off ROWS FETCH NEXT :lim ROWS ONLY", "LIMIT :lim OFFSET :off")
        return [dict(row) for row in db.execute(sql, params)]

    monkeypatch.setattr(knowledge_api, "DATABASE_DIALECT", dialect)
    monkeypatch.setattr(knowledge_api, "execute_query", query)
    monkeypatch.setattr(knowledge_api.identity_api, "effective_access", lambda *_: {"decision": "DENY"})
    monkeypatch.setattr(knowledge_api.identity_api, "_agent_visibility_clause", lambda *_: ":principal_id")
    monkeypatch.setattr(knowledge_api, "knowledge_access_predicate",
                        lambda alias, bind: f"({alias}.visibility='PUBLIC' OR {alias}.owned_by_agent={bind})")
    monkeypatch.setattr(continuity_promotions, "original_source_contexts", lambda *_: {})
    try:
        rows = knowledge_api.search_knowledge(principal_id="reader", connected_first=True)
        assert [r["entity_id"] for r in rows] == ["b", "a", "d", "c"]
        page = knowledge_api.search_knowledge(principal_id="reader", connected_first=True, offset=1, limit=2)
        assert page == rows[1:3]
    finally:
        db.close()


def test_graph_details_batches_edges_without_disclosing_outside_endpoints(monkeypatch):
    queries = []
    def query(sql, params):
        queries.append((sql, params))
        if 'FROM ENTITY_EDGES' in sql:
            return [dict(edge_id='inside', source_id='a', target_id='b'),
                    dict(edge_id='outside', source_id='a', target_id='hidden')]
        return [dict(entity_id='a', organization_chain_json='[{"organization_id":"org"}]',
                     responsible_groups_json='[]', execution_groups_json='[]'),
                dict(entity_id='hidden', organization_chain_json='[]')]
    monkeypatch.setattr(knowledge_api, 'execute_query', query)
    result = knowledge_api.knowledge_graph_details(['a', 'b', 'a'])
    assert len(queries) == 2
    assert queries[0][1] == queries[1][1] == dict(graph_entity_0='a', graph_entity_1='b')
    assert 'SOURCE_ID IN (' in queries[0][0] and 'AND TARGET_ID IN (' in queries[0][0]
    assert [edge['edge_id'] for edge in result['edges']] == ['inside']
    assert set(result['contexts']) == {'a'}
    assert result['contexts']['a']['organization_chain'] == [dict(organization_id='org')]


def test_graph_details_empty_window_never_reads_database(monkeypatch):
    monkeypatch.setattr(knowledge_api, 'execute_query', lambda *_: pytest.fail('Empty window queried'))
    assert knowledge_api.knowledge_graph_details([]) == dict(edges=[], contexts={})
    with pytest.raises(ValueError, match='200'):
        knowledge_api.knowledge_graph_details(range(201))
