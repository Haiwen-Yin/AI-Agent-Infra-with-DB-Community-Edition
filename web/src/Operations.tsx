import React, {useEffect, useRef} from "react";
import {Activity, AlertTriangle, Maximize, X} from "lucide-react";
import "./operations.css";

type Text = (zh:string, en:string)=>string;
type Row = Record<string, any>;
type Metric = [string, unknown];
const numeric = (v:unknown): v is number => typeof v === "number" && Number.isFinite(v) && v >= 0;
function display(v:unknown) {
  return numeric(v) ? v.toLocaleString("en-US",{maximumFractionDigits:8}) : "—";
}

function Gauge({online,total,text}:{online:unknown,total:unknown,text:Text}) {
  const share = numeric(online) && numeric(total) && total > 0 && online <= total ? 100*online/total : null;
  return <div className="ops-gauge">
    <svg viewBox="0 0 220 220" aria-hidden="true">
      <circle cx="110" cy="110" r="104" strokeDasharray="1 4" strokeWidth="5" />
      <circle cx="110" cy="110" r="92" strokeWidth="9" />
      {share != null && share>0 && <circle className="ops-fill" cx="110" cy="110" r="92" strokeWidth="9"
        pathLength="100" strokeDasharray={share+" 100"} transform="rotate(-90 110 110)"/>}
    </svg>
    <div><span>{text("在线智能体","Online Agents")}</span><b>{display(online)}</b>
    <span>{text("总计 ","Total ")}{display(total)}</span></div>
  </div>;
}

export function MonitorSummary({data,profile,pending,text,onStalled}:{data:Row,profile:Row,pending:number|null,text:Text,onStalled:()=>void}) {
  const stalled=data.stalled_count, governance=profile.governance?.status;
  const warning=stalled>0 || governance==="degraded";
  const message=!numeric(stalled) ? text("运行数据不可用","Runtime unavailable")
    : stalled > 0 ? text("发现停滞智能体","Stalled Agents detected")
    : text("未发现停滞智能体","No stalled Agents reported");
  return <div className={"ops-monitor"+(warning?" ops-attention":"")}>
    <div role="status">{warning ? <AlertTriangle/> : <Activity/>}
      <div><strong>{message}</strong><small>{text("治理配置","Governance")} · {governance==="available" ? text("一致","Consistent") :
        governance==="degraded" ? text("异常","Inconsistent") : text("不可用","Unavailable")}</small></div></div>
    <a href="#monitor-inventory" onClick={onStalled}>{text("查看停滞清单","View stalled Agents")} <b>{display(stalled)}</b></a>
    <a href="#monitor-notifications">{text("未确认通知","Unacknowledged")} <b>{display(pending)}</b></a>
  </div>;
}

export function FleetOverview({data,text}:{data:Row,text:Text}) {
  const agents=data.sources?.runtime?.status==="UNAVAILABLE" ? {} : data.agents;
  const metrics:Metric[]=[
    [text("在线智能体","Online Agents"),agents.online],
    [text("忙碌智能体","Busy Agents"),agents.busy],
    [text("启用的平台智能体","Active platform Agents"),agents.native_active],
  ];
  return <section className="ops-fleet">
    <div><span>{text("授权范围内的智能体","Agents in scope")}</span>
      <strong>{display(agents.total)}</strong>
      <small>{text("包含平台智能体","Includes platform Agents")} · {display(agents.native_total)}</small>
    </div>
    {metrics.map(([label,n],i)=>{
      const total=i===2?agents.native_total:agents.total;
      return <div key={label}><span>{label}</span><strong>{display(n)}</strong>
        {numeric(n)&&numeric(total)&&total>0&&n<=total?
          <meter aria-label={label} value={n} max={total}/>:
          <small>{text("占比不可用","Share unavailable")}</small>}</div>;
    })}
  </section>;
}

