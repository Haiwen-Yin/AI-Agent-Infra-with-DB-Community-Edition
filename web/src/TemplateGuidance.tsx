import React, { useRef, useState } from "react";

type Language = "zh" | "en";
const examples = [
  ["写作专家", "Writing", "帮助业务团队把素材整理为面向指定读者的文稿。", "Turn the supplied material into a draft for the intended audience.",
    "先确认受众和目的，保留原文的数字、人名和日期。", "Confirm the audience and purpose. Preserve names, figures and dates.",
    "标题、正文、待核实清单。只起草，不发送。", "Provide a title, draft and facts to verify. Do not send anything."],
  ["数据分析专家", "Data analysis", "帮助负责人判断经营指标变化。", "Help the owner interpret changes in business metrics.",
    "核对周期、单位和数据来源，再计算差额与变化率。区分相关与因果。", "Check periods, units and sources before computing differences and rates. Separate correlation from causation.",
    "先写结论，再列出基期、本期、差额和依据。基数为零时不计算变化率。", "State findings first, then baseline, current values, differences and sources. Omit rates for a zero baseline."],
  ["办公助手", "Office assistant", "将会议记录整理成可跟进的工作清单。", "Turn meeting notes into a follow-up list.",
    "区分提议和已确认的决议，合并重复事项。", "Separate suggestions from decisions and merge duplicates.",
    "列出决议、待办、负责人和截止日期。不代发通知。", "List decisions, actions, owners and deadlines. Do not send notices."],
];
const limit = 4000;

export default function TemplateGuidance({text, busy, expert}: {
  text: (zh: string, en: string) => string;
  busy: boolean;
  expert: boolean;
}) {
  const [lang, setLang] = useState<Language>(text("zh", "en") as Language);
  const [example, setExample] = useState(0);
  const [draft, setDraft] = useState({zh: "", en: ""});
  const [feedback, setFeedback] = useState("");
  const [reading, setReading] = useState(false);
  const file = useRef<HTMLInputElement>(null);
  const zh = lang === "zh";
  const row = examples[example];
  const sample = zh
    ? ["角色与目标", row[2], "处理方法", row[4], "输出格式", row[6], "信息不足时", "列出缺少的依据，先追问关键条件，不编造事实。"].join("\n")
    : ["Role and goal", row[3], "Method", row[5], "Output", row[7], "Missing information", "Identify missing evidence and ask specific questions. Do not invent facts."].join("\n");
  function download() {
    const url = URL.createObjectURL(new Blob([sample], {type:"text/plain;charset=utf-8"}));
    const link = document.createElement("a");
    link.href = url;
    link.download = "agent-template-" + ["writing","analysis","office"][example] + "-" + lang + ".txt";
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
  function replace(value: string) {
    if (draft[lang] && !window.confirm(text("替换当前语言的模板正文？其他字段保持不变。", "Replace guidance in this language only? Other fields will be preserved."))) return;
    setDraft(old => ({...old, [lang]:value}));
    setFeedback(text("已填入正文。请核对后再保存草稿。", "Guidance filled in. Review it before saving the draft."));
  }
  async function readText(input: HTMLInputElement) {
    const source = input.files?.[0];
    input.value = "";
    if (!source) return;
    setReading(true);
    try {
      if (!/\.(txt|md)$/i.test(source.name) || source.size > 65536) throw Error();
      const content = new TextDecoder("utf-8", {fatal:true}).decode(await source.arrayBuffer()).replace(/\r\n?/g,"\n").trim();
      if (!content || content.includes("\0") || content.length > limit) throw Error();
      replace(content);
    } catch {
      setFeedback(text("未导入。请选择非空的 UTF-8 TXT 或 Markdown 文件，文件不超过 64 KiB，正文不超过 4000 字符。", "Import failed. Choose a non-empty UTF-8 TXT or Markdown file up to 64 KiB and 4,000 characters."));
    } finally { setReading(false); }
  }
  return <div className="template-guidance" aria-busy={reading}>
    <strong>{expert ? text("专家正文 · 会话方向", "Expert guidance · Chat direction") : text("模板正文 · 专家方向", "Template guidance · Specialization")}</strong>
    <p className="cx-form-hint">{text("描述专家擅长的任务、分析步骤、输出格式和何时追问。模型、知识、Graph、工具和技能由平台统一提供，模板不授予权限。", "Describe the goal, method, output and when to ask questions. Models, knowledge, Graph, tools and skills remain platform-managed. Templates grant no permissions.")}</p>
    <div className="action-button-row">
      <select aria-label={text("正文语言","Guidance language")} value={lang} disabled={busy || reading} onChange={e=>{setLang(e.target.value as Language);setFeedback("");}}>
        <option value="zh">中文</option><option value="en">English</option>
      </select>
      <select aria-label={text("专家方向示例","Example specialization")} value={example} onChange={e=>setExample(Number(e.target.value))}>
        {examples.map(([cn,en],i)=><option key={en} value={i}>{text(cn,en)}</option>)}
      </select>
      <button className="small-button" type="button" disabled={busy || reading} onClick={()=>replace(sample)}>{text("填入示例","Use example")}</button>
      <button className="small-button" type="button" disabled={busy || reading} onClick={()=>file.current?.click()}>{text("导入文本","Import text")}</button>
      <button className="small-button" type="button" onClick={download}>{text("下载文件范例","Download sample file")}</button>
      <input hidden style={{display:"none"}} ref={file} type="file" accept=".txt,.md" onChange={e=>void readText(e.currentTarget)}/>
    </div>
    <textarea className="config-textarea" aria-label={text("模板正文","Template guidance")} lang={lang}
      disabled={busy || reading} placeholder={sample} value={draft[lang]} maxLength={limit}
      onChange={e=>{setDraft({...draft,[lang]:e.target.value});setFeedback("");}}/>
    <input type="hidden" name="guidance_zh" value={draft.zh.trim()}/>
    <input type="hidden" name="guidance_en" value={draft.en.trim()}/>
    <small>{draft[lang].length} / {limit} · {expert ? text("直接编写或导入 UTF-8 TXT、Markdown 纯文本。未填写正文时，按会话语言使用用途说明。", "Type or import plain UTF-8 TXT or Markdown. An empty language uses its summary.") : text("可直接编写，或导入 UTF-8 TXT、Markdown 纯文本。业务频道按回复语言使用正文，未填写时沿用该语言的用途说明。", "Write here or import UTF-8 TXT or Markdown as plain text. Business channels fall back to the purpose summary when guidance in the reply language is empty.")}</small>
    <div role="status">{feedback}</div>
  </div>;
}
