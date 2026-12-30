import { describe, expect, it } from "vitest";

import { isPushServiceUrl } from "@/lib/push-url";

describe("isPushServiceUrl", () => {
  it("accepts the real phone push services", () => {
    expect(isPushServiceUrl("https://fcm.googleapis.com/fcm/send/abc")).toBe(true);
    expect(isPushServiceUrl("https://updates.push.services.mozilla.com/wpush/v2/abc")).toBe(true);
    expect(isPushServiceUrl("https://web.push.apple.com/abc")).toBe(true);
    expect(isPushServiceUrl("https://wns2-par02p.notify.windows.com/w/?token=abc")).toBe(true);
  });
  it("rejects anything else", () => {
    expect(isPushServiceUrl("http://fcm.googleapis.com/x")).toBe(false);
    expect(isPushServiceUrl("https://evil.example.com/x")).toBe(false);
    expect(isPushServiceUrl("https://fcm.googleapis.com.evil.example.com/x")).toBe(false);
    expect(isPushServiceUrl("https://evilgoogleapis.com/x")).toBe(false);
    expect(isPushServiceUrl("https://user@fcm.googleapis.com/x")).toBe(false);
    expect(isPushServiceUrl("https://fcm.googleapis.com:8443/x")).toBe(false);
    expect(isPushServiceUrl("https://127.0.0.1/x")).toBe(false);
    expect(isPushServiceUrl("not a url")).toBe(false);
  });
});