// The presentation only consumes the current aggregate response. No independent polling or saved view.
export function Presentation({data,state,text,brand}:{data:Row,state:string,text:Text,brand:React.ReactNode}) {
  const dialog=useRef<HTMLDialogElement>(null);
  const trigger=useRef<HTMLButtonElement>(null);
  const close=()=>{
    const el=dialog.current;
    if(el?.open) el.close();
    const restore=()=>{if(!el?.open) trigger.current?.focus({preventScroll:true})};
    if(el && document.fullscreenElement===el.firstElementChild) {
      void document.exitFullscreen().then(restore,restore);
    } else restore();
  };
  useEffect(()=>{
    const el=dialog.current;
    const change=()=>{if(!document.fullscreenElement && el?.open) close()};
    document.addEventListener("fullscreenchange",change);
    return ()=>{document.removeEventListener("fullscreenchange",change);el?.close()};
  },[]);
  const present=()=>{
    const el=dialog.current!;
    el.showModal();
    // A dialog cannot itself enter the Fullscreen API. Keep the modal as the fallback.
    const stage=el.firstElementChild;
    if(stage?.requestFullscreen) void stage.requestFullscreen().catch(()=>{});
  };
  const unavailable=data.sources?.runtime?.status==="UNAVAILABLE";
  const runtime=unavailable ? {} : data.runtime;
  const agents=unavailable ? {} : data.agents;
  const partial=unavailable||data.partial||data.freshness==="DEGRADED";
  const status=state==="stale" ? text("数据可能已过期","Possibly stale") : partial ? text("部分数据不可用","Partial data")
    : state==="current" ? text("数据最新","Current") : text("正在更新","Refreshing");
  const top:Metric[]=[];
  if(data.runtime) top.push([text("活动会话","Active sessions"),runtime.sessions?.active],
    [text("运行计划","Running plans"),runtime.tasks?.running_plans],[text("运行循环","Running loops"),runtime.tasks?.running_loops]);
  if(data.agents) top.push([text("忙碌智能体","Busy Agents"),agents.busy]);
  const work:Metric[]=[],risk:Metric[]=[];
  if(data.knowledge) work.push([text("知识检索 · 24 小时","Retrievals · 24h"),data.knowledge.count]);
  if(data.graph_runs) work.push([text("Graph 运行 · 24 小时","Graph runs · 24h"),data.graph_runs.count]);
  if(data.coverage) work.push([text("网关观测请求","Gateway requests"),data.coverage.gateway_observed_requests]);
  if(data.runtime) risk.push([text("停滞智能体","Stalled Agents"),runtime.stalled_count]);
  if(data.compliance) risk.push([text("拒绝事件 · 24 小时","Denied · 24h"),data.compliance.count]);
  if(data.budget) risk.push([text("预算预警","Budget warnings"),data.budget.warnings],[text("预算拒绝","Budget rejections"),data.budget.rejections]);
  const list=(title:string,items:Metric[],alert=false)=>items.length>0 &&
    <section className="ops-panel"><h3>{title}</h3>{items.map(([label,value])=>
      <div key={label}><span>{label}</span><b className={alert&&numeric(value)&&value>0?"ops-warn":""}>{display(value)}</b></div>)}</section>;
  const days:Row[]=Array.isArray(data.usage_trend)?data.usage_trend.slice(-14):[];
  const trend=(cost:boolean)=>{
    const currencies=new Set(days.filter(d=>d.requests>0&&d.cost!=null).map(d=>d.currency));
    const currency=currencies.size===1?[...currencies][0]:null;
    const values=days.map(d=>d.requests>0 ? cost ? currency ? d.cost:null : d.tokens : null);
    const peak=Math.max(0,...values.filter(numeric));
    const title=cost?text("费用","Cost")+(currency?" · "+currency:""):text("Token 消耗","Tokens");
    return <section className="ops-panel ops-trend">
      <h3>{title}<b>{display(values.at(-1))}</b></h3>
      {!values.some(numeric)?<p>{cost&&currencies.size>1?text("多币种，无法合计","Multiple currencies"):text("无可用样本","No available samples")}</p>:
        <div className="ops-bars">{values.map((v,i)=><span key={i} aria-label={days[i].day+" "+display(v)}>
          {numeric(v)?<i style={{height:(peak?v/peak*100:0)+"%"}}/>:"—"}</span>)}</div>}
      <small>{days[0]?.day} — {days.at(-1)?.day}</small></section>;
  };
  const scope=[data.population?.organization_id,data.population?.security_domain_id].filter(Boolean).join(" / ");
  return <><button className="small-button ops-open" type="button" ref={trigger} onClick={present}>
    <Maximize size={16}/>{text("全屏汇报","Present")}</button>
    <dialog className="ops-dialog" ref={dialog} onCancel={e=>{e.preventDefault();close()}} aria-label={text("管理大屏","Executive overview")}>
      <div className="ops-stage" onKeyDown={e=>{if(e.key==="Escape") close()}}>
        <header>{brand}<h2>{data.definition_id==="builtin-v410"?text("平台运行总览","Platform operations overview"):data.definition_name || text("智能体运行全景","Agent operations")}</h2>
          <div role="status" className={partial||state==="stale"?"ops-warn":""}>{status} · {data.generated_at || "—"}</div>
          <button type="button" onClick={close} aria-label={text("退出汇报","Exit presentation")}><X/></button></header>
        <div className="ops-scope">{text("当前授权范围","Authorized scope")}{scope?" · "+scope:""}
          {data.runtime && <strong className={runtime.stalled_count>0?"ops-warn":""}>{text("停滞智能体","Stalled Agents")} · {display(runtime.stalled_count)}</strong>}
        </div>
        {top.length>0 && <div className="ops-top">{top.map(([label,value])=><div key={label}><span>{label}</span><b>{display(value)}</b></div>)}</div>}
        {(work.length>0||data.agents||risk.length>0) && <div className="ops-core">
          {list(text("协作与用量","Collaboration & usage"),work)}
          {data.agents && <Gauge online={agents.online} total={agents.total} text={text}/>}
          {list(text("治理与风险","Governance & risk"),risk,true)}
        </div>}
        {days.length>0 && <div className="ops-history">{trend(false)}{trend(true)}</div>}
        {!days.length&&!top.length&&!work.length&&!risk.length && <p>{text("当前定义没有可投屏的汇总数据","No presentation aggregates in this definition")}</p>}
        <footer>{text("仅显示已观测数据 · — 表示无样本或不可用","Observed data only · — unavailable or no samples")}
          {data.agents&&numeric(agents.native_total)&&<span>{text("含平台智能体","Includes platform Agents")} · {display(agents.native_total)}</span>}</footer>
      </div>
    </dialog></>;
}
