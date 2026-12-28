"""Extract bounded plain-text evidence from one already fetched HTML document."""
from html.parser import HTMLParser
import hashlib
import re


class _Document(HTMLParser):
    ignored = {"head", "script", "style", "template", "noscript", "iframe", "object", "svg", "canvas"}
    blocks = {"p", "div", "article", "section", "header", "footer", "main", "li", "tr",
              "blockquote", "pre", "br", "hr", "ul", "ol", "table", "dl", "dt", "dd"}
    headings = {"h1", "h2", "h3", "h4", "h5", "h6"}

    def __init__(self):
        super().__init__()
        self.skip = []
        self.lines = []
        self.parts = []
        self.heading = None
        self.anchors = {}
        self.ids = set()
        self.duplicates = set()
        self.heading_lines = []
        self.links = []
        self.pending_links = []
        self.pre = False
        self.has_base = False

    def flush(self):
        text = "".join(self.parts)
        self.parts.clear()
        if not self.pre:
            text = " ".join(text.split())
        if text:
            if self.heading:
                level, anchor = self.heading
                if anchor:
                    self.anchors[anchor] = len(self.lines) + 1
                self.heading_lines.append(len(self.lines) + 1)
                text = "#" * level + " " + text
            self.lines.extend(text.split("\n"))
            self.links.extend((len(self.lines), anchor) for anchor in self.pending_links)
        self.pending_links.clear()
        self.heading = None

    def handle_starttag(self, tag, attrs):
        if tag == "base":
            self.has_base = True
        if tag == "body" and self.skip == ["head"]:
            self.skip.clear()
        if tag in self.ignored:
            self.skip.append(tag)
            return
        if self.skip:
            return
        attributes = dict(attrs)
        anchor = attributes.get("id")
        if anchor:
            if anchor in self.ids:
                self.duplicates.add(anchor)
            self.ids.add(anchor)
        if tag in self.blocks or tag in self.headings:
            self.flush()
        if tag in self.headings:
            self.heading = (int(tag[1]), attributes.get("id"))
        elif tag == "pre":
            self.pre = True
        elif tag in {"th", "td"}:
            self.parts.append(" | ")
        elif tag == "a" and not self.pre and len(self.links) + len(self.pending_links) < 64:
            href = attributes.get("href") or ""
            if re.fullmatch(r"#[\w.:-]{1,128}", href):
                self.pending_links.append(href[1:])

    def handle_endtag(self, tag):
        if self.skip:
            if self.skip[-1] == tag:
                self.skip.pop()
            return
        if tag in self.blocks or tag in self.headings:
            self.flush()
        if tag == "pre":
            self.pre = False

    def handle_data(self, data):
        if not self.skip:
            self.parts.append(data)


def extract(text):
    document = _Document()
    document.feed(text.replace("\r\n", "\n").replace("\r", "\n"))
    document.close()
    document.flush()
    body = "\n".join(document.lines)
    if not body.strip() or document.skip:
        raise ValueError("Expected a complete HTML document with readable text")
    links = []
    if not document.has_base:
        for line, anchor in document.links:
            target = document.anchors.get(anchor)
            if (target and anchor not in document.duplicates and line <= len(document.lines)
                    and target != line and (line, target) not in links):
                links.append((line, target))
    return body, {
        "format": "html-v1",
        "document_sha256": hashlib.sha256(text.encode()).hexdigest(),
        "heading_lines": document.heading_lines,
        "related_headings": [{"from_line": line, "heading_line": target} for line, target in links[:16]],
    }
