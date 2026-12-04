import { useLayoutEffect, useState } from "react";
import { createPortal } from "react-dom";
import { formatInr } from "@/lib/format";

export type SuggestMenuItem = {
  "Item Code": string;
  "Item Name": string;
  Rate: string;
  Category?: string;
};

type Props = {
  anchor: HTMLElement | null;
  items: SuggestMenuItem[];
  activeIndex: number;
  onHover: (index: number) => void;
  onPick: (item: SuggestMenuItem) => void;
};

export function MenuSuggest({ anchor, items, activeIndex, onHover, onPick }: Props) {
  const [pos, setPos] = useState<{ top: number; left: number; width: number; maxHeight: number } | null>(
    null
  );

  useLayoutEffect(() => {
    if (!anchor || !items.length) {
      setPos(null);
      return;
    }

    function place() {
      if (!anchor) return;
      const r = anchor.getBoundingClientRect();
      const maxHeight = Math.min(window.innerHeight * 0.42, 280);
      const width = Math.min(Math.max(r.width, Math.min(320, window.innerWidth - 20)), window.innerWidth - 20);
      let left = Math.max(10, r.left);
      if (left + width > window.innerWidth - 10) {
        left = Math.max(10, window.innerWidth - 10 - width);
      }
      const spaceBelow = window.innerHeight - r.bottom - 12;
      const spaceAbove = r.top - 12;
      let top = r.bottom + 2;
      let height = maxHeight;
      if (spaceBelow < 120 && spaceAbove > spaceBelow) {
        height = Math.min(maxHeight, spaceAbove);
        top = Math.max(8, r.top - height - 2);
      } else {
        height = Math.min(maxHeight, Math.max(spaceBelow, 120));
      }
      setPos({ top, left, width, maxHeight: height });
    }

    place();
    window.addEventListener("resize", place);
    window.addEventListener("scroll", place, true);
    return () => {
      window.removeEventListener("resize", place);
      window.removeEventListener("scroll", place, true);
    };
  }, [anchor, items.length]);

  if (!pos || !items.length) return null;

  return createPortal(
    <div
      className="busy-suggest busy-suggest-portal"
      role="listbox"
      style={{
        position: "fixed",
        top: pos.top,
        left: pos.left,
        width: pos.width,
        maxHeight: pos.maxHeight,
        right: "auto",
        zIndex: 200,
      }}
    >
      {items.map((m, oi) => (
        <button
          key={m["Item Code"]}
          type="button"
          role="option"
          aria-selected={oi === activeIndex}
          className={oi === activeIndex ? "active" : undefined}
          onMouseDown={(e) => e.preventDefault()}
          onMouseEnter={() => onHover(oi)}
          onClick={() => onPick(m)}
        >
          <span>{m["Item Name"]}</span>
          <span>{formatInr(m.Rate)}</span>
        </button>
      ))}
    </div>,
    document.body
  );
}
