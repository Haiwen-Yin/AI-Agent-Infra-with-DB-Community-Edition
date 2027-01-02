import { useEffect, useRef, useState } from "react";

type Row = Record<string, any>;
type Props = {
  request: (path: string, options?: RequestInit) => Promise<Row>;
  text: (zh: string, en: string) => string;
  handoff: Row;
  outcome: Row;
  onUnavailable: () => void;
};

export default function DeliveryReview({request, text, handoff, outcome, onUnavailable}: Props) {
  const [review, setReview] = useState<Row | null>(null);
  const sequence = useRef(0);
  const [pending, setPending] = useState(false);
  const labels: Record<string, string> = {
    MET: text("已满足", "Met"), PARTIAL: text("部分满足", "Partially met"),
    UNMET: text("未满足", "Unmet"), UNVERIFIED: text("待核实", "Needs review")
  };
  const check = async (data?: FormData) => {
    const assessments = data && review ? review.items.flatMap((row: Row, i: number) => {
      const assessment = data.get("decision"+i);
      return assessment && assessment !== "UNVERIFIED" ? [{
        criterion_id: row.criterion.criterion_id, assessment, evidence_number: Number(data.get("proof"+i))
      }] : [];
    }) : [];
    if (assessments.some((item: Row) => !item.evidence_number)) {
      alert(text("请为每条人工判断选择对应证据。", "Select evidence for each assessment."));
      return;
    }
    const attempt = ++sequence.current;
    setPending(true); setReview(null);
    try {
      const result = await request("/api/handoffs/"+encodeURIComponent(handoff.handoff_id)+"/delivery-review", {
        method: "POST", body: JSON.stringify({work_version: handoff.current_work.version,
          outcome_digest: outcome.content_digest, assessments})
      });
      if (attempt === sequence.current) setReview(result);
    } catch { if (attempt === sequence.current) onUnavailable(); }
    finally { if (attempt === sequence.current) setPending(false); }
  };
  useEffect(() => {
    void check();
    return () => { sequence.current++; };
  }, [handoff.handoff_id, handoff.current_work.version, outcome.content_digest]);
  return <section aria-busy={pending}>
    <h4>{text("逐项核对交付", "Review delivery criteria")}</h4>
    <p>{text("核对结果仅供本次查看，不改变审批或任务状态。", "This review is temporary and does not approve or change the task.")}</p>
    {pending && <p role="status">{text("正在复核证据权限…", "Checking evidence access…")}</p>}
    {review && <form onSubmit={e=>{e.preventDefault();void check(new FormData(e.currentTarget));}}>
      <p>{text("交接版本", "Offered revision")} {review.offered_version} · {text("当前版本", "Current revision")} {review.work_version} · {review.reason}</p>
      <p className="continuity-body">{review.summary}</p>
      {!review.evidence.length && <p>{text("未提供可核对的版本证据。", "No versioned evidence supplied.")}</p>}
      {review.items.map((row: Row,i: number)=><fieldset className="operation-explainer-form" key={row.criterion.criterion_id}>
        <legend>{i+1}. {row.criterion.description} · {labels[row.assessment]}</legend>
        <p>{text("核验方式", "Verification")} · {row.criterion.verification}</p>
        <p>{row.reported ? text("提交人申报已满足", "Reported as met") : text("提交人未申报满足", "Not reported as met")}</p>
        {row.changed ? <p role="alert">{text("要求已变更，须按新版本补证。", "Requirements changed. Provide evidence for the new revision.")}</p> :
          !!review.evidence.length && <>
            <label>{text("核对证据", "Evidence")}<select name={"proof"+i} defaultValue={row.evidence_number ?? ""}>
              <option value="">{text("请选择对应证据", "Select matching evidence")}</option>
              {review.evidence.map((source: Row,j: number)=><option key={j} value={j+1}>{source.entity_id} · v{source.revision_id} · {source.content_digest.slice(0,12)}</option>)}
            </select></label>
            <label>{text("人工核对", "Manual assessment")}<select name={"decision"+i} defaultValue={row.assessment}>
              {Object.entries(labels).map(([k,v])=><option key={k} value={k}>{v}</option>)}
            </select></label>
          </>}
      </fieldset>)}
      {review.removed.map((item: Row)=><p key={item.criterion_id}>{text("首版已移除的条件", "Removed since first revision")} · {item.description}</p>)}
      <button className="primary-button">{text("重新核验证据并查看结果", "Recheck evidence and show results")}</button>
    </form>}
  </section>;
}
