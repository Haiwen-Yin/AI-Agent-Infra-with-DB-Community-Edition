from lib import knowledge_grounding
from web_app import knowledge_retrieval_search


def test_cards_mark_both_conflicting_sources_and_keep_revisions_without_bodies():
    result = {"items": [dict(entity_id=key, digest="rev", updated_at="2026-12-15",
                             content="body" if key != "C" else "") for key in "ABC"],
              "relationships": [dict(source_entity_id="A", target_entity_id="B", edge_type="CONTRADICTS"),
                                dict(source_entity_id="B", target_entity_id="C", edge_type="RELATED_TO")]}
    cards = knowledge_grounding.search_cards(result)["items"]
    assert [item["conflict_observed"] for item in cards] == [True, True, False]
    assert [item["incomplete_evidence"] for item in cards] == [False, False, True]
    assert all(item["digest"] == "rev" and "content" not in item for item in cards)
    assert result["items"][0]["content"] == "body"
    result["retrieval"] = {"degradations": [{"channel": "graph"}]}
    assert all(item["incomplete_evidence"] for item in knowledge_grounding.search_cards(result)["items"])


def test_dashboard_retrieval_explanation_uses_current_human_scope_and_redacts_content(monkeypatch):
    calls = []

    def search(actor, agent, query, **kwargs):
        calls.append((actor, agent, query, kwargs))
        return {"status": "MATCHED", "count": 1, "retrieval_mode": "HYBRID",
                "retrieval": {"actual_strategy": "HYBRID", "available_channels": ["keyword", "graph"],
                              "ranking_generation_calls": 0},
                "items": [{"entity_id": "K1", "title": "Authorized source", "content": "private body",
                           "retrieval_rank": {"channel_ranks": {"graph": 1}}}],
                "relationships": [{"source_entity_id": "K1", "target_entity_id": "K2", "edge_type": "RELATED"}]}

    monkeypatch.setattr(knowledge_grounding, "search", search)
    result = knowledge_retrieval_search("connect the records", "HYBRID", 200,
                                       {"principal_id": "human-1"})

    assert calls == [("human-1", "human-1", "connect the records",
                      {"limit": 20, "strategy": "hybrid"})]
    assert result["retrieval"]["available_channels"] == ["keyword", "graph"]
    assert result["items"][0]["title"] == "Authorized source"
    assert "content" not in result["items"][0]
    assert result["relationships"][0]["edge_type"] == "RELATED"


def test_dashboard_search_screen_separates_matched_and_queried_signals_without_fake_edges():
    from pathlib import Path

    source = Path(__file__).resolve().parents[1] / "web" / "src" / "App.tsx"
    code = source.read_text(encoding="utf-8")
    assert 'function KnowledgeRetrievalWorkbench' in code
    assert '/api/knowledge/search?' in code
    assert 'retrieval.available_channels' in code
    assert 'const matchedChannels = [...new Set(items.flatMap' in code
    assert 'Signals with matching results' in code
    assert 'Signals queried' in code
    assert 'Array.isArray(result?.relationships) ? result.relationships : []' in code
    assert 'listPayload(result || {}, ["relationships"])' not in code
    assert 'retrieval.degradations' in code
    assert 'ranking_generation_calls' in code
    assert 'No generation model' in code or '不调用生成模型' in code
    portal = Path(__file__).resolve().parents[1] / "visualization" / "templates" / "portal_chat.html"
    portal_code = portal.read_text(encoding="utf-8")
    assert "Signals with matching results:" in portal_code
    assert "Signals queried:" in portal_code
    assert "relationships.map(function(edge)" in portal_code
