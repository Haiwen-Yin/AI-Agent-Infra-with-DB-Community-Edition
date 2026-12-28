import hashlib

import pytest

from lib import agent_source_sync as sync, knowledge_html, knowledge_intake
from lib.continuity_contracts import SourcePassage, SourceRef
from lib.continuity_state import ContinuityError
from .test_v501_context_assets import store, configuration
from .test_continuity_candidates import candidate_db
from .test_continuity_handoff import fixture
from .test_continuity_work import database


def test_html_candidate_rechecks_source_permissions_for_batch_reads(store):
    db, _ = store
    source = sync.configure("owner", configuration())["source_id"]
    job = sync.enqueue("owner", source, dict(reason="Read one page", idempotency_key="sync"))["job_id"]
    result = sync.run("owner", job, get=lambda *args, **kwargs: dict(
        status=200, content_type="text/html", body=b'<h1>Limits</h1><p>Keep legal holds.</p>',
    ))
    assert result["status"] == "SUCCEEDED"
    assert db.execute("SELECT STATUS FROM CX_ARTIFACT_CANDIDATES").fetchone()[0] == "PENDING"
    revision, checksum = db.execute("SELECT REVISION_ID,CONTENT_DIGEST FROM CX_AGENT_SOURCE_REVISIONS").fetchone()
    reference = SourceRef(family="SOURCE", entity_id=source, revision_id=revision, content_digest=checksum)

    def read(tx):
        return sync.resolve_source_batch(tx, "owner", "domain", [reference])

    item, = sync.connection.execute_transaction_callback(read)
    assert item["text"] == "# Limits\nKeep legal holds."
    assert item["provenance"]["heading_lines"] == [1]
    sync.change_state("owner", source, dict(expected_version=1, status="REVOKED",
                                            reason="Withdraw page", idempotency_key="withdraw"))
    with pytest.raises(PermissionError):
        sync.connection.execute_transaction_callback(read)


def fetch(html):
    source = dict(source_kind="DOCUMENT", endpoint="https://example.org/guide",
                  max_bytes=65536, types=["text/html"])
    calls = []

    def get(url, **kwargs):
        calls.append(url)
        return dict(status=200, content_type="text/html", body=html.encode(), etag="same")

    document, = sync._fetch(source, get)
    assert calls == [source["endpoint"]]
    return document


def test_html_passage_uses_only_verified_local_headings(monkeypatch):
    document = fetch("""
        <head><title>Ignore</title><style>hidden</style></head>
        <h1>Guide</h1><h2>使用 &amp; 条件</h2>
        <p># Fake</p><p>See <a href="#limits">limits</a> and
        <a href="https://elsewhere.invalid/private">external</a>.</p>
        <script>hidden</script><iframe src="https://elsewhere.invalid/">hidden</iframe>
        <h2 id="limits">Limits</h2><p>Keep legal holds.</p>""")
    text = document["text"]
    assert text == "# Guide\n## 使用 & 条件\n# Fake\nSee limits and external.\n## Limits\nKeep legal holds."
    locator = SourcePassage.model_validate(dict(
        source=dict(family="SOURCE", entity_id="source", revision_id="revision",
                    content_digest=hashlib.sha256(text.encode()).hexdigest()),
        start_line=4, end_line=4,
    ))
    monkeypatch.setattr(sync, "decrypt_section", lambda cipher: document)
    revision = dict(content_cipher="encrypted", source_version=document["version"])
    original = sync._resolved_source("domain", locator.source, revision)
    passage = knowledge_intake.resolve_passage(locator, [original])
    assert passage["heading_path"] == ["Guide", "使用 & 条件"]
    assert passage["related_headings"] == [
        dict(line=5, heading="## Limits", reason="SAME_SNAPSHOT_LINK")
    ]
    document["html"]["related_headings"].clear()
    with pytest.raises(ContinuityError, match="outline"):
        sync._resolved_source("domain", locator.source, revision)


def test_anchor_change_invalidates_revision_even_with_identical_text_and_etag():
    page = '<p><a href="#one">more</a></p><h1 id="one">A</h1><h1 id="two">B</h1>'
    first = fetch(page)
    second = fetch(page.replace("#one", "#two"))
    assert first["text"] == second["text"]
    assert first["version"] != second["version"]


@pytest.mark.parametrize("prefix", ['<base href="https://example.org/">', '<div id="one"></div>'])
def test_ambiguous_or_remote_links_do_not_expand(prefix):
    _, metadata = knowledge_html.extract(prefix + '<p><a href="#one">See</a></p><h1 id="one">A</h1>')
    assert not metadata["related_headings"]


def test_oversize_html_requires_review_and_script_only_is_rejected():
    with pytest.raises(ContinuityError):
        sync._document_chunks(fetch("<p>" + "a" * 4001 + "</p>"))
    with pytest.raises(ValueError):
        fetch("<script>hidden</script>")
