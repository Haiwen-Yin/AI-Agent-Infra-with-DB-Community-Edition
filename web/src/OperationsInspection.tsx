import { useState } from "react";

type Row = Record<string, any>;
type Props = {request: (path:string)=>Promise<Row>; text: (zh:string,en:string)=>string};
export default function OperationsInspection({request,text:t}:Props) {
  const [data,setData] = useState<Row>();
  const [busy,setBusy] = useState(false);
  const labels: Record<string,string> = {
    certificate:t("站点证书","Site certificate"), pool:t("连接池","Connection pool"),
    identity:t("数据库及账号","Database and account"),listener:t("数据库连接","Database connection"),
    migration:t("迁移记录","Migration ledger"), objects:t("无效对象","Invalid objects"),
    vector:t("向量索引","Vector indexes"), text:t("全文索引","Full-text indexes"),
    capacity:data?.engine==="pg"?t("数据库大小","Database size"):t("当前用户段空间","Owner segment size"),
    quota:t("最高表空间配额使用率","Highest tablespace quota usage"),
    llm:t("模型端口","Model port"),embedding:t("向量服务端口","Embedding port"),
    audit:t("审计保留配置","Audit retention setting"),tasks:t("任务保留策略","Task retention policy")
  };
  const states: Record<string,string> = {
    ok:t("正常","OK"),warning:t("需检查","Check required"),invalid:t("检查有效期、密钥和域名","Check validity, key and hostname"),
    proxy:t("由代理管理，请在代理侧检查","Check at the HTTPS proxy"),unconfigured:t("未配置","Not configured"),
    denied:t("权限不足","Insufficient privileges"),unknown:t("无法判断，请检查服务日志","Unknown. Check service logs."),
    timeout:t("超时，请检查连接","Timed out. Check connectivity."),busy:t("繁忙，请稍后复查","Busy. Check again later."),
    dns:t("检查名称解析","Check DNS"),refused:t("连接被拒绝，请检查监听端口","Refused. Check listener."),
    wrong_target:t("核对数据库或 PDB","Check database or PDB"),wrong_account:t("核对应用账号","Check application account"),
    authentication:t("认证失败，请核对凭据","Authentication failed. Check credentials."),
    check_ledger:t("核对迁移终点及未完成步骤","Check migration terminal and pending steps"),
    tcp_only:t("仅确认端口可达","TCP reachable only"),unobserved:t("无可核验数据","No observable data"),
    configured:t("已配置","Configured"),not_applicable:t("不适用","Not applicable"),closed:t("已关闭","Closed")
  };
  async function refresh(){
    setBusy(true);setData(undefined);
    try { setData(await request("/api/platform/inspection")); }
    catch { setData({state:"unknown"}); }
    finally { setBusy(false); }
  }
  function detail(row:Row){
    const values=[];
    if(row.expires)values.push(new Date(row.expires).toLocaleString());
    if(row.used!=null)values.push(row.used+" / "+row.limit);
    if(row.days!=null)values.push(row.days+t(" 天"," days"));
    if(row.size_bytes!=null)values.push((row.size_bytes/1048576).toFixed(2)+" MiB");
    if(row.delta_bytes!=null)values.push(t("较上次变化","Change")+" "+row.delta_bytes+" B / "+row.interval_seconds+" s");
    if(row.peak_pct!=null)values.push(row.peak_pct+"%");
    if(row.steps!=null)values.push(row.steps+t(" 条记录"," records"));
    if(row.found!=null)values.push(t("已发现 ","Found ")+row.found);
    if(row.invalid!=null)values.push(t("无效 ","Invalid ")+row.invalid);
    return values.join(" · ")||"—";
  }
  return <section className="panel" aria-busy={busy}>
    <h3>{t("运行诊断与数据库巡检","Service and database inspection")}</h3>
    <p className="cx-form-hint">{t("只读检查，30 秒内复用结果。端口可达不能证明模型可用。","Read-only results are reused for 30 seconds. Port connectivity does not establish model readiness.")}</p>
    <button type="button" className="primary-button" disabled={busy} onClick={refresh}>{busy?t("检查中…","Checking…"):t("检查运行状态","Inspect services")}</button>
    {data?.state && <p role="status">{states[data.state]}</p>}
    {data?.checks && <><p role="status">{data.engine} · {new Date(data.checked_at).toLocaleString()}</p>
      <div className="table-scroll"><table><thead><tr><th>{t("检查项","Check")}</th><th>{t("状态与建议","Status and guidance")}</th><th>{t("观测值","Observation")}</th></tr></thead>
        <tbody>{Object.keys(data.checks).map(key=><tr key={key}><th scope="row">{labels[key]}</th>
          <td>{states[data.checks[key].state]||states.unknown}</td><td>{detail(data.checks[key])}</td></tr>)}</tbody>
      </table></div></>}
  </section>;
}
