import { describe, expect, it } from "vitest";

import { familyFileProblem, matchFamilyFile } from "@/lib/family-files";

const families = ["Abraham", "De Souza", "Thomas"];

describe("matchFamilyFile", () => {
  it("matches the planner's file names", () => {
    expect(matchFamilyFile("Abraham - Room confirmation.pdf", families)).toBe("Abraham");
    expect(matchFamilyFile("De Souza - Room confirmation.pdf", families)).toBe("De Souza");
  });
  it("ignores case, dashes and a trailing word family", () => {
    expect(matchFamilyFile("de-souza family.pdf", families)).toBe("De Souza");
    expect(matchFamilyFile("THOMAS.PDF", families)).toBe("Thomas");
  });
  it("gives no match for unknown or ambiguous names", () => {
    expect(matchFamilyFile("Nobody - Room confirmation.pdf", families)).toBeNull();
    expect(matchFamilyFile("A - x.pdf", ["A", "a"])).toBeNull();
  });
});

describe("familyFileProblem", () => {
  it("accepts a normal PDF and rejects other types and big files", () => {
    expect(familyFileProblem({ name: "a.pdf", type: "application/pdf", size: 1000 })).toBeNull();
    expect(familyFileProblem({ name: "a.exe", type: "application/x-msdownload", size: 10 })).not.toBeNull();
    expect(familyFileProblem({ name: "a.pdf", type: "application/pdf", size: 11 * 1024 * 1024 })).not.toBeNull();
  });
});