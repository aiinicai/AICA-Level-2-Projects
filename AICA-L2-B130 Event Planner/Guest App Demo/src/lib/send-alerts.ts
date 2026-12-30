import { toast } from "sonner";

import { sendPushBatch } from "./push.functions";
import { stripMarkup } from "./richtext";

/**
 * Sends a just-posted announcement to every subscribed phone, a batch at a time, and tells the organiser how it went.
 * It never throws: by now the announcement itself is saved, so a failed alert must not look like a failed post.
 */
export async function sendAnnouncementAlerts(announcement: { title: string; body: string; audience: string }): Promise<void> {
  const audience = announcement.audience === "transport" ? "transport" : "everyone";
  const tag = `msg-${Date.now()}`;
  let sent = 0;
  let failed = 0;
  let total = 0;
  try {
    for (let batch = 0; batch < 200; batch += 1) {
      const result = await sendPushBatch({
        data: { title: stripMarkup(announcement.title), body: stripMarkup(announcement.body), audience, batch, tag },
      });
      sent += result.sent;
      failed += result.failed;
      total = result.total;
      if (result.done) break;
    }
    if (total === 0) {
      toast.success("Posted. No phones have alerts turned on yet, so nobody was alerted.");
    } else {
      const missed = failed > 0 ? `, and ${failed} could not be reached` : "";
      toast.success(`Posted. Alert sent to ${sent} ${sent === 1 ? "phone" : "phones"}${missed}.`);
    }
  } catch (error) {
    const reason = error instanceof Error ? error.message : "";
    toast.error(`Posted, but the phone alert was not sent. ${reason}`);
  }
}