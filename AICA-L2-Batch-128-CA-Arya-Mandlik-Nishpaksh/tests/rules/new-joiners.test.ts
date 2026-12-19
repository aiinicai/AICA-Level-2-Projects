import { describe, expect, it } from "vitest";
import { declarationState, emailState, needsAttention, sourceLabel, type NewJoinerRow } from "@/lib/rules/new-joiners";

const base: NewJoinerRow = {
  user_id: "u", name: "Sneha (Performer)", email: "sneha@tenant.onmicrosoft.com", designation: null,
  source: "entra", joined_on: "2026-12-14", added_at: "2026-12-14T11:15:00Z",
  request_id: "r", request_kind: "new_joiner", sent_at: "2026-12-14T11:15:00Z", due_on: "2026-12-21",
  request_status: "pending", last_reminded_on: null, submitted_at: null,
  email_status: "sent", email_sent_at: "2026-12-14T11:16:00Z", email_error: null,
};
const today = "2026-12-15";

describe("new joiner tracker (R28)", () => {
  it("shows a pending request with a sent welcome email as waiting", () => {
    expect(declarationState(base, today).label).toBe("Waiting for declaration");
    expect(emailState(base).label).toBe("Sent");
    expect(needsAttention(base, today)).toBe(false);
  });
  it("flags a person with no declaration request", () => {
    const r = { ...base, request_id: null, request_kind: null, request_status: null, email_status: null };
    expect(declarationState(r, today).tone).toBe("red");
    expect(emailState(r).label).toBe("Not sent");
    expect(needsAttention(r, today)).toBe(true);
  });
  it("flags a failed welcome email and an overdue declaration", () => {
    expect(emailState({ ...base, email_status: "failed" }).tone).toBe("red");
    expect(declarationState({ ...base, due_on: "2026-12-10" }, today).label).toBe("Overdue");
  });
  it("shows a declared person as declared, even after the due date", () => {
    expect(declarationState({ ...base, request_status: "submitted", due_on: "2026-12-10" }, today).label).toBe("Declared");
  });
  it("explains demo addresses and annual-campaign requests", () => {
    expect(emailState({ ...base, email_status: "skipped" }).tone).toBe("neutral");
    expect(emailState({ ...base, request_kind: "annual", email_status: null }).label).toBe("Annual campaign email");
    expect(emailState({ ...base, email: "sneha.pawar@sahyadriledger.example", email_status: null }).tone).toBe("neutral");
    expect(emailState({ ...base, email_status: null }).label).toBe("No email found");
  });
  it("names the source", () => {
    expect(sourceLabel("entra")).toBe("Microsoft 365");
    expect(sourceLabel("demo")).toBe("Added in Nishpaksh");
  });
});
