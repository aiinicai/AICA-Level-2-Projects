"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { Shell } from "../components/Shell";

type AuditEvent = {
  id: string;
  action: string;
  entity_type: string;
  entity_id: string | null;
  detail: Record<string, unknown>;
  created_at: string | null;
};

export default function SettingsPage() {
  const [role, setRole] = useState("");
  const [events, setEvents] = useState<AuditEvent[]>([]);
  const [error, setError] = useState("");
  const canReviewAudit = ["manager", "org_admin", "platform_admin"].includes(role);

  useEffect(() => {
    async function load() {
      try {
        const user = await api<{ role: string }>("/auth/me");
        setRole(user.role);
        if (["manager", "org_admin", "platform_admin"].includes(user.role)) {
          setEvents(await api<AuditEvent[]>("/audit/events?limit=100"));
        }
      } catch (requestError) {
        setError(requestError instanceof Error ? requestError.message : "Could not load settings");
      }
    }

    load();
  }, []);

  return (
    <Shell>
      <h1>Settings</h1>
      {error && <p className="notice notice--error" role="alert">{error}</p>}
      <div className="disclaimer">Draft outputs require partner review before client use or filing.</div>
      <div className="card">
        <h3>Data retention</h3>
        <p className="muted">Configured default: 2,555 days (about seven years). Automatic purge and deletion workflows are not enabled.</p>
      </div>
      <div className="card">
        <h3>Email (SMTP)</h3>
        <p className="muted">Approved MSME reminders require SMTP configuration and explicit ALLOW_EXTERNAL_EMAIL=true.</p>
      </div>
      <div className="card">
        <h3>SSO</h3>
        <p className="muted">Optional OIDC single sign-on is available when an identity provider is configured. It only signs in active, existing users with a matching verified email; email and password sign-in remains available.</p>
      </div>
      {canReviewAudit && (
        <div className="card">
          <h3>Recent audit events</h3>
          {events.length === 0 ? (
            <p className="muted">No audit events are available.</p>
          ) : (
            <table>
              <thead>
                <tr>
                  <th>Time</th>
                  <th>Action</th>
                  <th>Record</th>
                  <th>Details</th>
                </tr>
              </thead>
              <tbody>
                {events.map((event) => (
                  <tr key={event.id}>
                    <td>{event.created_at ? new Date(event.created_at).toLocaleString() : "—"}</td>
                    <td>{event.action}</td>
                    <td>{event.entity_type}{event.entity_id ? ` · ${event.entity_id}` : ""}</td>
                    <td>{JSON.stringify(event.detail)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      )}
    </Shell>
  );
}