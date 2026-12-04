from pathlib import Path
import re


def test_reachable_excludes_start_when_pg_returns_numeric_ids(monkeypatch):
    from lib import graph_api

    cycle = {"1": 2, "2": 1}
    monkeypatch.setattr(graph_api, "_relational_neighbors",
                        lambda current, *args, **kwargs: [{"neighbor_id": cycle[str(current)]}])
    assert graph_api.get_reachable("1", max_hops=3) == [{"neighbor_id": 2}]


def test_scoped_graph_reads_supply_only_referenced_binds(monkeypatch):
    from lib import graph_api, identity_api

    monkeypatch.setattr(identity_api, "effective_access", lambda *_: {"decision": "DENY"})
    monkeypatch.setattr(identity_api, "_agent_visibility_clause", lambda actor: "p.PRINCIPAL_ID=:principal_id")
    reads = []

    def check(sql, params):
        assert set(re.findall(r":([a-z_]+)", sql)) == set(params)
        assert params["principal_id"] == "scoped-reader"
        reads.append(sql)

    def query(sql, params):
        check(sql, params)
        return []

    monkeypatch.setattr(graph_api, "execute_query", query)
    monkeypatch.setattr(graph_api, "execute_query_one", check)
    assert graph_api.get_entity_context("123", principal_id="scoped-reader") is None
    assert "entity.VISIBILITY" in reads[0]
    assert graph_api.get_neighbors("123", principal_id="scoped-reader") == []
    assert len(reads) == 3
    assert all("origin.VISIBILITY" in sql for sql in reads[1:])


def test_graph_neighbors_and_paths_inherit_caller_authorization():
    root = Path(__file__).resolve().parents[1]
    graph = (root / "lib" / "graph_api.py").read_text(encoding="utf-8")
    relational = graph.split("def _relational_neighbors", 1)[1].split("def get_neighbors", 1)[0]
    assert "_target_visibility_clause(principal_id)" in relational
    assert '_target_visibility_clause(principal_id, "source")' in relational
    reachable = graph.split("def get_reachable", 1)[1].split("def get_shortest_path", 1)[0]
    assert "principal_id=principal_id" in reachable
    shortest = graph.split("def get_shortest_path", 1)[1].split("def find_similar_entities", 1)[0]
    assert "principal_id=principal_id" in shortest
    context = graph.split("def get_entity_context", 1)[1]
    assert "principal_id=principal_id" in context


def test_graph_http_mcp_and_unified_search_pass_principal_identity():
    root = Path(__file__).resolve().parents[1]
    server = (root / "visualization" / "server.py").read_text(encoding="utf-8")
    assert "graph_api.get_neighbors(entity_id, principal_id=self._graph_actor())" in server
    assert "graph_api.get_entity_context(" in server
    assert "principal_id=self._graph_actor()" in server
    search = (root / "lib" / "search_api.py").read_text(encoding="utf-8")
    graph_search = search.split('elif strategy == "graph"', 1)[1].split('elif strategy == "hybrid"', 1)[0]
    assert "principal_id=principal_id" in graph_search
    mcp = (root / "lib" / "mcp_server.py").read_text(encoding="utf-8")
    assert "principal_id=authenticated_agent" in mcp.split('elif name == "graph_neighbors"', 1)[1]
