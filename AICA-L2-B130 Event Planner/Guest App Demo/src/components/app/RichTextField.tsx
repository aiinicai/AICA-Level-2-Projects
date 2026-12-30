import { Bold, Italic, Link2, List, ListOrdered } from "lucide-react";
import { useId, useRef, useState } from "react";
import { toast } from "sonner";

import { RichText } from "@/components/app/RichText";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { COLOURS, FONTS, safeHref, SIZES } from "@/lib/richtext";

type Edit = { value: string; from: number; to: number };

/** Wraps the selected words in a pair of markers. With nothing selected it inserts a word to type over. */
export function wrapSelection(value: string, from: number, to: number, open: string, close: string, filler = "text"): Edit {
  const chosen = value.slice(from, to) || filler;
  const next = value.slice(0, from) + open + chosen + close + value.slice(to);
  return { value: next, from: from + open.length, to: from + open.length + chosen.length };
}

/** Puts a list marker in front of every selected line. Lines that already have it lose it, so the button toggles. */
export function toggleList(value: string, from: number, to: number, ordered: boolean): Edit {
  const start = value.lastIndexOf("\n", Math.max(0, from - 1)) + 1;
  const endIdx = value.indexOf("\n", to);
  const end = endIdx === -1 ? value.length : endIdx;
  const chunk = value.slice(start, end);
  const rows = chunk.split("\n");
  const marker = (i: number) => (ordered ? `${i + 1}. ` : "- ");
  const has = rows.every((r) => (ordered ? /^\d+[.)]\s/.test(r) : /^[-•]\s/.test(r)));
  const next = rows
    .map((r, i) => (has ? r.replace(ordered ? /^\d+[.)]\s/ : /^[-•]\s/, "") : marker(i) + r.replace(/^([-•]|\d+[.)])\s+/, "")))
    .join("\n");
  return { value: value.slice(0, start) + next + value.slice(end), from: start, to: start + next.length };
}

type Props = {
  id?: string;
  value: string;
  onChange: (value: string) => void;
  rows?: number;
  maxLength?: number;
  required?: boolean;
  placeholder?: string;
};

const selectClass = "h-9 rounded-lg border border-input bg-card px-2 text-sm";

/**
 * A text box with a small formatting bar: bold, italic, lists, links, colour, font and size.
 * The result is stored as plain text with simple markers (see lib/richtext), so it works wherever plain text did.
 */
export function RichTextField({ id, value, onChange, rows = 5, maxLength, required, placeholder }: Props) {
  const ref = useRef<HTMLTextAreaElement>(null);
  const [preview, setPreview] = useState(false);
  const helpId = useId();

  const apply = (make: (v: string, from: number, to: number) => Edit) => {
    const el = ref.current;
    if (!el) return;
    const edit = make(el.value, el.selectionStart, el.selectionEnd);
    if (maxLength && edit.value.length > maxLength) {
      toast.error("That would go over the length limit.");
      return;
    }
    onChange(edit.value);
    requestAnimationFrame(() => {
      el.focus();
      el.setSelectionRange(edit.from, edit.to);
    });
  };

  const style = (name: string) => apply((v, f, t) => wrapSelection(v, f, t, `{${name}|`, "}"));
  const pick = (e: React.ChangeEvent<HTMLSelectElement>) => {
    if (e.target.value) style(e.target.value);
    e.target.value = "";
  };
  const link = () => {
    const url = window.prompt("Paste the web address (starting with https://)");
    if (!url) return;
    const href = safeHref(url);
    if (!href) {
      toast.error("That address cannot be used. Start it with https://");
      return;
    }
    apply((v, f, t) => wrapSelection(v, f, t, "[", `](${href})`, "link text"));
  };

  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-center gap-1" role="toolbar" aria-label="Text formatting">
        <Button type="button" size="icon" variant="outline" aria-label="Bold" onClick={() => apply((v, f, t) => wrapSelection(v, f, t, "**", "**"))}>
          <Bold aria-hidden />
        </Button>
        <Button type="button" size="icon" variant="outline" aria-label="Italic" onClick={() => apply((v, f, t) => wrapSelection(v, f, t, "*", "*"))}>
          <Italic aria-hidden />
        </Button>
        <Button type="button" size="icon" variant="outline" aria-label="Bullet list" onClick={() => apply((v, f, t) => toggleList(v, f, t, false))}>
          <List aria-hidden />
        </Button>
        <Button type="button" size="icon" variant="outline" aria-label="Numbered list" onClick={() => apply((v, f, t) => toggleList(v, f, t, true))}>
          <ListOrdered aria-hidden />
        </Button>
        <Button type="button" size="icon" variant="outline" aria-label="Add a link" onClick={link}>
          <Link2 aria-hidden />
        </Button>
        <select className={selectClass} aria-label="Colour" defaultValue="" onChange={pick}>
          <option value="">Colour</option>
          {COLOURS.map((c) => (
            <option key={c} value={c}>
              {c[0]?.toUpperCase()}
              {c.slice(1)}
            </option>
          ))}
        </select>
        <select className={selectClass} aria-label="Font" defaultValue="" onChange={pick}>
          <option value="">Font</option>
          {FONTS.map((f) => (
            <option key={f} value={f}>
              {f === "serif" ? "Elegant serif" : "Script"}
            </option>
          ))}
        </select>
        <select className={selectClass} aria-label="Size" defaultValue="" onChange={pick}>
          <option value="">Size</option>
          {SIZES.map((s) => (
            <option key={s} value={s}>
              {s === "large" ? "Large" : "Small"}
            </option>
          ))}
        </select>
        <Button type="button" size="sm" variant={preview ? "default" : "ghost"} aria-pressed={preview} onClick={() => setPreview((p) => !p)}>
          Preview
        </Button>
      </div>
      <Textarea
        ref={ref}
        id={id}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        rows={rows}
        maxLength={maxLength}
        required={required}
        placeholder={placeholder}
        aria-describedby={helpId}
      />
      <p id={helpId} className="text-sm text-muted-foreground">
        Select words, then press a button. The marks like ** and {"{gold|"} are normal. Guests see the finished look.
      </p>
      {preview ? (
        <div className="rounded-xl border border-dashed border-border bg-soft p-3" aria-label="Preview">
          {value.trim() ? <RichText text={value} /> : <p className="text-muted-foreground">Nothing to preview yet.</p>}
        </div>
      ) : null}
    </div>
  );
}
