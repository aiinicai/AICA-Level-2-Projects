import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { RichText } from "@/components/app/RichText";
import { toggleList, wrapSelection } from "@/components/app/RichTextField";

const html = (text: string) => renderToStaticMarkup(<RichText text={text} />);

describe("RichText rendering", () => {
  it("draws bold, italic, colour, font and links", () => {
    const out = html("**Hi** *there* {gold|gold} {script|Fancy} [site](https://example.com)");
    expect(out).toContain("<strong>Hi</strong>");
    expect(out).toContain("<em>there</em>");
    expect(out).toContain("text-gold-ink");
    expect(out).toContain("rt-script");
    expect(out).toContain('href="https://example.com"');
    expect(out).toContain('rel="noreferrer noopener"');
  });

  it("escapes typed html and refuses unsafe links", () => {
    const out = html('<img src=x onerror=alert(1)> [x](javascript:alert(1))');
    expect(out).not.toContain("<img");
    expect(out).toContain("&lt;img");
    expect(out).not.toContain('href="javascript');
  });

  it("keeps verse numbers and wrapped lines of an old song", () => {
    const out = html("1. Amazing grace\nhow sweet the sound\n\n2. Twas grace\nthat taught");
    expect(out).toContain('<ol start="2"');
    expect(out.match(/<ol/g)?.length).toBe(2);
    expect(out).toContain("how sweet the sound");
    expect(out.match(/<br\/>/g)?.length).toBe(2);
  });

  it("keeps plain multi-line text as lines and paragraphs", () => {
    expect(html("One\nTwo\n\nThree")).toBe("<div class=\"space-y-2\"><p>One<br/>Two</p><p>Three</p></div>");
  });
});

describe("toolbar edits", () => {
  it("wraps a selection and selects the inside", () => {
    expect(wrapSelection("say hello now", 4, 9, "**", "**")).toEqual({ value: "say **hello** now", from: 6, to: 11 });
  });
  it("inserts a placeholder when nothing is selected", () => {
    expect(wrapSelection("", 0, 0, "{gold|", "}")).toEqual({ value: "{gold|text}", from: 6, to: 10 });
  });
  it("toggles bullets on and off across lines", () => {
    const on = toggleList("a\nb", 0, 3, false);
    expect(on.value).toBe("- a\n- b");
    expect(toggleList(on.value, 0, on.value.length, false).value).toBe("a\nb");
    expect(toggleList("a\nb", 0, 3, true).value).toBe("1. a\n2. b");
  });
});
