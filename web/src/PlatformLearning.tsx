import React, { useEffect, useRef, useState } from "react";

import { ArrowLeft, ChevronRight } from "lucide-react";
import { useUrlState } from "./useUrlState";

type Row = Record<string, any>;
type Props = { request: (path: string, options?: RequestInit) => Promise<Row>; text: (zh: string, en: string) => string };

export default function PlatformLearning({ request, text }: Props) {
  const [role, setRole] = useUrlState<string>("role", ["HUMAN", "ADMIN", "AGENT"], "HUMAN");
  const [goal, setGoal] = useUrlState<string>("goal", ["onboarding", "access", "collaboration", "tasks", "knowledge", "memory", "capabilities", "integration", "handoff", "recovery"], "onboarding");
  const [items, setItems] = useState<Row[]>([]);
  const [content, setContent] = useState<Row | null>(null);
  const [busy, setBusy] = useState(true);
  const [error, setError] = useState("");
  const [delivery, setDelivery] = useState("");
  const [canImport, setCanImport] = useState(false);
  const [bundle, setBundle] = useState("");
  const [refresh, setRefresh] = useState(0);
  const sequence = useRef(0);
  const title = text("平台学习指南", "Platform learning");
  const heading = useRef<HTMLHeadingElement>(null);
  const selected = useRef<HTMLButtonElement | null>(null);
  const back = () => {
    setContent(null);
    requestAnimationFrame(() => selected.current?.focus());
  };
  useEffect(() => {
    if (!content) return;
    heading.current?.focus({preventScroll: true});
    heading.current?.scrollIntoView({block: "start"});
    const escape = (event: KeyboardEvent) => {
      if (event.key === "Escape" && !event.isComposing && !event.defaultPrevented && !document.querySelector('[aria-modal="true"]')) back();
    };
    window.addEventListener("keydown", escape);
    return () => window.removeEventListener("keydown", escape);
  }, [content]);
  useEffect(() => {
    const current = ++sequence.current;
    setContent(null); setBundle(""); setItems([]); setError(""); setCanImport(false); setDelivery("");
    setBusy(true);
    void request(`/api/learning?role=${role}&goal=${goal}`).then(value => {
      if (current === sequence.current) {
        setItems(value.items || []); setDelivery(value.delivery || ""); setCanImport(value.can_import === true);
      }
    }).catch(reason => { if (current === sequence.current) setError(reason instanceof Error ? reason.message : text("指南加载失败", "Guidance unavailable")); })
      .finally(() => { if (current === sequence.current) setBusy(false); });
    return () => { sequence.current++; };
  }, [role, goal, refresh]);
  const importGuidance = async () => {
    const current = ++sequence.current;
    setContent(null); setBusy(true); setError("");
    try {
      await request('/api/platform/learning/import', { method: 'POST', body: JSON.stringify({ bundle_json: bundle }) });
      if (current === sequence.current) { setBundle(""); setRefresh(value => value + 1); }
    } catch (reason) {
      if (current === sequence.current) setError(reason instanceof Error ? reason.message : text("指南导入失败", "Guidance import failed"));
    } finally { if (current === sequence.current) setBusy(false); }
  };
  const read = async (item: Row) => {
    if (busy) return;
    const current = ++sequence.current;
    setContent(null); setBusy(true); setError("");
    try {
      const value = await request(`/api/learning/${encodeURIComponent(item.entity_id)}?expected_digest=${item.content_digest}`);
      if (current === sequence.current) setContent(value);
    } catch (reason) {
      if (current === sequence.current) setError(reason instanceof Error ? reason.message : text("此版本或来源已不可用，请刷新目录。", "This revision or source is unavailable; refresh the directory."));
    } finally { if (current === sequence.current) setBusy(false); }
  };
  return <section className="platform-learning" aria-label={title}>
    <div className="info-panel learning-options">
      <div className="panel-title"><h2>{text("选择学习内容", "Choose what to learn")}</h2></div>
      <div className="learning-filters">
        <label className="inline-field"><span>{text("学习角色", "Learning role")}</span><select value={role} onChange={event => setRole(event.target.value)}>{[["HUMAN", "使用者", "User"], ["ADMIN", "管理员", "Administrator"], ["AGENT", "Agent", "Agent"]].map(([value, zh, en]) => <option key={value} value={value}>{text(zh, en)}</option>)}</select></label>
        <label className="inline-field"><span>{text("学习目标", "Learning goal")}</span><select value={goal} onChange={event => setGoal(event.target.value)}>{[["onboarding", "首次使用", "First use"], ["access", "身份与权限", "Identity and access"], ["collaboration", "人机协作", "Collaboration"], ["tasks", "任务与流程", "Tasks and workflows"], ["knowledge", "知识与回答", "Knowledge and answers"], ["memory", "记忆", "Memory"], ["capabilities", "Agent 能力", "Agent capabilities"], ["integration", "集成", "Integration"], ["handoff", "交接与 DB4A2A", "Handoff and DB4A2A"], ["recovery", "排错与恢复", "Diagnosis and recovery"]].map(([value, zh, en]) => <option key={value} value={value}>{text(zh, en)}</option>)}</select></label>
      </div>
      {delivery === 'separate' && <p>{text("此版本的完整平台学习知识单独提供，软件安装不自动导入。知识库与学习入口可正常使用；管理员可按需导入匹配的知识文件。", "Complete platform learning content is supplied separately and is not imported during software installation. Knowledge and learning entrypoints remain available; an administrator can import a matching knowledge file when needed.")}</p>}
      {canImport && <div className="learning-import">
        <label className="inline-field"><span>{text("选择独立平台知识文件", "Select a separate platform knowledge file")}</span><input type="file" accept=".json,application/json" disabled={busy} onChange={async event => {
          const file = event.target.files?.[0]; setBundle(""); setError("");
          if (!file) return;
          if (file.size > 4 * 1024 * 1024) { setError(text("文件不能超过 4 MiB", "File must not exceed 4 MiB")); return; }
          const input = event.currentTarget;
          const current = sequence.current;
          try {
            const value = await file.text();
            if (current === sequence.current && input.files?.[0] === file) setBundle(value);
          } catch {
            if (current === sequence.current && input.files?.[0] === file) setError(text("无法读取文件", "Cannot read file"));
          }
        }} /></label>
        <p>{text("导入会将匹配当前产品、版本和数据库的指南发布为公共平台知识。", "Import publishes guidance matching the current product, version and database as public platform knowledge.")}</p>
        <button type="button" className="primary-button" disabled={busy || !bundle} onClick={() => void importGuidance()}>{text("导入并发布指南", "Import and publish guidance")}</button>
      </div>}
    </div>
    <div className="info-panel learning-reader">
      <div hidden={!!content}>
        <div className="panel-title"><h2>{text("指南目录", "Guide directory")}</h2>
          {!busy && !error && <span>{text(`${items.length} 个章节`, items.length === 1 ? "1 chapter" : `${items.length} chapters`)}</span>}
        </div>
        {error && <div role="alert">{error} <button className="small-button" type="button" onClick={() => setRefresh(value => value + 1)}>{text("刷新目录", "Reload directory")}</button></div>}
        {busy && <p role="status">{text("正在读取当前授权资料…", "Reading currently authorized guidance…")}</p>}
        {!busy && !error && items.length === 0 && <p>{text("当前筛选下没有适用的已发布指南。请调整筛选，或由有权管理员检查是否已导入适用资料。", "No applicable published guidance matches these filters. Change the filters or ask an authorized administrator to check whether applicable guidance has been imported.")}</p>}
        <ul className="learning-list">{items.map(item => <li key={item.entity_id}>
          <button type="button" aria-label={item.title} aria-disabled={busy} onClick={event => { if (!busy) { selected.current = event.currentTarget; void read(item); } }}>
            <strong>{item.title}</strong>
            <small>{item.product_key} · {item.database} · v{item.version}</small>
            <ChevronRight size={17} aria-hidden="true" />
          </button>
        </li>)}</ul>
      </div>
      {content && <article className="learning-article" aria-label={text("已授权的指南正文", "Authorized guide content")}>
        <div className="panel-title">
          <h2 ref={heading} tabIndex={-1}>{content.title}</h2>
          <button type="button" className="small-button" onClick={back}><ArrowLeft size={15} />{text("返回目录", "Back to directory")}</button>
        </div>
        <pre>{content.content}</pre>
        <p className="cx-form-hint">{text("精确内容摘要", "Exact content digest")} <code>{content.content_digest}</code></p>
        <button type="button" className="small-button" onClick={back}>{text("关闭章节", "Close chapter")}</button>
      </article>}
    </div>
  </section>;
}
