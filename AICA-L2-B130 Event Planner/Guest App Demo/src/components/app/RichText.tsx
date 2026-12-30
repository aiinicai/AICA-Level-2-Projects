import type { ReactNode } from "react";

import { parseBlocks, type Inline } from "@/lib/richtext";
import { cn } from "@/lib/utils";

const STYLE_CLASS: Record<string, string> = {
  gold: "text-gold-ink",
  royal: "text-primary",
  green: "rt-green",
  rose: "rt-rose",
  grey: "text-muted-foreground",
  serif: "font-display",
  script: "rt-script",
  large: "text-[1.35em] leading-snug",
  small: "text-[0.85em]",
};

function renderInline(nodes: Inline[]): ReactNode[] {
  return nodes.map((n, i) => {
    switch (n.t) {
      case "text":
        return n.v;
      case "br":
        return <br key={i} />;
      case "bold":
        return <strong key={i}>{renderInline(n.c)}</strong>;
      case "italic":
        return <em key={i}>{renderInline(n.c)}</em>;
      case "link":
        return (
          <a key={i} href={n.href} target="_blank" rel="noreferrer noopener" className="text-primary underline underline-offset-2">
            {renderInline(n.c)}
          </a>
        );
      case "style":
        return (
          <span key={i} className={STYLE_CLASS[n.name]}>
            {renderInline(n.c)}
          </span>
        );
    }
  });
}

/**
 * Draws organiser text with its bold, italics, bullets, links, colours and fonts. Built from React elements only,
 * so typed HTML is shown as text and can never run.
 */
export function RichText({ text, className }: { text: string; className?: string }) {
  const blocks = parseBlocks(text);
  if (blocks.length === 0) return null;
  return (
    <div className={cn("space-y-2", className)}>
      {blocks.map((b, i) => {
        if (b.t === "p") return <p key={i}>{renderInline(b.c)}</p>;
        const Tag = b.t === "ul" ? "ul" : "ol";
        return (
          <Tag key={i} start={b.t === "ol" ? b.start : undefined} className={cn("space-y-1 pl-6", b.t === "ul" ? "list-disc" : "list-decimal")}>
            {b.items.map((item, j) => (
              <li key={j}>{renderInline(item)}</li>
            ))}
          </Tag>
        );
      })}
    </div>
  );
}
