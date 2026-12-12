import { describe, expect, it, vi } from "vitest";
import { processSubscriberUpdate } from "@/lib/server/subscriber-update.server";

function dependencies() {
  return {
    webhookKey: "test-only-key",
    loadSubscriberPage: vi.fn(async (_from: number, _to: number) => [{ email: "student@example.com" }]),
    signAttachment: vi.fn(async (_path: string, _expiresIn: number) => "https://files.example.com/signed.pdf"),
    request: vi.fn<typeof fetch>(async () => new Response(null, { status: 200 })),
  };
}

describe("Subscriber updates through n8n", () => {
  it("sends the exact payload and plain text through the shared-key webhook", async () => {
    const deps = dependencies();
    await expect(processSubscriberUpdate({ subject: "News", message: "Hello <student>\nNew class", attachmentPath: "admin/notes.pdf", attachmentName: "notes.pdf" }, deps)).resolves.toEqual({ success: true, total: 1 });
    const call = deps.request.mock.calls[0];
    if (!call) throw new Error("Expected the n8n call");
    expect(call[0]).toBe("https://jaspreetai.app.n8n.cloud/webhook/gyan-gurucull-send-update");
    expect(call[1]?.method).toBe("POST");
    expect(call[1]?.redirect).toBe("manual");
    expect(new Headers(call[1]?.headers).get("X-GG-Key")).toBe("test-only-key");
    expect(JSON.parse(String(call[1]?.body))).toEqual({ subject: "News", message: "Hello <student>\nNew class", recipients: ["student@example.com"], attachment_url: "https://files.example.com/signed.pdf", attachment_name: "notes.pdf" });
  });

  it("signs an attachment for two hours, exceeding the one-hour minimum", async () => {
    const deps = dependencies();
    await processSubscriberUpdate({ subject: "News", message: "Hello", attachmentPath: "admin/notes.pdf", attachmentName: "notes.pdf" }, deps);
    expect(deps.signAttachment).toHaveBeenCalledWith("admin/notes.pdf", 7200);
  });

  it("sends empty attachment fields when no file was uploaded", async () => {
    const deps = dependencies();
    await processSubscriberUpdate({ subject: "News", message: "Hello" }, deps);
    const call = deps.request.mock.calls[0];
    if (!call) throw new Error("Expected the n8n call");
    expect(JSON.parse(String(call[1]?.body))).toMatchObject({ attachment_url: "", attachment_name: "" });
    expect(deps.signAttachment).not.toHaveBeenCalled();
  });

  it("includes subscribers beyond the first thousand", async () => {
    const deps = dependencies();
    deps.loadSubscriberPage.mockResolvedValueOnce(Array.from({ length: 1000 }, (_, index) => ({ email: `student${index}@example.com` }))).mockResolvedValueOnce([{ email: "last@example.com" }]);
    await expect(processSubscriberUpdate({ subject: "News", message: "Hello" }, deps)).resolves.toEqual({ success: true, total: 1001 });
    expect(deps.loadSubscriberPage).toHaveBeenNthCalledWith(2, 1000, 1999);
    const call = deps.request.mock.calls[0];
    if (!call) throw new Error("Expected the n8n call");
    const body = JSON.parse(String(call[1]?.body));
    expect(body.recipients).toHaveLength(1001);
    expect(body.recipients[1000]).toBe("last@example.com");
  });

  it.each([[403, "Forbidden"], [503, "Service unavailable\nPlease retry"]] as const)("returns and logs the exact n8n status %s and response", async (status, responseText) => {
    const deps = dependencies();
    const log = vi.spyOn(console, "error").mockImplementation(() => undefined);
    try {
      deps.request.mockResolvedValue(new Response(responseText, { status }));
      await expect(processSubscriberUpdate({ subject: "News", message: "Hello" }, deps)).resolves.toEqual({ success: false, error: `n8n said ${status}: ${responseText}`, status, responseText });
      expect(log).toHaveBeenCalledWith(`n8n said ${status}: ${responseText}`);
    } finally { log.mockRestore(); }
  });

  it("reports network failure without exposing provider details", async () => {
    const deps = dependencies();
    deps.request.mockRejectedValue(new Error("private provider details"));
    const log = vi.spyOn(console, "error").mockImplementation(() => undefined);
    try {
      await expect(processSubscriberUpdate({ subject: "News", message: "Hello" }, deps)).resolves.toEqual({ success: false, error: "Update could not be sent to n8n. No HTTP response was received; please try again.", status: null, responseText: "" });
      expect(log).toHaveBeenCalledWith("Update could not be sent to n8n. No HTTP response was received; please try again.");
    } finally { log.mockRestore(); }
  });

  it("redacts an echoed shared secret from the returned response and logs", async () => {
    const deps = dependencies();
    const log = vi.spyOn(console, "error").mockImplementation(() => undefined);
    try {
      deps.request.mockResolvedValue(new Response("Invalid key: test-only-key", { status: 403 }));
      await expect(processSubscriberUpdate({ subject: "News", message: "Hello" }, deps)).resolves.toEqual({ success: false, error: "n8n said 403: Invalid key: [REDACTED]", status: 403, responseText: "Invalid key: [REDACTED]" });
      expect(log).toHaveBeenCalledWith("n8n said 403: Invalid key: [REDACTED]");
    } finally { log.mockRestore(); }
  });

  it("does not call n8n without the shared key", async () => {
    const deps = dependencies();
    await expect(processSubscriberUpdate({ subject: "News", message: "Hello" }, { ...deps, webhookKey: undefined })).rejects.toThrow("n8n key is not configured");
    expect(deps.request).not.toHaveBeenCalled();
  });
});