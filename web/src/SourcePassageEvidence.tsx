import React, { useState } from "react";

type Row = Record<string, any>;
type Props = {
  passage: Row;
  request: (path: string, options?: RequestInit) => Promise<Row>;
  text: (zh: string, en: string) => string;
};

export default function SourcePassageEvidence({ passage, request, text }: Props) {
  const [result, setResult] = useState<Row | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function read() {
    setResult(null);
    setError("");
    setBusy(true);
    try {
      const { source, start_line, end_line, security_domain_id, passage_digest } = passage;
      setResult(await request("/api/source-passages/read", { method: "POST", body: JSON.stringify({
        security_domain_id, passage: { source, start_line, end_line }, expected_digest: passage_digest,
      }) }));
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : text("原文暂不可读", "Passage unavailable"));
    } finally {
      setBusy(false);
    }
  }

  return <section aria-label={text("原文段落", "Original passage")}>
    <button type="button" className="small-button" disabled={busy} onClick={read}>
      {text("读取引用原文", "Read cited passage")} · {passage.start_line}–{passage.end_line}
    </button>
    {error && <p role="alert">{error}</p>}
    {result && <>
      {result.heading_path?.length > 0 && <p className="cx-form-hint">{result.heading_path.join(" / ")}</p>}
      <pre className="continuity-body">{result.text}</pre>
      {result.related_headings?.length > 0 && <div>
        <strong>{text("同一版本中的关联章节", "Linked sections in this version")}</strong>
        <ul>{result.related_headings.map((item: Row) =>
          <li key={item.line}>{text("第 " + item.line + " 行", "Line " + item.line)} · {item.heading}</li>
        )}</ul>
      </div>}
      {typeof result.git_url === "string" && result.git_url.startsWith("https://github.com/") &&
        <a href={result.git_url} target="_blank" rel="noreferrer">{text("打开该提交中的原文", "Open passage at pinned commit")}</a>}
    </>}
  </section>;
}
