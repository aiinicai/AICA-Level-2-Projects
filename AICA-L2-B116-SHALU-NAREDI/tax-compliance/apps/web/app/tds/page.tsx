"use client";

import { useEffect, useState } from "react";
import { api, downloadFile } from "@/lib/api";
import { Shell } from "../components/Shell";
import { JobProgress } from "../components/JobProgress";
import type { Job } from "../components/JobProgress";

type Client = { id: string; name: string };

export default function TdsPage() {
  const [clients, setClients] = useState<Client[]>([]);
  const [clientId, setClientId] = useState("");
  const [docIds, setDocIds] = useState<Record<string, string>>({});
  const [runId, setRunId] = useState("");
  const [jobId, setJobId] = useState("");
  const [error, setError] = useState("");
  const [summary, setSummary] = useState<Record<string, unknown> | null>(null);
  const [exceptions, setExceptions] = useState<{ category: string; description: string; severity: string }[]>([]);

  useEffect(() => {
    api<Client[]>("/clients").then((c) => {
      setClients(c);
      if (c[0]) setClientId(c[0].id);
    }).catch((requestError) => setError(requestError instanceof Error ? requestError.message : "Could not load clients"));
  }, []);

  async function upload(kind: string, file: File) {
    if (!clientId) return;
    setError("");
    try {
      const fd = new FormData();
      fd.append("file", file);
      const r = await api<{ document_id: string }>(`/tds/clients/${clientId}/upload/${kind}`, {
        method: "POST",
        body: fd,
      });
      setDocIds((prev) => ({ ...prev, [kind]: r.document_id }));
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "File upload failed");
    }
  }

  async function reconcile() {
    if (!clientId) return;
    setError("");
    setRunId("");
    setJobId("");
    setSummary(null);
    setExceptions([]);
    try {
      const job = await api<{ id: string; params: { run_id: string } }>(`/tds/clients/${clientId}/reconcile`, {
        method: "POST",
        body: JSON.stringify({
          assessment_year: "2024-25",
          document_ids: docIds,
        }),
      });
      const rid = job.params?.run_id;
      if (rid) {
        setRunId(rid);
        setJobId(job.id);
      }
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Reconciliation could not be started");
    }
  }

  async function loadRunResults(job: Job) {
    if (job.status !== "completed" || !runId) return;
    try {
      const [nextSummary, nextExceptions] = await Promise.all([
        api<Record<string, unknown>>(`/tds/runs/${runId}/summary`),
        api<{ category: string; description: string; severity: string }[]>(`/tds/runs/${runId}/exceptions`),
      ]);
      setSummary(nextSummary);
      setExceptions(nextExceptions);
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Could not load reconciliation results");
    }
  }

  async function exportRun() {
    if (!runId) return;
    setError("");
    try {
      await downloadFile(`/tds/runs/${runId}/export`, `tds-reconciliation-${runId}.xlsx`);
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Excel export failed");
    }
  }

  return (
    <Shell>
      <h1>26AS / AIS / TIS Reconciliation</h1>
      <div className="disclaimer">Reconciliation results depend on supplied files and configured rules; review exceptions with a qualified tax professional.</div>
      <div className="card">
        <label>Client</label>
        <select value={clientId} onChange={(e) => {
          setClientId(e.target.value);
          setDocIds({});
          setRunId("");
          setJobId("");
          setSummary(null);
          setExceptions([]);
        }}>
          {clients.map((c) => (
            <option key={c.id} value={c.id}>
              {c.name}
            </option>
          ))}
        </select>
        {(["ledger", "26as", "ais", "tis"] as const).map((kind) => (
          <div key={kind}>
            <label>{kind.toUpperCase()} file</label>
            <input type="file" accept=".csv,.xls,.xlsx,.json" onChange={(e) => e.target.files?.[0] && upload(kind, e.target.files[0])} />
            {docIds[kind] && <span className="muted"> Uploaded</span>}
          </div>
        ))}
        <p className="muted">Ledger and Form 26AS are required; AIS and TIS are optional.</p>
        <button type="button" onClick={reconcile} disabled={!docIds.ledger || !docIds["26as"]}>
          Run reconciliation
        </button>
        {error && <p className="notice notice--error" role="alert">{error}</p>}
      </div>
      {jobId && <JobProgress key={jobId} jobId={jobId} onComplete={loadRunResults} />}
      {summary && (
        <div className="card">
          <h3>Summary</h3>
          <pre style={{ overflowX: "auto", whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>{JSON.stringify(summary, null, 2)}</pre>
        </div>
      )}
      {(exceptions.length > 0 || (summary !== null && runId !== "")) && (
        <div className="card">
          <h3>Exceptions</h3>
          {exceptions.length === 0 ? (
            <p className="muted">No exceptions were reported for this run.</p>
          ) : (
            <table>
              <thead>
                <tr>
                  <th>Severity</th>
                  <th>Category</th>
                  <th>Description</th>
                </tr>
              </thead>
              <tbody>
                {exceptions.map((e, i) => (
                  <tr key={i}>
                    <td>{e.severity}</td>
                    <td>{e.category}</td>
                    <td>{e.description}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
          {runId && (
            <button type="button" onClick={exportRun}>
              Download workbook
            </button>
          )}
        </div>
      )}
    </Shell>
  );
}