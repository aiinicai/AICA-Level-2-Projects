import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { Navigate } from "react-router-dom";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { Button, Input, Label, Select, toast } from "@/components/ui";
import { PageHead } from "@/components/PageHead";

type UserRow = { username: string; role: string; active: boolean };

const BUSINESS_KEYS = [
  "Business Name",
  "Bill Title",
  "Phone",
  "Email",
  "GSTIN",
  "PAN",
  "SAC Code",
  "Address",
  "Footer",
  "Dining Tables",
] as const;

const TAX_KEYS = ["CGST %", "SGST %", "Quick Discount %"] as const;

const NUMBERING_KEYS = [
  "Invoice Prefix",
  "Receipt Prefix",
  "Refund Prefix",
  "Invoice Start No",
] as const;

const SHARE_KEYS = ["Public Base URL", "Drive Folder ID"] as const;

const PRINTER_KEYS = ["Thermal Printer IP", "Thermal Printer Port", "Thermal Width"] as const;

const REPORT_FREQ_OPTIONS = ["Off", "Daily", "Weekly", "Monthly"] as const;

function Field({
  label,
  value,
  onChange,
  placeholder,
}: {
  label: string;
  value: string;
  onChange: (v: string) => void;
  placeholder?: string;
}) {
  return (
    <div className="settings-field">
      <Label>{label}</Label>
      <Input value={value} onChange={(e) => onChange(e.target.value)} placeholder={placeholder} />
    </div>
  );
}

function Section({
  title,
  hint,
  children,
}: {
  title: string;
  hint?: string;
  children: React.ReactNode;
}) {
  return (
    <section className="settings-card">
      <header className="settings-card-head">
        <h2>{title}</h2>
        {hint ? <p>{hint}</p> : null}
      </header>
      <div className="settings-card-body">{children}</div>
    </section>
  );
}

