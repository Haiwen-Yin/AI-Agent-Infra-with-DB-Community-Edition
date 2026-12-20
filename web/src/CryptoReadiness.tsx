import React, { useEffect, useRef, useState } from "react";
import { Download, RefreshCw, ShieldCheck } from "lucide-react";

type Row = Record<string, any>;
export default function CryptoReadiness({ request, text: t }: {
  request: (path: string, options?: RequestInit) => Promise<Row>;
  text: (zh: string, en: string) => string;
}) {
  const [data,setData] = useState<Row>();
  const [busy,setBusy] = useState(false);
  const [error,setError] = useState("");
  const [notice,setNotice] = useState("");
  const [mode,setMode] = useState("");
  const [target,setTarget] = useState("");
  const [reason,setReason] = useState("");
  const [action,setAction] = useState("");
  const [schedule,setSchedule] = useState("");
  const [fence,setFence] = useState<number>();
  const running = useRef(false);
  const root = "/api/security/crypto/";
  const labels: Record<string,string> = {
    CONFIGURED:t("已配置","Configured"), COMPATIBILITY:t("兼容模式","Compatibility"),
    BLOCKED:t("已阻断","Blocked"), UNKNOWN:t("未确认","Unknown"), HYBRID:t("混合协商","Hybrid"),
    CLASSICAL:t("传统协商","Classical"), agent:t("单 Agent 密钥轮换","Rotate one Agent key"),
    all:t("全局 Agent 密钥轮换","Rotate all Agent keys"), replay:t("回放数据重封装","Rewrap replay snapshots"),
    writer:t("回放写入版本切换","Change replay writer epoch"),
    transit:t("新增 Transit 密钥版本","Create Transit key version"),
    CONFIRMED:t("提供方已确认目标版本","Provider confirmed expected version"),
    OBSERVED:t("已观察到目标版本，需核对变更来源","Version observed. Verify who made the change"),
    DIVERGED:t("提供方版本与预期不符，停止切换","Unexpected provider version. Stop cutover"),
    ingress:t("外部入口","Ingress"),upstream:t("代理上游","Proxy upstream"),gateway:"Gateway",pool:"Agent Pool",
    node:t("平台节点","Platform node"),llm:"LLM",embedding:"Embedding",pg:"PostgreSQL",oracle:"Oracle",yashandb:"YashanDB",
    config:t("连接配置","Configuration"),"graph-state":t("图状态","Graph state"),
    "model-replay":t("模型回放","Model replay"),"agent-key":t("Agent 密钥","Agent keys"),
  };
  function reset() { setAction(""); setFence(undefined); setNotice(""); setError(""); }
  async function run(operation: "load" | "request" | "apply" | "export") {
    if (running.current) return;
    running.current = true; setBusy(true); setError(""); setNotice("");
    try {
      if (operation==="load" || operation==="export") {
        const result=await request(root+"status");
        setData(result);
        if (operation==="export" && result.can_export) {
          const url=URL.createObjectURL(new Blob([JSON.stringify({observed_at:result.observed_at,
            state:result.state,provider:result.provider,policy_version:result.policy_version,
            commercial:result.commercial,evidence:result.evidence},null,2)],{type:"application/json"}));
          const link=document.createElement("a"); link.download="crypto-events.json"; link.href=url; link.click();
          setTimeout(()=>URL.revokeObjectURL(url),1000);
        }
        return;
      }
      const proposing=operation==="request";
      const body: Row=proposing?{reason:reason.trim()}:{approval_action_id:action.trim()};
      let path=root;
      if (mode==="agent" || mode==="all") {
        path=proposing?root+"agent-keys/requests":"/api/admin/crypto/rotate"+(mode==="all"?"":"/"+encodeURIComponent(target.trim()));
        if(proposing) {
          body.agent_id=mode==="all"?null:target.trim();
          if(schedule) body.execute_at=new Date(schedule).toISOString();
        }
      } else if (mode==="replay") {
        path+=proposing?"replay/requests":"replay/apply";
        body.request_ids=target.split(/\r?\n/).map(v=>v.trim()).filter(Boolean);
      } else if (mode==="transit") {
        path+=proposing?"transit/requests":"transit/apply";
      } else if (mode==="writer") {
        path+=proposing?"replay/writer/requests":"replay/writer/advance";
        if (!proposing && fence) body.fence=fence;
      } else return;
      const result=await request(path,{method:"POST",body:JSON.stringify(body)});
      if(proposing) {
        setAction(result.action_id); setFence(undefined);
        setNotice(t("已提交到平台管理频道。请由另一名有权限的用户审批。","Submitted to Platform Administration for independent approval."));
      } else if (mode==="transit") {
        setNotice([labels[result.status]||labels.UNKNOWN,t("请求编号","Request ID")+" "+result.request_id,
          t("目标版本","Expected version")+" "+result.expected_version,
          t("平台写入版本未变更。再次执行仅核对原请求。","Writer unchanged. Repeating this action only checks the original request.")].join(" · "));
      } else if (result.status==="LEASED") {
        setFence(result.fence); setNotice(t("已取得租约，请在 60 秒内确认切换。","Lease acquired. Confirm within 60 seconds."));
      } else if (result.status==="WAITING" || result.status==="BUSY") {
        setNotice(result.missing?t("等待节点确认","Waiting for nodes")+" · "+result.missing.join(", "):t("另一节点持有租约","Another node holds the lease"));
      } else {
        setFence(undefined);
        setNotice(result.items ? result.items.map((r:Row)=>r.object_digest.slice(0,10)+" · "+r.decision).join(" / ")+
          " · "+t("剩余","Remaining")+" "+result.remaining :
          result.idempotent?t("已处理，无重复变更","Already processed"):t("操作已完成","Completed"));
      }
    } catch (err) {
      if(operation==="load" || operation==="export") setData(undefined);
      setFence(undefined);
      setError((err as Error).message);
    } finally { running.current=false; setBusy(false); }
  }
  useEffect(()=>{ void run("load"); },[]);
  const failures:Record<string,string>={
    TLS_CONFIGURATION:t("证书配置不可用","Certificate configuration unavailable"),
    PEER_VERIFICATION:t("对端证书验证失败","Peer verification failed"),
    CONNECTION:t("连接失败","Connection failed"),
    HYBRID_REQUIRED:t("未确认混合协商","Hybrid negotiation unconfirmed"),
  };
  const chosen=!!mode && (mode==="all" || mode==="writer" || mode==="transit" || !!target.trim());
  return <section className="page-stack crypto-readiness" data-testid="crypto-readiness">
    <div className="panel page-stack">
      <div className="ip-access-heading"><div><h3><ShieldCheck size={18}/> {t("密码与信任","Cryptography & trust")}</h3>
        <p>{t("当前服务进程的策略与连接观测。证书认证、密钥协商和发布签名分别核验。","Local process observations. Certificate authentication, key exchange and release signatures are checked separately.")}</p></div>
        <button className="small-button" disabled={busy} onClick={()=>void run("load")}><RefreshCw size={14}/>{t("刷新","Refresh")}</button></div>
      {error && <p className="form-error" role="alert">{error}</p>}
      {data && <><div className="metric-grid">
        {[[t("宿主机策略","Host policy"),labels[data.state]],[t("策略版本","Revision"),data.policy_version??"—"],
          [t("历史密钥版本数","Retained key versions"),data.retained],
          [t("已确认混合协商的端点","Confirmed hybrid endpoints"),data.hops.filter((h:Row)=>h.coverage==="HYBRID").length]]
          .map(([name,value])=><div className="metric" key={name}><span>{name}</span><strong>{value}</strong></div>)}</div>
        {data.provider && <p>{t("已配置的密钥提供方","Configured key provider")} · {data.provider==="local"?t("本地","Local"):data.provider==="vault-transit"?"Vault Transit":data.provider==="pkcs11"?"PKCS#11":data.provider==="sm-software"?t("国密软件模块","SM software module"):labels.UNKNOWN}
          {["vault-transit","pkcs11"].includes(data.provider) && <span className="cx-form-hint"> · {t("此处仅显示配置，未检测服务连通性。","Service connectivity has not been tested here.")}</span>}</p>}
        {data.can_audit && data.commercial && <div className="cx-form-hint">
          <p>{t("审计附签","Audit co-signature")} · SM2 / SM3 · {data.commercial.sm2_audit==="OFF"?t("未启用","Off"):labels[data.commercial.sm2_audit]}
            {data.commercial.sm2_openssl && " · OpenSSL "+data.commercial.sm2_openssl}</p>
          <p>SM4-GCM · {data.commercial.sm4_active?labels.CONFIGURED:t("未启用","Off")} · {data.commercial.software}</p>
          <p>{t("仅反映软件配置。硬件资质与密评结果未确认，国密算法不代表抗量子能力。","Software configuration only. Hardware and certification are unverified. SM algorithms do not establish post-quantum protection.")}</p>
        </div>}
        <p>{t("启用新写入","Managed writes")} · {data.writes.map((v:string)=>labels[v]).join(" / ")||t("未启用","Off")}</p>
        <p>{t("已指定验签策略文件","Trust files configured")} · {[data.release_policy&&t("发布包","Release"),data.graph_policy&&"Graph",data.agent_policy&&t("Agent 身份证明","Agent proof")].filter(Boolean).join(" / ")||t("无","None")}</p>
      </>}
    </div>
    {data && <><div className="panel page-stack"><h3>{t("逐跳传输记录","Transport by hop")}</h3>
      <p className="cx-form-hint">{t("未观测、超过五分钟或无法确认协商组时显示未确认。单跳结果仅适用于该端点。","Missing observations, unknown groups and records older than five minutes are unconfirmed. Each result covers one endpoint only.")}</p>
      <div className="table-scroll"><table><thead><tr>{[t("环节","Hop"),t("端点摘要","Endpoint digest"),"TLS",t("协商组","Group"),t("对端认证","Peer verified"),t("证书到期","Certificate expiry"),t("状态","State"),t("来源与观测时间","Source and observation time")].map(v=><th key={v}>{v}</th>)}</tr></thead>
        <tbody>{data.hops.map((h:Row)=><tr key={h.hop+(h.endpoint_digest||"")}>
          <td>{labels[h.hop]}</td><td>{h.endpoint_digest?.slice(0,12)||"—"}</td>
          <td>{h.version||"—"}</td><td>{h.group||"—"}</td>
          <td>{h.authenticated?t("握手时已验证","Verified at handshake"):"—"}</td>
          <td>{h.certificate_expires_at?new Date(h.certificate_expires_at).toLocaleString():"—"}</td>
          <td>{h.coverage==="EXPIRED"?t("证书已过期","Certificate expired"):labels[h.coverage]}
            {h.coverage==="BLOCKED" && failures[h.failure] && <div>{failures[h.failure]}</div>}</td>
          <td>{h.source==="local-client" && <div>{t("本地客户端","Local client")}</div>}
            {h.observed_at?new Date(h.observed_at).toLocaleString():"—"}</td>
        </tr>)}</tbody></table></div></div>
      {data.actions.length>0 && <div className="panel page-stack"><h3>{t("申请与执行","Request and execute")}</h3>
        <div className="configuration-form"><fieldset disabled={busy} className="ip-access-fields">
          <legend>{t("由原申请人在独立审批后执行","Original requester executes after independent approval")}</legend>
          <label>{t("操作范围","Scope")}<select value={mode} onChange={e=>{setMode(e.target.value);setTarget("");setSchedule("");reset();}}>
            <option value="">{t("请选择","Select an operation")}</option>{data.actions.map((key:string)=><option value={key} key={key}>{labels[key]}</option>)}</select></label>
          {mode==="agent" && <label>Agent ID<input maxLength={64} value={target} onChange={e=>{setTarget(e.target.value);reset();}}/></label>}
          {mode==="replay" && <label>{t("请求 ID，每行一条，最多 50 条","Request IDs, one per line, up to 50")}<textarea value={target} onChange={e=>{setTarget(e.target.value);reset();}}/></label>}
          {mode==="all" && <p role="note">{t("本操作将轮换所有符合条件的 Agent 密钥。","This rotates every eligible Agent key.")}</p>}
          {mode==="transit" && <p role="note">{t("此操作会为当前密钥在 Vault 新增一个版本。审批后执行一次，结果未知时使用原审批卡核对。","This creates a new version of the active key in Vault. Execute once after approval. For an unknown outcome, reconcile with the same approval ID.")}</p>}
          <label>{t("申请原因","Reason")}<input value={reason} maxLength={500} onChange={e=>setReason(e.target.value)}/></label>
          {(mode==="agent"||mode==="all") && <label>{t("计划执行时间（本地时间，可选）","Scheduled time (local, optional)")}
            <input type="datetime-local" value={schedule} onChange={e=>{setSchedule(e.target.value);reset();}}/>
            <span className="cx-form-hint">{t("留空可手动执行。计划时间须在未来 12 分钟内。请配置主机定时器，在指定时间后、申请发起后 15 分钟内调用 execute_agent_rotation.py。","Leave blank for manual execution. Choose a time within the next 12 minutes. Configure a host timer to call execute_agent_rotation.py at or after that time, within 15 minutes of the request.")}</span>
          </label>}
          <button className="small-button" disabled={!chosen||!reason.trim()} onClick={()=>void run("request")}>{t("发起审批","Request approval")}</button>
          <label>{t("审批卡 ID","Approval ID")}<input value={action} maxLength={128} onChange={e=>{setFence(undefined);setAction(e.target.value);}}/></label>
          <button className="small-button" disabled={!chosen||!action.trim()||!!schedule} onClick={()=>void run("apply")}>{fence?t("确认切换","Confirm switch"):t("执行已审批操作","Execute approved operation")}</button>
        </fieldset></div>{notice&&<p role="status">{notice}</p>}</div>}
      {data.can_audit && <div className="panel page-stack"><div className="ip-access-heading"><h3>{t("最近 50 条操作记录","Latest 50 events")}</h3>
        {data.can_export && <button className="small-button" disabled={busy} onClick={()=>void run("export")}><Download size={14}/>{t("导出记录","Export events")}</button>}</div>
        <div className="table-scroll"><table><thead><tr>{[t("操作","Operation"),t("结果","Decision"),t("版本","Revision"),t("时间","Time")].map(v=><th key={v}>{v}</th>)}</tr></thead>
        <tbody>{data.evidence.map((e:Row,i:number)=><tr key={i}><td>{e.operation_name}</td><td>{e.decision_code}</td><td>{e.policy_version}</td><td>{e.observed_at}</td></tr>)}</tbody></table></div></div>}
    </>}
  </section>;
}
