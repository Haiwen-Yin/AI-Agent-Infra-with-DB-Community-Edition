import React from "react";

type Row = Record<string, any>;
type Props = { execution: Row; progress: Row | null; text: (zh: string, en: string) => string };

export default function ExecutionTimeline({ execution, progress, text }: Props) {
  const events: { at: string; label: string; detail: string }[] = [];
  function add(at: unknown, label: string, detail: string) {
    if (typeof at === "string" && at) events.push({ at, label, detail });
  }
  add(execution.created_at, text("提交执行", "Submitted"), execution.agent_id);
  add(execution.started_at, text("开始处理", "Started"), execution.agent_id);
  for (const task of progress?.processing || []) {
    const id = task.canonical_task_id || task.continuity_id;
    for (const block of task.observations || []) {
      add(block.created_at, text("处理检查点", "Processing checkpoint"), [id, block.reason_code, block.match_state].filter(Boolean).join(" · "));
    }
    for (const receipt of task.recoveries || []) {
      add(receipt.created_at, text("恢复请求", "Recovery request"), [id, receipt.successor_continuity_id, receipt.status].filter(Boolean).join(" · "));
    }
  }
  add(execution.completed_at, text("执行结束", "Execution ended"), execution.status);
  // Server timestamps share the database clock. Browser-local time is never substituted.
  events.sort((a,b) => a.at.localeCompare(b.at));
  if (!events.length && !execution.input_sources?.length) return null;
  return <section className="cx-execution-history">
    <h4>{text("执行时间线", "Execution timeline")}</h4>
    <ol>{events.map(({at,label,detail}, index) => <li key={index}>
      <time dateTime={at}>{at.replace("T", " ")}</time> <strong>{label}</strong> {detail}
    </li>)}</ol>
    {!!execution.input_sources?.length && <details>
      <summary>{text("查看授权来源及版本", "Review authorized sources and revisions")} ({execution.input_sources.length})</summary>
      <ul>{execution.input_sources.map((s: Row, i: number) =>
        <li key={i}>{s.family} · {s.entity_id} · {text("版本", "Revision")} {s.revision_id}</li>)}</ul>
    </details>}
  </section>;
}
