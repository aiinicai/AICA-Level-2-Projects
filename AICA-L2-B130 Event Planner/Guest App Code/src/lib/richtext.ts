/**
 * A tiny, safe text format for organiser-written content. It is stored as plain text, so old entries stay valid.
 *
 *   **bold**   *italic*   [link text](https://example.com)   {gold|coloured or styled words}
 *   Lines starting with "- " are bullets, lines starting with "1. " are a numbered list.
 *
 * Styles in braces: colours gold, royal, green, rose, grey; fonts serif, script; sizes large, small.
 * The text is turned into a small tree and drawn with React elements, never as raw HTML, so nothing a writer
 * types can run code. Unknown or unfinished markers are simply shown as the characters typed.
 */

export const COLOURS = ["gold", "royal", "green", "rose", "grey"] as const;
export const FONTS = ["serif", "script"] as const;
export const SIZES = ["large", "small"] as const;
export const STYLES: ReadonlyArray<string> = [...COLOURS, ...FONTS, ...SIZES];

export type Inline =
  | { t: "text"; v: string }
  | { t: "bold"; c: Inline[] }
  | { t: "italic"; c: Inline[] }
  | { t: "link"; href: string; c: Inline[] }
  | { t: "style"; name: string; c: Inline[] }
  | { t: "br" };

export type Block = { t: "p"; c: Inline[] } | { t: "ul"; items: Inline[][] } | { t: "ol"; start: number; items: Inline[][] };

const MAX_DEPTH = 6;

/** Only web, mail and phone links are allowed. Anything else (such as javascript:) is dropped. */
export function safeHref(raw: string): string | null {
  const href = raw.trim();
  return /^(https?:\/\/|mailto:|tel:)[^\s<>"']+$/i.test(href) ? href : null;
}

function closingBrace(src: string, from: number): number {
  let depth = 1;
  for (let i = from; i < src.length; i += 1) {
    if (src[i] === "{") depth += 1;
    else if (src[i] === "}") {
      depth -= 1;
      if (depth === 0) return i;
    }
  }
  return -1;
}

function pushText(out: Inline[], v: string): void {
  if (!v) return;
  const last = out.at(-1);
  if (last && last.t === "text") last.v += v;
  else out.push({ t: "text", v });
}

export function parseInline(src: string, depth = 0): Inline[] {
  const out: Inline[] = [];
  if (depth > MAX_DEPTH) return [{ t: "text", v: src }];
  let i = 0;
  while (i < src.length) {
    const ch = src[i] ?? "";
    if (ch === "*" && src[i + 1] === "*") {
      const end = src.indexOf("**", i + 2);
      if (end > i + 2) {
        out.push({ t: "bold", c: parseInline(src.slice(i + 2, end), depth + 1) });
        i = end + 2;
        continue;
      }
    } else if (ch === "*") {
      const end = src.indexOf("*", i + 1);
      const inner = end > i + 1 ? src.slice(i + 1, end) : "";
      if (inner && !/^\s|\s$/.test(inner)) {
        out.push({ t: "italic", c: parseInline(inner, depth + 1) });
        i = end + 1;
        continue;
      }
    } else if (ch === "[") {
      const m = /^\[([^\]\n]+)\]\(([^)\s]+)\)/.exec(src.slice(i));
      const href = m?.[2] ? safeHref(m[2]) : null;
      if (m && m[1] && href) {
        out.push({ t: "link", href, c: parseInline(m[1], depth + 1) });
        i += m[0].length;
        continue;
      }
    } else if (ch === "{") {
      const m = /^\{([a-z]+)\|/.exec(src.slice(i));
      if (m && m[1] && STYLES.includes(m[1])) {
        const start = i + m[0].length;
        const end = closingBrace(src, start);
        if (end > start) {
          out.push({ t: "style", name: m[1], c: parseInline(src.slice(start, end), depth + 1) });
          i = end + 1;
          continue;
        }
      }
    }
    pushText(out, ch);
    i += 1;
  }
  return out;
}

function lines(src: string): string[] {
  return src.replace(/\r\n?/g, "\n").split("\n");
}

/** Splits text into paragraphs and lists. A single line break inside a paragraph is kept as a line break. */
export function parseBlocks(src: string): Block[] {
  const blocks: Block[] = [];
  let para: string[] = [];
  let inList = false;
  let afterBlank = false; // a blank line starts a new list, so spacing between verses is kept
  const flush = () => {
    if (para.length === 0) return;
    const c: Inline[] = [];
    para.forEach((line, i) => {
      if (i > 0) c.push({ t: "br" });
      c.push(...parseInline(line));
    });
    blocks.push({ t: "p", c });
    para = [];
  };
  for (const raw of lines(src)) {
    const bullet = /^\s*[-•]\s+(.*)$/.exec(raw);
    const numbered = /^\s*\d+[.)]\s+(.*)$/.exec(raw);
    const item = bullet ?? numbered;
    if (item) {
      flush();
      const continuing = !afterBlank;
      inList = true;
      afterBlank = false;
      const kind = bullet ? "ul" : "ol";
      const last = blocks.at(-1);
      if (last && last.t === kind && continuing) last.items.push(parseInline(item[1] ?? ""));
      else if (kind === "ul") blocks.push({ t: "ul", items: [parseInline(item[1] ?? "")] });
      else blocks.push({ t: "ol", start: Number(/\d+/.exec(raw)?.[0] ?? 1), items: [parseInline(item[1] ?? "")] });
    } else if (raw.trim() === "") {
      flush();
      inList = false;
      afterBlank = true;
    } else if (inList) {
      // A line right under a list item belongs to that item (a wrapped line, or the next line of a verse).
      const last = blocks.at(-1);
      const tail = last && last.t !== "p" ? last.items.at(-1) : undefined;
      if (tail) tail.push({ t: "br" }, ...parseInline(raw.trim()));
    } else {
      para.push(raw);
    }
  }
  flush();
  return blocks;
}

function plainInline(nodes: Inline[]): string {
  return nodes
    .map((n) => {
      if (n.t === "text") return n.v;
      if (n.t === "br") return " ";
      return plainInline(n.c);
    })
    .join("");
}

/** The words only, with every marker removed. Used for phone alerts and the one-line banner. */
export function stripMarkup(src: string): string {
  return parseBlocks(src)
    .map((b) => (b.t === "p" ? plainInline(b.c) : b.items.map((i) => `• ${plainInline(i)}`).join(" ")))
    .join(" ")
    .replace(/\s+/g, " ")
    .trim();
}
