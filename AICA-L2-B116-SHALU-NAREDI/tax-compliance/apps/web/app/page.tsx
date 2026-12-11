"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { api, getToken } from "@/lib/api";
import { Shell } from "./components/Shell";
import { RecentJobs } from "./components/RecentJobs";

export default function HomePage() {
  const router = useRouter();
  const [user, setUser] = useState<{ full_name: string; email: string } | null>(null);
  const [alerts, setAlerts] = useState<Record<string, number> | null>(null);
  const [alertsError, setAlertsError] = useState("");

  useEffect(() => {
    if (!getToken()) {
      router.replace("/login");
      return;
    }
    api<{ full_name: string; email: string }>("/auth/me")
      .then(setUser)
      .catch(() => router.replace("/login"));
    api<Record<string, number>>("/dashboard/alerts")
      .then(setAlerts)
      .catch((error) => setAlertsError(error instanceof Error ? error.message : "Could not load dashboard alerts"));
  }, [router]);

  return (
    <Shell>
      <div className="disclaimer">
        All outputs are drafts for professional review only—not legal or tax advice.
      </div>
      <h1>Dashboard</h1>
      {user && (
        <p className="muted">
          Signed in as {user.full_name} ({user.email})
        </p>
      )}
      {alerts && (
        <div className="card">
          <h3>Alerts</h3>
          <ul className="muted">
            <li>MSME exposure lines: {alerts.msme_exposure_lines}</li>
            <li>GST drafts ready: {alerts.gst_draft_ready}</li>
            <li>TDS exceptions (latest run): {alerts.tds_recon_exceptions_latest_run}</li>
            <li>Pending jobs: {alerts.pending_jobs}</li>
          </ul>
        </div>
      )}
      {alertsError && <p className="notice notice--error" role="alert">Could not load dashboard alerts: {alertsError}</p>}
      <RecentJobs />
      <div className="dashboard-grid">
        <div className="card">
          <h3>MSME Tracker</h3>
          <p className="muted">Section 43B(h) aged payables & Udyam matching</p>
        </div>
        <div className="card">
          <h3>GST RAG</h3>
          <p className="muted">Notice analysis & draft replies</p>
        </div>
        <div className="card">
          <h3>TDS Recon</h3>
          <p className="muted">26AS / AIS / TIS reconciliation</p>
        </div>
      </div>
    </Shell>
  );
}