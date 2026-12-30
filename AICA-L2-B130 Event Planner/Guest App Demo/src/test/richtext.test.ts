import { describe, expect, it } from "vitest";

import { parseBlocks, parseInline, safeHref, stripMarkup } from "@/lib/richtext";

describe("richtext", () => {
  it("leaves plain text alone", () => {
    expect(parseInline("Just words, 5 * 3 = 15")).toEqual([{ t: "text", v: "Just words, 5 * 3 = 15" }]);
    expect(stripMarkup("Hello\nthere")).toBe("Hello there");
  });

  it("reads bold, italic and nesting", () => {
    expect(parseInline("a **b** *c*")).toEqual([
      { t: "text", v: "a " },
      { t: "bold", c: [{ t: "text", v: "b" }] },
      { t: "text", v: " " },
      { t: "italic", c: [{ t: "text", v: "c" }] },
    ]);
    const nested = parseInline("{gold|**Big** news}");
    expect(nested[0]).toMatchObject({ t: "style", name: "gold" });
    expect(stripMarkup("{gold|**Big** news}")).toBe("Big news");
  });

  it("accepts only safe links", () => {
    expect(safeHref("https://example.com/a?b=1")).toBe("https://example.com/a?b=1");
    expect(safeHref("mailto:a@b.com")).toBe("mailto:a@b.com");
    expect(safeHref("javascript:alert(1)")).toBeNull();
    expect(safeHref("data:text/html,<b>")).toBeNull();
    expect(parseInline("[click](javascript:alert(1))")).toEqual([{ t: "text", v: "[click](javascript:alert(1))" }]);
    expect(parseInline("[site](https://example.com)")[0]).toMatchObject({ t: "link", href: "https://example.com" });
  });

  it("shows unfinished or unknown markers as typed", () => {
    expect(stripMarkup("**not closed")).toBe("**not closed");
    expect(stripMarkup("{purple|x}")).toBe("{purple|x}");
    expect(stripMarkup("{gold|open")).toBe("{gold|open");
  });

  it("never turns typed html into elements", () => {
    const nodes = parseInline("<script>alert(1)</script>");
    expect(nodes).toEqual([{ t: "text", v: "<script>alert(1)</script>" }]);
  });

  it("builds paragraphs and lists", () => {
    const blocks = parseBlocks("Intro\nsecond line\n\n- one\n- **two**\n\n1. first\n2. second");
    expect(blocks.map((b) => b.t)).toEqual(["p", "ul", "ol"]);
    expect(blocks[0]).toMatchObject({ t: "p" });
    expect(blocks[1]).toMatchObject({ t: "ul" });
    expect(blocks[1]?.t === "ul" && blocks[1].items.length).toBe(2);
    expect(stripMarkup("- one\n- two")).toBe("• one • two");
  });

  it("copes with very deep nesting without hanging", () => {
    const deep = "{gold|".repeat(40) + "x" + "}".repeat(40);
    expect(stripMarkup(deep).includes("x")).toBe(true);
  });
});
