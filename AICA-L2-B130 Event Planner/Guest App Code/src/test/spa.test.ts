import { describe, expect, it } from "vitest";

import { cleanFacilities, EMPTY_SPA, hasSpaContent, moveItem, telLink, whatsappLink } from "@/lib/spa";

describe("spa helpers", () => {
  it("treats an empty spa as having no content", () => {
    expect(hasSpaContent(EMPTY_SPA)).toBe(false);
    expect(hasSpaContent({ ...EMPTY_SPA, hours: "9 am to 7 pm" })).toBe(true);
    expect(hasSpaContent({ ...EMPTY_SPA, file_url: "https://example.com/a.pdf" })).toBe(true);
    expect(hasSpaContent({ ...EMPTY_SPA, hours: "   " })).toBe(false);
  });

  it("trims facilities and drops rows with no name", () => {
    const out = cleanFacilities([
      { name: "  Massage ", details: " 60 minutes ", price: " Rs 3,000 " },
      { name: "   ", details: "orphan", price: "" },
    ]);
    expect(out).toEqual([{ name: "Massage", details: "60 minutes", price: "Rs 3,000" }]);
  });

  it("makes call and WhatsApp links only from believable numbers", () => {
    expect(telLink("+91 98765 43210")).toBe("tel:+919876543210");
    expect(telLink("0484 2345678")).toBe("tel:04842345678");
    expect(telLink("12")).toBe("");
    expect(whatsappLink("+91 98765 43210")).toBe("https://wa.me/919876543210");
    expect(whatsappLink("98765")).toBe("");
    expect(whatsappLink("1234567890123456")).toBe("");
  });

  it("moves items without changing the original or running off the ends", () => {
    const list = ["a", "b", "c"];
    expect(moveItem(list, 1, -1)).toEqual(["b", "a", "c"]);
    expect(moveItem(list, 1, 1)).toEqual(["a", "c", "b"]);
    expect(moveItem(list, 0, -1)).toEqual(["a", "b", "c"]);
    expect(moveItem(list, 2, 1)).toEqual(["a", "b", "c"]);
    expect(list).toEqual(["a", "b", "c"]);
  });
});
