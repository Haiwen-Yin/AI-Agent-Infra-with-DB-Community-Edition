import React, { useEffect, useImperativeHandle, useRef, useState } from "react";
import { AtSign, Slash, Send } from "lucide-react";
import { commandDraft, commandPlaceholder, commandQuery, hasCommandPlaceholders, mentionQuery, rebaseMentions, selectedMentionIds } from "./channelCompletion";
import type { Mention } from "./channelCompletion";

type Row = Record<string, any>;
export type ChannelComposerHandle = { insertCommand: (draft: string) => void };
type Props = {
  ref?: React.Ref<ChannelComposerHandle>;
  direct?: boolean;
  body: string; setBody: (body: string) => void; members: Row[]; commands: Row[];
  threads: Row[]; threadId: string; setThreadId: (id: string) => void;
  sending: boolean; readOnly?: boolean; feedback: string; lang: "zh" | "en";
  text: (zh: string, en: string) => string;
  onSend: (mentions: string[]) => Promise<void>;
};

const managementMentionLabel = (item: Row) => {
  const id = String(item.principal_id || "");
  if (id === "SYSTEM_COMPLIANCE_ADMIN_AGENT") return "Compliance Admin Agent";
  if (id === "SYSTEM_PLATFORM_ADMIN_AGENT") return "Platform Admin Agent";
  return String(item.display_name || item.principal_id || "").trim();
};

