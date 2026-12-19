"use client";

import { useEffect, useRef } from "react";

/**
 * Focus the first field once when a dialog opens, close on Escape, and give focus back on close.
 * Runs only on open: the parent re-renders on every key press (with a new onClose each time),
 * and re-running would move the cursor out of the field being typed in.
 */
function useDialogFocus(ref: React.RefObject<HTMLElement | null>, onClose: () => void, selector: string) {
  const close = useRef(onClose);
  close.current = onClose;
  useEffect(() => {
    const prev = document.activeElement as HTMLElement | null;
    const root = ref.current;
    (root?.querySelector<HTMLElement>(`.panel-b :is(${selector})`) ?? root?.querySelector<HTMLElement>(selector))?.focus();
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") close.current(); };
    document.addEventListener("keydown", onKey);
    return () => { document.removeEventListener("keydown", onKey); prev?.focus(); };
  }, [ref, selector]);
}
import { Icon } from "@/components/icons";

/**
 * Confirmation dialog (designs S14 convert, S17 disqualify, S22 launch): overlay, title,
 * body, footer buttons. Closes on Escape or the close button.
 */
export function Dialog({ title, onClose, children, footer, width = 560 }: {
  title: string; onClose: () => void; children: React.ReactNode; footer: React.ReactNode; width?: number;
}) {
  const ref = useRef<HTMLDivElement>(null);
  useDialogFocus(ref, onClose, "textarea, input:not([type=hidden]):not(.sr-only), select, button.btn-primary, button");
  return (
    <>
      <div className="overlay modal-fixed" onClick={onClose} />
      <div ref={ref} className="dialog modal-fixed" role="dialog" aria-modal="true" aria-labelledby="dlg-h" style={{ top: 120, width }}>
        <div className="panel-h">
          <h2 id="dlg-h">{title}</h2>
          <button className="ib" type="button" aria-label="Close" title="Close" onClick={onClose}><Icon name="x" size={16} /></button>
        </div>
        <div className="panel-b">{children}</div>
        <div className="panel-f">{footer}</div>
      </div>
    </>
  );
}

/** Side panel (designs S07 add holding / mark as sold, S19 new override): slides in from the right. */
export function SidePanel({ title, subtitle, onClose, children, footer }: {
  title: string; subtitle?: string; onClose: () => void; children: React.ReactNode; footer: React.ReactNode;
}) {
  const ref = useRef<HTMLElement>(null);
  useDialogFocus(ref, onClose, "input:not([type=hidden]):not(.sr-only), textarea, select, button");
  return (
    <>
      <div className="overlay modal-fixed" onClick={onClose} />
      <aside ref={ref} className="panel modal-fixed" role="dialog" aria-modal="true" aria-labelledby="panel-h">
        <div className="panel-h">
          <div>
            <h2 id="panel-h">{title}</h2>
            {subtitle && <p className="small muted" style={{ marginTop: 2 }}>{subtitle}</p>}
          </div>
          <button className="ib" type="button" aria-label="Close panel" title="Close panel" onClick={onClose}><Icon name="x" size={16} /></button>
        </div>
        <div className="panel-b">{children}</div>
        <div className="panel-f">{footer}</div>
      </aside>
    </>
  );
}
