"use client";

import { useEffect, useRef, useState } from "react";
import { api } from "@/lib/api";

export type Job = {
  id: string;
  job_type: string;
  status: "pending" | "running" | "completed" | "failed";
  progress: number;
  message: string | null;
  result: Record<string, unknown>;
  created_at: string;
};

function errorText(error: unknown): string {
  return error instanceof Error ? error.message : "Unexpected error";
}

export function JobProgress({
  jobId,
  onComplete,
}: {
  jobId: string;
  onComplete?: (job: Job) => void;
}) {
  const [job, setJob] = useState<Job | null>(null);
  const [error, setError] = useState("");
  const onCompleteRef = useRef(onComplete);

  useEffect(() => {
    onCompleteRef.current = onComplete;
  }, [onComplete]);

  useEffect(() => {
    let cancelled = false;
    let timer: ReturnType<typeof setTimeout> | undefined;

    async function refresh() {
      try {
        const current = await api<Job>(`/jobs/${jobId}`);
        if (cancelled) return;
        setJob(current);
        setError("");
        if (current.status === "completed" || current.status === "failed") {
          onCompleteRef.current?.(current);
          return;
        }
      } catch (requestError) {
        if (cancelled) return;
        setError(`Unable to refresh job status: ${errorText(requestError)}`);
      }

      if (!cancelled) timer = setTimeout(refresh, 2500);
    }

    refresh();
    return () => {
      cancelled = true;
      if (timer) clearTimeout(timer);
    };
  }, [jobId]);

  return (
    <section className="card" aria-live="polite" aria-label="Job progress">
      <h3>Processing status</h3>
      {error && <p className="notice notice--error" role="alert">{error}</p>}
      {!job && !error && <p className="muted">Checking job status…</p>}
      {job && (
        <>
          <div className="job-meta">
            <strong>{job.job_type.replace(/_/g, " ")}</strong>
            <span>Status: {job.status}</span>
            <span>{Math.max(0, Math.min(100, job.progress))}%</span>
          </div>
          <div
            className="job-progress"
            role="progressbar"
            aria-label="Job completion"
            aria-valuemin={0}
            aria-valuemax={100}
            aria-valuenow={Math.max(0, Math.min(100, job.progress))}
          >
            <span style={{ width: `${Math.max(0, Math.min(100, job.progress))}%` }} />
          </div>
          <p className={job.status === "failed" ? "notice notice--error" : "muted"}>
            {job.message || (job.status === "failed" ? "Processing failed." : "Waiting for worker…")}
          </p>
        </>
      )}
    </section>
  );
}
