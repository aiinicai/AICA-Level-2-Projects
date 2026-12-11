"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import type { Job } from "./JobProgress";

export function RecentJobs() {
  const [jobs, setJobs] = useState<Job[]>([]);
  const [error, setError] = useState("");

  useEffect(() => {
    let cancelled = false;
    let timer: ReturnType<typeof setTimeout> | undefined;

    async function refresh() {
      try {
        const current = await api<Job[]>("/jobs");
        if (cancelled) return;
        setJobs(current.slice(0, 8));
        setError("");
      } catch (requestError) {
        if (!cancelled) {
          setError(requestError instanceof Error ? requestError.message : "Unable to load jobs");
        }
      }
      if (!cancelled) timer = setTimeout(refresh, 5000);
    }

    refresh();
    return () => {
      cancelled = true;
      if (timer) clearTimeout(timer);
    };
  }, []);

  return (
    <section className="card">
      <h2>Recent jobs</h2>
      {error && <p className="notice notice--error" role="alert">Could not load jobs: {error}</p>}
      {!error && jobs.length === 0 && <p className="muted">No jobs yet.</p>}
      {jobs.length > 0 && (
        <table>
          <thead>
            <tr>
              <th>Work</th>
              <th>Status</th>
              <th>Progress</th>
              <th>Details</th>
            </tr>
          </thead>
          <tbody>
            {jobs.map((job) => (
              <tr key={job.id}>
                <td>{job.job_type.replace(/_/g, " ")}</td>
                <td>{job.status}</td>
                <td>{Math.max(0, Math.min(100, job.progress))}%</td>
                <td>{job.message || "—"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}
