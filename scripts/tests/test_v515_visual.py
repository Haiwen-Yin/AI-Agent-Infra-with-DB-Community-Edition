from pathlib import Path


def test_portal_and_dashboard_share_the_same_design_tokens():
    shared = Path(__file__).resolve().parents[1]
    tokens = (shared / "web/src/chuanxu-tokens-v2.css").read_text().strip()
    template = (shared / "visualization/static/chuanxu.css").read_text()
    assert tokens and template.count(tokens) == 1
