import React from "react";
import { compareIntent } from "./workIntentDiff";

type Props = {
  current: Record<string, any>;
  comparison: ReturnType<typeof compareIntent>;
  text: (zh:string, en:string) => string;
};

export default function WorkIntent({current, comparison, text}: Props) {
  const {original, changes, objectiveChanged, constraintsChanged} = comparison;
  const labels = {added:text("新增","Added"), removed:text("移除","Removed"),
    changed:text("修改","Changed"), same:text("未变","Unchanged")};
  const changed = changes.filter(item => item.kind !== "same");
  return <section className="work-intent" aria-label={text("工作目标对照","Objective comparison")}>
    <p role="status">{objectiveChanged ? text("目标文字已修改","Objective text changed") : text("目标文字未变","Objective text unchanged")}
      {" · "}{constraintsChanged ? text("约束已修改","Constraints changed") : text("约束未变","Constraints unchanged")}
      {" · "}{text("验收条件变更数","Changed criteria")} {changed.length}</p>
    <div className="intent-columns">
      {([["before",original],["after",current.content]] as const).map(([side,content]) =>
        <article key={side}>
          <h4>{side==="before" ? text("原始目标 · 第 1 版","Original objective · v1") :
            text(`当前目标 · 第 ${current.version} 版`,`Current objective · v${current.version}`)}</h4>
          <p>{content.objective}</p>
          <strong>{text("约束","Constraints")}</strong>
          {content.constraints.length ? <ul>{content.constraints.map((s:string,i:number)=><li key={i}>{s}</li>)}</ul> : <p>{text("无","None")}</p>}
          <strong>{text("验收条件和核验方式","Criteria and verification")}</strong>
          {changes.map(item => {
            const value = item[side];
            return <div className="intent-item" key={item.id}>
              <span>{item.id} · {labels[item.kind]}</span>
              {value ? <><p>{value.description}</p><small>{value.verification}</small></> : <p>—</p>}
            </div>;
          })}
        </article>)}
    </div>
  </section>;
}
