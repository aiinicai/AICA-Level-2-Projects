"use client";

import { useEffect, useState } from "react";
import { api, downloadFile } from "@/lib/api";
import { Shell } from "../components/Shell";
import { JobProgress } from "../components/JobProgress";
import type { Job } from "../components/JobProgress";

type Client = { id: string; name: string };
type Dashboard = {
  total_msme_overdue: number;
  exposure_count: number;
  indicative_disallowance: number;
  vendor_count: number;
};

export default function MsmePage() {
  const [clients, setClients] = useState<Client[]>([]);
  const [clientId, setClientId] = useState("");
  const [dashboard, setDashboard] = useState<Dashboard | null>(null);
  const [batchId, setBatchId] = useState("");
  const [analysisId, setAnalysisId] = useState("");
  const [analysisReady, setAnalysisReady] = useState(false);
  const [jobMsg, setJobMsg] = useState("");
  const [jobId, setJobId] = useState("");
  const [error, setError] = useState("");
  const [role, setRole] = useState("");
  const [recipientEmail, setRecipientEmail] = useState("");
  const [reminder, setReminder] = useState<{
    subject: string;
    body: string;
    id: string;
    status: string;
  } | null>(null);

  const canApproveReminders = ["manager", "org_admin", "platform_admin"].includes(role);

  useEffect(() => {
    api<{ role: string }>("/auth/me")
      .then((user) => setRole(user.role))
      .catch((requestError) => setError(requestError instanceof Error ? requestError.message : "Could not load user role"));
    api<Client[]>("/clients").then((c) => {
      setClients(c);
      if (c[0]) setClientId(c[0].id);
    }).catch((requestError) => setError(requestError instanceof Error ? requestError.message : "Could not load clients"));
  }, []);

  useEffect(() => {
    if (!clientId) return;
    api<Dashboard>(`/msme/clients/${clientId}/dashboard`)
      .then(setDashboard)
      .catch((requestError) => {
        setDashboard(null);
        setError(requestError instanceof Error ? requestError.message : "Could not load MSME dashboard");
      });
  }, [clientId]);

  async function uploadPayables(file: File) {
    if (!clientId) return;
    setError("");
    try {
      const fd = new FormData();
      fd.append("file", file);
      const job = await api<{ id: string; params?: { batch_id?: string } }>(
        `/msme/clients/${clientId}/upload/payables`,
        { method: "POST", body: fd }
      );
      setJobId(job.id);
      setAnalysisId("");
      setAnalysisReady(false);
      setJobMsg(`Payables job ${job.id} queued`);
      if (job.params?.batch_id) setBatchId(job.params.batch_id);
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Payables upload failed");
    }
  }

  async function uploadUdyam(file: File) {
    if (!clientId) return;
    setError("");
    try {
      const fd = new FormData();
      fd.append("file", file);
      const job = await api<{ id: string }>(`/msme/clients/${clientId}/upload/udyam`, {
        method: "POST",
        body: fd,
      });
      setJobId(job.id);
      setJobMsg(`Udyam job ${job.id} queued`);
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Udyam upload failed");
    }
  }

  async function runAnalyze() {
    if (!clientId || !batchId) return;
    setError("");
    try {
      const job = await api<{ id: string; params: { analysis_id: string } }>(
        `/msme/clients/${clientId}/analyze?batch_id=${batchId}`,
        { method: "POST" }
      );
      setJobId(job.id);
      setAnalysisId(job.params?.analysis_id || "");
      setAnalysisReady(false);
      setJobMsg(`Analysis job ${job.id}`);
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Analysis could not be started");
    }
  }

  async function handleJobComplete(job: Job) {
    if (job.job_type !== "msme_analyze") return;
    const completed = job.status === "completed";
    setAnalysisReady(completed);
    if (completed && clientId) {
      try {
        setDashboard(await api<Dashboard>(`/msme/clients/${clientId}/dashboard`));
      } catch (requestError) {
        setError(requestError instanceof Error ? requestError.message : "Could not refresh MSME dashboard");
      }
    }
  }

  async function draftReminder() {
    if (!clientId || !analysisId) return;
    setError("");
    try {
      const r = await api<{ id: string; subject: string; body: string; status: string }>(
        `/msme/clients/${clientId}/reminders/draft?analysis_id=${analysisId}`,
        { method: "POST" }
      );
      setReminder(r);
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Reminder draft could not be generated");
    }
  }

  async function approveReminder() {
    if (!clientId || !reminder) return;
    setError("");
    try {
      const result = await api<{ status: string }>(`/msme/clients/${clientId}/reminders/approve`, {
        method: "POST",
        body: JSON.stringify({
          reminder_id: reminder.id,
          recipient_email: recipientEmail.trim() || null,
        }),
      });
      setReminder({ ...reminder, status: result.status });
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Reminder approval failed");
    }
  }

  async function sendReminder() {
    if (!clientId || !reminder) return;
    setError("");
    try {
      const result = await api<{ status: string }>(`/msme/clients/${clientId}/reminders/send`, {
        method: "POST",
        body: JSON.stringify({
          reminder_id: reminder.id,
          recipient_email: recipientEmail.trim() || null,
        }),
      });
      setReminder({ ...reminder, status: result.status });
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Reminder sending failed");
    }
  }

  async function exportAnalysis() {
    if (!clientId || !analysisId) return;
    setError("");
    try {
      await downloadFile(`/msme/clients/${clientId}/export/${analysisId}`, `msme-analysis-${analysisId}.xlsx`);
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Excel export failed");
    }
  }

  return (
    <Shell>
      <h1>MSME Section 43B(h) Tracker</h1>
      <div className="disclaimer">Exposure totals and indicative disallowance estimates are decision-support outputs; validate applicable rules with a qualified tax professional.</div>
      <div className="card">
        <label>Client</label>
        <select value={clientId} onChange={(e) => {
          setClientId(e.target.value);
          setBatchId("");
          setAnalysisId("");
          setAnalysisReady(false);
          setJobId("");
          setReminder(null);
        }}>
          {clients.map((c) => (
            <option key={c.id} value={c.id}>
              {c.name}
            </option>
          ))}
        </select>
        <label>Aged payables (CSV/XLSX)</label>
        <input type="file" accept=".csv,.xls,.xlsx" onChange={(e) => e.target.files?.[0] && uploadPayables(e.target.files[0])} />
        <label>Udyam certificate (PDF)</label>
        <input type="file" accept=".pdf" onChange={(e) => e.target.files?.[0] && uploadUdyam(e.target.files[0])} />
        <label>Batch ID</label>
        <input value={batchId} onChange={(e) => setBatchId(e.target.value)} placeholder="From upload job" />
        <button type="button" onClick={runAnalyze}>
          Run 43B(h) analysis
        </button>
        {analysisId && analysisReady && (
          <>
            <button type="button" onClick={draftReminder}>
              Generate reminder email draft
            </button>
            <button type="button" onClick={exportAnalysis}>
              Export Excel
            </button>
          </>
        )}
        {jobMsg && <p className="muted">{jobMsg}</p>}
        {error && <p className="notice notice--error" role="alert">{error}</p>}
      </div>
      {jobId && <JobProgress key={jobId} jobId={jobId} onComplete={handleJobComplete} />}
      {dashboard && (
        <div className="card">
          <h3>Dashboard</h3>
          <p>MSME vendors: {dashboard.vendor_count}</p>
          <p>Exposure lines: {dashboard.exposure_count}</p>
          <p>Total overdue: ₹{dashboard.total_msme_overdue.toLocaleString()}</p>
          <p>Indicative disallowance: ₹{dashboard.indicative_disallowance.toLocaleString()}</p>
        </div>
      )}
      {reminder && (
        <div className="card">
          <h3>Reminder · {reminder.status}</h3>
          <p>
            <strong>{reminder.subject}</strong>
          </p>
          <pre style={{ whiteSpace: "pre-wrap" }}>{reminder.body}</pre>
          {canApproveReminders && reminder.status !== "sent" && (
            <>
              <label htmlFor="reminder-recipient">Recipient email</label>
              <input
                id="reminder-recipient"
                type="email"
                value={recipientEmail}
                onChange={(e) => setRecipientEmail(e.target.value)}
                placeholder="vendor@example.com"
              />
              {reminder.status === "draft" && (
                <button type="button" onClick={approveReminder}>Approve reminder</button>
              )}
              {reminder.status === "approved" && (
                <button type="button" onClick={sendReminder}>Send approved reminder</button>
              )}
            </>
          )}
        </div>
      )}
    </Shell>
  );
}