export function SettingsPage() {
  const { isAdmin } = useAuth();
  const qc = useQueryClient();
  const settingsQ = useQuery({
    queryKey: ["settings"],
    queryFn: () => api<Record<string, string>>("/settings"),
  });
  const usersQ = useQuery({
    queryKey: ["users"],
    queryFn: () => api<UserRow[]>("/admin/users"),
    enabled: isAdmin,
  });
  const [form, setForm] = useState<Record<string, string>>({});
  const [userForm, setUserForm] = useState({ username: "", password: "", role: "admin" });

  useEffect(() => {
    if (settingsQ.data) setForm(settingsQ.data);
  }, [settingsQ.data]);

  if (!isAdmin) return <Navigate to="/kot" replace />;

  const set = (k: string, v: string) => setForm((prev) => ({ ...prev, [k]: v }));

  const save = useMutation({
    mutationFn: () => api("/settings", { method: "PUT", body: form }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["settings"] });
      toast("Settings saved");
    },
    onError: (e: Error) => toast(e.message, "err"),
  });

  return (
    <div className="page-shell settings-page">
      <PageHead
        kicker="Administration"
        title="Settings"
        sub="Business profile, tax, numbering, dining tables, and staff login."
        actions={
          <Button size="lg" onClick={() => save.mutate()} disabled={save.isPending}>
            {save.isPending ? "Saving…" : "Save all"}
          </Button>
        }
      />

      <div className="settings-grid">
        <Section title="Business" hint="Shown on bills and WhatsApp captions">
          <div className="settings-fields">
            {BUSINESS_KEYS.map((k) => (
              <Field key={k} label={k} value={form[k] || ""} onChange={(v) => set(k, v)} />
            ))}
          </div>
        </Section>

        <Section title="Tax & discounts">
          <div className="settings-fields settings-fields-3">
            {TAX_KEYS.map((k) => (
              <Field key={k} label={k} value={form[k] || ""} onChange={(v) => set(k, v)} />
            ))}
          </div>
        </Section>

        <Section title="Bill numbering">
          <div className="settings-fields settings-fields-2">
            {NUMBERING_KEYS.map((k) => (
              <Field key={k} label={k} value={form[k] || ""} onChange={(v) => set(k, v)} />
            ))}
          </div>
        </Section>

        <Section
          title="Sharing"
          hint="Public Base URL is used in WhatsApp PDF links (LAN IP or live domain)."
        >
          <div className="settings-fields">
            {SHARE_KEYS.map((k) => (
              <Field
                key={k}
                label={k}
                value={form[k] || ""}
                onChange={(v) => set(k, v)}
                placeholder={k === "Public Base URL" ? "http://192.168.x.x:5173" : undefined}
              />
            ))}
          </div>
        </Section>

        <Section title="Thermal printer">
          <div className="settings-fields settings-fields-3">
            {PRINTER_KEYS.map((k) => (
              <Field key={k} label={k} value={form[k] || ""} onChange={(v) => set(k, v)} />
            ))}
          </div>
        </Section>

        <Section
          title="Email reports"
          hint="Excel of invoices (net of discount) and receipts is mailed on the schedule below. SMTP must be set in .env."
        >
          <div className="settings-fields settings-fields-2">
            <div className="settings-field">
              <Label>Report Frequency</Label>
              <Select
                value={form["Report Frequency"] || "Daily"}
                onChange={(e) => set("Report Frequency", e.target.value)}
              >
                {REPORT_FREQ_OPTIONS.map((o) => (
                  <option key={o} value={o}>
                    {o}
                  </option>
                ))}
              </Select>
            </div>
            <Field
              label="Report Email"
              value={form["Report Email"] || ""}
              onChange={(v) => set("Report Email", v)}
              placeholder={form["Email"] || "uses Business Email if blank"}
            />
          </div>
          <div className="flex flex-wrap gap-2 pt-3">
            <Button
              variant="secondary"
              onClick={async () => {
                try {
                  await api("/admin/send-report-now", { method: "POST", body: {} });
                  toast("Report emailed");
                } catch (e) {
                  toast(e instanceof Error ? e.message : "Send failed", "err");
                }
              }}
            >
              Send report now
            </Button>
          </div>
        </Section>

        <Section title="Staff login" hint="Only Admin is active for now.">
          <div className="settings-users">
            {(usersQ.data || []).map((u) => (
              <div key={u.username} className="settings-user-row">
                <div>
                  <div className="settings-user-name">{u.username}</div>
                  <div className="settings-user-meta">
                    {u.role}
                    {u.active ? " · Active" : " · Off"}
                  </div>
                </div>
                <span className={`settings-pill ${u.active ? "ok" : ""}`}>
                  {u.active ? "Active" : "Off"}
                </span>
              </div>
            ))}
          </div>

          <div className="settings-user-form">
            <Input
              placeholder="Username"
              value={userForm.username}
              onChange={(e) => setUserForm({ ...userForm, username: e.target.value })}
            />
            <Input
              type="password"
              placeholder="Password"
              value={userForm.password}
              onChange={(e) => setUserForm({ ...userForm, password: e.target.value })}
            />
            <Select
              value={userForm.role}
              onChange={(e) => setUserForm({ ...userForm, role: e.target.value })}
            >
              <option value="admin">admin — full access</option>
              <option value="staff">staff</option>
              <option value="cashier">cashier</option>
              <option value="kot">kot</option>
            </Select>
            <Button
              onClick={async () => {
                try {
                  await api("/admin/users", { body: userForm });
                  toast("User saved");
                  qc.invalidateQueries({ queryKey: ["users"] });
                  setUserForm({ username: "", password: "", role: "admin" });
                } catch (e) {
                  toast(e instanceof Error ? e.message : "Failed", "err");
                }
              }}
            >
              Add / update
            </Button>
          </div>
        </Section>
      </div>
    </div>
  );
}
