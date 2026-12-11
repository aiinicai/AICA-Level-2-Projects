"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { Shell } from "../components/Shell";
import { JobProgress } from "../components/JobProgress";
import type { Job } from "../components/JobProgress";

type Client = { id: string; name: string };
type Matter = { id: string; title: string; status: string; notice_type: string | null };

export default function GstPage() {
  const [clients, setClients] = useState<Client[]>([]);
  const [clientId, setClientId] = useState("");
  const [matters, setMatters] = useState<Matter[]>([]);
  const [title, setTitle] = useState("");
  const [referenceNo, setReferenceNo] = useState("");
  const [taxPeriod, setTaxPeriod] = useState("");
  const [selectedMatter, setSelectedMatter] = useState("");
  const [draftMd, setDraftMd] = useState("");
  const [jobId, setJobId] = useState("");
  const [error, setError] = useState("");
  const [role, setRole] = useState("");
  const selectedMatterRecord = matters.find((matter) => matter.id === selectedMatter);
  const canLockDraft = ["manager", "org_admin", "platform_admin"].includes(role);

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
    api<Matter[]>(`/gst/clients/${clientId}/matters`).then(setMatters).catch((requestError) =>
      setError(requestError instanceof Error ? requestError.message : "Could not load GST matters")
    );
  }, [clientId]);

  async function createMatter() {
    if (!clientId || !title.trim()) return;
    setError("");
    try {
      const matter = await api<{ id: string; title: string; status: string }>(`/gst/clients/${clientId}/matters`, {
        method: "POST",
        body: JSON.stringify({
          title: title.trim(),
          reference_no: referenceNo.trim() || null,
          tax_period: taxPeriod.trim() || null,
        }),
      });
      setTitle("");
      setSelectedMatter(matter.id);
      setMatters(await api<Matter[]>(`/gst/clients/${clientId}/matters`));
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Could not create GST matter");
    }
  }

  async function uploadNotice(file: File) {
    if (!selectedMatter) return;
    setError("");
    try {
      const fd = new FormData();
      fd.append("file", file);
      fd.append("kind", "gst_notice");
      const doc = await api<{ document_id: string }>(`/gst/matters/${selectedMatter}/upload`, {
        method: "POST",
        body: fd,
      });
      const job = await api<{ id: string }>(`/gst/matters/${selectedMatter}/ingest`, {
        method: "POST",
        body: JSON.stringify({ document_ids: [doc.document_id] }),
      });
      setJobId(job.id);
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Notice upload or ingestion failed");
    }
  }

  async function draftReply() {
    if (!selectedMatter) return;
    setError("");
    setDraftMd("");
    try {
      const job = await api<{ id: string }>(`/gst/matters/${selectedMatter}/draft-reply`, { method: "POST" });
      setJobId(job.id);
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Draft generation could not be started");
    }
  }

  async function loadDraft(job: Job) {
    if (job.status !== "completed") return;
    if (job.job_type === "gst_ingest") {
      try {
        setMatters(await api<Matter[]>(`/gst/clients/${clientId}/matters`));
      } catch (requestError) {
        setError(requestError instanceof Error ? requestError.message : "Could not refresh GST matters");
      }
      return;
    }
    if (job.job_type !== "gst_draft_reply") return;
    try {
      const draft = await api<{ body_markdown: string; disclaimer: string }>(
        `/gst/matters/${selectedMatter}/drafts/latest`
      );
      setDraftMd(`${draft.disclaimer}\n\n${draft.body_markdown}`);
      setMatters(await api<Matter[]>(`/gst/clients/${clientId}/matters`));
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Could not load the generated draft");
    }
  }

  async function lockDraft() {
    if (!selectedMatter) return;
    setError("");
    try {
      await api(`/gst/matters/${selectedMatter}/lock`, { method: "POST" });
      setMatters((current) =>
        current.map((matter) => matter.id === selectedMatter ? { ...matter, status: "locked" } : matter)
      );
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Draft locking failed");
    }
  }

  return (
    <Shell>
      <h1>GST Notice & Reply Drafter</h1>
      <div className="disclaimer">Generated replies are drafts, not legal advice. Review the notice, sources, and citations with a qualified professional before use.</div>
      <div className="card">
        <label>Client</label>
        <select value={clientId} onChange={(e) => {
          setClientId(e.target.value);
          setSelectedMatter("");
          setDraftMd("");
          setJobId("");
        }}>
          {clients.map((c) => (
            <option key={c.id} value={c.id}>
              {c.name}
            </option>
          ))}
        </select>
        <label htmlFor="matter-title">Matter title</label>
        <input id="matter-title" placeholder="e.g. GST notice response" value={title} onChange={(e) => setTitle(e.target.value)} />
        <label htmlFor="reference-no">Notice reference</label>
        <input id="reference-no" placeholder="Optional reference / DIN" value={referenceNo} onChange={(e) => setReferenceNo(e.target.value)} />
        <label htmlFor="tax-period">Tax period</label>
        <input id="tax-period" placeholder="e.g. 2025-26" value={taxPeriod} onChange={(e) => setTaxPeriod(e.target.value)} />
        <button type="button" onClick={createMatter}>
          Create matter
        </button>
        <label>Matter</label>
        <select value={selectedMatter} onChange={(e) => {
          setSelectedMatter(e.target.value);
          setDraftMd("");
          setJobId("");
        }}>
          <option value="">Select</option>
          {matters.map((m) => (
            <option key={m.id} value={m.id}>
              {m.title} ({m.status})
            </option>
          ))}
        </select>
        <label>Upload notice PDF</label>
        <input type="file" accept=".pdf" onChange={(e) => e.target.files?.[0] && uploadNotice(e.target.files[0])} />
        <button type="button" onClick={draftReply} disabled={!selectedMatter || selectedMatterRecord?.status === "locked"}>
          Generate draft reply
        </button>
        {error && <p className="notice notice--error" role="alert">{error}</p>}
      </div>
      {jobId && <JobProgress key={jobId} jobId={jobId} onComplete={loadDraft} />}
      {draftMd && (
        <div className="card">
          <h3>Draft reply · {selectedMatterRecord?.status || "review required"}</h3>
          <pre style={{ whiteSpace: "pre-wrap", fontSize: "0.85rem" }}>{draftMd}</pre>
          {canLockDraft && selectedMatterRecord?.status !== "locked" && (
            <button type="button" onClick={lockDraft}>Lock reviewed draft</button>
          )}
        </div>
      )}
    </Shell>
  );
}