export default function ChannelComposer(props: Props) {
  const { body, setBody, members, commands, text } = props;
  const input = useRef<HTMLTextAreaElement>(null);
  const composing = useRef(false);
  const [caret, setCaret] = useState(body.length);
  const [bindings, setBindings] = useState<{ body: string; mentions: Mention[] }>({ body, mentions: [] });
  const [active, setActive] = useState(0);
  const [dismissed, setDismissed] = useState(false);
  const [error, setError] = useState("");
  const mentions = rebaseMentions(bindings.body, body, bindings.mentions);
  const possibleMention = props.direct ? null : mentionQuery(body, caret);
  const mention = possibleMention && !mentions.some((item) => item.start === possibleMention.start && caret > item.end) ? possibleMention : null;
  const query = commandQuery(body);
  const mentionItems = mention ? members.filter((item) =>
    `${managementMentionLabel(item)} ${item.display_name || ""} ${item.principal_id}`.toLowerCase().includes(mention.query)).slice(0, 8) : [];
  const commandItems = query !== null ? commands.filter((item) =>
    `${item.command_key} ${item.metadata?.name_zh || ""} ${item.metadata?.name_en || ""} ${item.metadata?.summary_zh || ""}`.toLowerCase().includes(query)).slice(0, 10) : [];
  const items = dismissed ? [] : mention ? mentionItems : commandItems;
  const index = Math.min(active, Math.max(items.length - 1, 0));
  useEffect(() => {
    document.getElementById(`channel-completion-${index}`)?.scrollIntoView({ block: "nearest", inline: "nearest" });
  }, [index, body, dismissed]);
  const update = (next: string, position: number, nextMentions = rebaseMentions(body, next, mentions)) => {
    setBindings({ body: next, mentions: nextMentions });
    setBody(next); setCaret(position); setActive(0); setDismissed(false); setError("");
  };
  const focus = (start: number, end = start) => requestAnimationFrame(() => {
    input.current?.focus(); input.current?.setSelectionRange(start, end);
  });
  const insertCommand = (draft: string) => {
    if (props.readOnly || props.sending) return;
    update(draft, draft.length);
    setDismissed(true);
    const placeholder = commandPlaceholder(draft);
    const start = placeholder?.index ?? draft.length;
    focus(start, start + (placeholder?.[0].length ?? 0));
  };
  useImperativeHandle(props.ref, () => ({ insertCommand }));
  const pick = (item: Row) => {
    if (mention) {
      const label = `@${managementMentionLabel(item)}`;
      const next = body.slice(0, mention.start) + label + " " + body.slice(mention.end);
      const position = mention.start + label.length + 1;
      update(next, position, [...rebaseMentions(body, next, mentions), { start: mention.start, end: position - 1, label, principalId: String(item.principal_id) }]);
      setDismissed(true); focus(position);
    } else {
      insertCommand(commandDraft(item.command_key, item.example, item.execution_mode));
    }
  };
  const submit = async () => {
    if (props.readOnly || props.sending || composing.current || !body.trim()) return;
    if (!props.direct && hasCommandPlaceholders(body)) { setError(text("请填写必填参数，并删去不使用的可选占位符。", "Fill in required parameters and remove unused optional placeholders.")); return; }
    const memberIds = new Set(members.map((item) => String(item.principal_id)));
    const selectedIds = selectedMentionIds(body, mentions, memberIds);
    // Accept the localized labels for the two built-in management Agents when
    // a user types them directly instead of selecting autocomplete.
    const directIds = members.filter((item) => {
      const id = String(item.principal_id || "");
      if (id !== "SYSTEM_COMPLIANCE_ADMIN_AGENT" && id !== "SYSTEM_PLATFORM_ADMIN_AGENT") return false;
      return body.includes(`@${managementMentionLabel(item)}`);
    }).map((item) => String(item.principal_id));
    await props.onSend([...new Set([...selectedIds, ...directIds])]);
  };
  const insertMention = () => {
    if (props.readOnly) return;
    const position = input.current?.selectionStart ?? body.length;
    const prefix = position && !/\s/.test(body[position - 1]) ? " " : "";
    const next = body.slice(0, position) + prefix + "@" + body.slice(position);
    const nextCaret = position + prefix.length + 1;
    update(next, nextCaret); focus(nextCaret);
  };
  const openCommandCompletion = () => {
    const draft = body.trim() ? body : "/";
    update(draft, draft.length);
    focus(draft.length);
  };
  const completionLabel = text("补全平台命令", "Complete platform command");
  return <form className="message-compose" onSubmit={(event) => { event.preventDefault(); void submit(); }}>
    <div className="channel-composer-input">
      {items.length > 0 && <div id="channel-completions" className="mention-menu channel-completions" role="listbox" aria-label={mention ? text("频道成员", "Channel members") : text("平台命令", "Platform commands")}>
        {items.map((item, i) => <button id={`channel-completion-${i}`} key={String(mention ? item.principal_id : item.command_key)} type="button" role="option" aria-selected={i === index} onMouseDown={(event) => event.preventDefault()} onClick={() => pick(item)}>
          <span><b>{mention ? item.display_name || item.principal_id : `/platform ${item.command_key}`}</b><small>{mention ? item.principal_id : item.metadata?.[props.lang === "zh" ? "name_zh" : "name_en"]}</small></span>
          <small>{mention ? item.principal_type : `${item.risk_level} · ${item.execution_mode}`}</small>
        </button>)}
      </div>}
      <textarea ref={input} aria-label={text("消息内容", "Message")} aria-autocomplete="list" aria-controls={items.length ? "channel-completions" : undefined} aria-activedescendant={items.length ? `channel-completion-${index}` : undefined}
        disabled={props.readOnly} value={body} onChange={(event) => update(event.target.value, event.target.selectionStart)}
        onSelect={(event) => { setCaret(event.currentTarget.selectionStart); }}
        onCompositionStart={() => { composing.current = true; }} onCompositionEnd={() => { composing.current = false; }}
        onKeyDown={(event) => {
          if (composing.current || event.nativeEvent.isComposing || event.keyCode === 229) return;
          if (event.key === "Escape") { event.preventDefault(); setDismissed(true); return; }
          if (items.length && ["ArrowDown", "ArrowUp"].includes(event.key)) { event.preventDefault(); setActive((index + (event.key === "ArrowDown" ? 1 : -1) + items.length) % items.length); return; }
          if (items.length && (event.key === "Tab" || (event.key === "Enter" && !event.shiftKey))) { event.preventDefault(); pick(items[index]); return; }
          if (event.key === "Enter" && !event.shiftKey) { event.preventDefault(); void submit(); }
        }} />
      {(error || props.feedback) && <small className="operation-feedback" role="status">{error || props.feedback}</small>}
      {!dismissed && mention && !mentionItems.length && <small role="status">{text("没有匹配的频道成员", "No matching channel members")}</small>}
    </div>
    <div className="compose-controls">
      {!props.direct && <button type="button" className="icon-button" disabled={props.readOnly} title={text("提及成员", "Mention member")} onClick={insertMention}><AtSign size={17} /></button>}
      {commands.length > 0 && <button type="button" className="icon-button" disabled={props.readOnly || props.sending || (query === null && Boolean(body.trim()))} title={completionLabel} aria-label={completionLabel} onClick={openCommandCompletion}><Slash size={17} /></button>}
      {!props.direct && <select aria-label={text("消息线程", "Message thread")} value={props.threadId} onChange={(event) => props.setThreadId(event.target.value)}><option value="">{text("频道消息", "Channel message")}</option>{props.threads.map((item) => <option key={item.thread_id} value={item.thread_id}>{item.thread_type} · {item.thread_id}</option>)}</select>}
      <button className="primary-button" disabled={props.readOnly || !body.trim() || props.sending}><Send size={16} />{props.sending ? text("发送中", "Sending") : text("发送", "Send")}</button>
    </div>
  </form>;
}
