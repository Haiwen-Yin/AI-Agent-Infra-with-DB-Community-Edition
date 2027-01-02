import React, { useEffect, useRef } from "react";
import { X } from "lucide-react";

const openDrawers: HTMLElement[] = [];

export default function DetailDrawer({
  open,
  title,
  onClose,
  text,
  children,
  wide = false,
}: {
  open: boolean;
  title: string;
  onClose: () => void;
  text: (zh: string, en: string) => string;
  children: React.ReactNode;
  wide?: boolean;
}) {
  const drawer = useRef<HTMLElement>(null);
  const dismiss = useRef(onClose);
  dismiss.current = onClose;
  useEffect(() => {
    const panel = drawer.current;
    if (!open || !panel) return;
    const previous = document.activeElement;
    openDrawers.push(panel);
    const controls = () => Array.from(panel.querySelectorAll<HTMLElement>(
      "button, a[href], input, select, textarea, [tabindex], [contenteditable=true]"
    )).filter(el => el.tabIndex >= 0 && !el.matches(":disabled") &&
      !el.closest("[inert]") && el.getClientRects().length && getComputedStyle(el).visibility !== "hidden");
    (controls()[0] || panel).focus();
    const handleKey = (event: KeyboardEvent) => {
      if (event.defaultPrevented || event.isComposing || openDrawers.at(-1) !== panel) return;
      if (event.key === "Escape") {
        event.preventDefault();
        dismiss.current();
      } else if (event.key === "Tab") {
        const items = controls();
        const index = items.findIndex(el => el === document.activeElement);
        if (index < 0 || index === (event.shiftKey ? 0 : items.length - 1)) {
          event.preventDefault();
          (items[event.shiftKey ? items.length - 1 : 0] || panel).focus();
        }
      }
    };
    window.addEventListener("keydown", handleKey);
    return () => {
      window.removeEventListener("keydown", handleKey);
      const top = openDrawers.at(-1) === panel;
      openDrawers.splice(openDrawers.indexOf(panel), 1);
      if (top && previous instanceof HTMLElement && previous.isConnected) previous.focus();
    };
  }, [open]);
  if (!open) return null;
  return (
    <div
      className="detail-backdrop"
      role="presentation"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget) onClose();
      }}
    >
      <aside
        ref={drawer}
        tabIndex={-1}
        className={`detail-drawer ${wide ? "wide" : ""}`}
        role="dialog"
        aria-modal="true"
        aria-label={title}
      >
        <div className="subhead">
          <h2>{title}</h2>
          <button
            type="button"
            className="small-button drawer-close"
            onClick={onClose}
            aria-label={text("关闭", "Close")}
          >
            <X size={16} />{text("关闭", "Close")}
          </button>
        </div>
        {children}
      </aside>
    </div>
  );
}
