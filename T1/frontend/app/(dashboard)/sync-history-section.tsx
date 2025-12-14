"use client";

import { useEffect, useMemo, useState } from "react";

import {
  fetchIngestionRunDetail,
  fetchIngestionRuns,
  type IngestionRunDetail,
  type IngestionRunSummary,
} from "@/lib/api";

const STATUS_STYLES: Record<string, string> = {
  success: "border-emerald-500/40 bg-emerald-500/10 text-emerald-200",
  partial: "border-amber-500/40 bg-amber-500/10 text-amber-200",
  error: "border-red-500/40 bg-red-500/10 text-red-200",
};

const STATUS_LABELS: Record<string, string> = {
  success: "Success",
  partial: "Partial",
  error: "Error",
};

const MAX_RUNS = 20;

function formatDuration(durationMs: number | null): string {
  if (!durationMs || durationMs <= 0) {
    return "–";
  }

  if (durationMs < 1000) {
    return `${durationMs} ms`;
  }

  const seconds = durationMs / 1000;
  if (seconds < 60) {
    return `${seconds.toFixed(1)} s`;
  }

  const minutes = Math.floor(seconds / 60);
  const remainingSeconds = seconds % 60;
  return `${minutes}m ${remainingSeconds.toFixed(0)}s`;
}

function formatTimestamp(timestamp: string | null): string {
  if (!timestamp) {
    return "–";
  }
  const date = new Date(timestamp);
  if (Number.isNaN(date.getTime())) {
    return timestamp;
  }
  return date.toLocaleString();
}

type SyncHistorySectionProps = {
  refreshKey: number;
};

export default function SyncHistorySection({ refreshKey }: SyncHistorySectionProps): JSX.Element {
  const [runs, setRuns] = useState<IngestionRunSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [selectedRunId, setSelectedRunId] = useState<number | null>(null);
  const [selectedRun, setSelectedRun] = useState<IngestionRunDetail | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [detailError, setDetailError] = useState<string | null>(null);

  useEffect(() => {
    let isMounted = true;
    setLoading(true);
    setError(null);
    setSelectedRunId(null);
    setSelectedRun(null);
    setDetailError(null);

    fetchIngestionRuns(MAX_RUNS)
      .then((data) => {
        if (!isMounted) return;
        setRuns(data);
      })
      .catch((err) => {
        if (!isMounted) return;
        const message = err instanceof Error ? err.message : "Failed to load ingestion history";
        setError(message);
      })
      .finally(() => {
        if (!isMounted) return;
        setLoading(false);
      });

    return () => {
      isMounted = false;
    };
  }, [refreshKey]);

  useEffect(() => {
    if (!selectedRunId) {
      setSelectedRun(null);
      setDetailError(null);
      return;
    }

    let isMounted = true;
    setDetailLoading(true);
    setDetailError(null);

    fetchIngestionRunDetail(selectedRunId)
      .then((data) => {
        if (!isMounted) return;
        setSelectedRun(data);
      })
      .catch((err) => {
        if (!isMounted) return;
        const message = err instanceof Error ? err.message : "Failed to load run details";
        setDetailError(message);
      })
      .finally(() => {
        if (!isMounted) return;
        setDetailLoading(false);
      });

    return () => {
      isMounted = false;
    };
  }, [selectedRunId]);

  const content = useMemo(() => {
    if (loading) {
      return (
        <div className="rounded-md border border-slate-800 bg-slate-900/70 p-6 text-sm text-slate-300">
          Loading sync history…
        </div>
      );
    }

    if (error) {
      return (
        <div className="rounded-md border border-red-500/40 bg-red-500/10 p-4 text-sm text-red-200">
          {error}
        </div>
      );
    }

    if (runs.length === 0) {
      return (
        <div className="rounded-md border border-slate-800 bg-slate-900/70 p-6 text-sm text-slate-300">
          No sync runs yet. Trigger a Gmail sync to populate history.
        </div>
      );
    }

    return (
      <div className="space-y-3">
        {runs.map((run) => {
          const statusKey = run.status.toLowerCase();
          const statusStyle = STATUS_STYLES[statusKey] ?? STATUS_STYLES.success;
          const statusLabel = STATUS_LABELS[statusKey] ?? run.status;
          const isActive = selectedRunId === run.id;

          return (
            <button
              key={run.id}
              type="button"
              onClick={() => setSelectedRunId((current) => (current === run.id ? null : run.id))}
              className={`w-full rounded-lg border border-slate-800 bg-slate-900/70 px-4 py-3 text-left transition hover:border-emerald-500/40 hover:bg-slate-900 ${
                isActive ? "border-emerald-500/60 bg-slate-900" : ""
              }`}
            >
              <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
                <div>
                  <p className="font-medium text-white">{formatTimestamp(run.started_at)}</p>
                  <p className="text-xs text-slate-400">
                    {run.ingested_count} ingested · {run.important_count} important · {formatDuration(run.duration_ms)}
                  </p>
                </div>
                <div className="flex items-center gap-3">
                  {run.correlation_id ? (
                    <span className="hidden text-xs text-slate-500 sm:inline">CID: {run.correlation_id}</span>
                  ) : null}
                  <span className="inline-flex items-center rounded-full border border-slate-600 px-3 py-1 text-xs font-semibold uppercase tracking-wide text-slate-200">
                    {run.run_source === "autosync" ? "Autosync" : "Manual"}
                  </span>
                  <span className={`inline-flex items-center rounded-full border px-3 py-1 text-xs font-semibold uppercase tracking-wide ${statusStyle}`}>
                    {statusLabel}
                  </span>
                </div>
              </div>
            </button>
          );
        })}
      </div>
    );
  }, [loading, error, runs, selectedRunId]);

  return (
    <section className="space-y-4">
      <header className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h3 className="text-lg font-semibold text-white">Sync History</h3>
          <p className="text-sm text-slate-300">
            Review the latest Gmail ingestion runs and spot partial or failed syncs quickly.
          </p>
        </div>
        <span className="text-xs uppercase tracking-wide text-slate-400">
          Showing up to {MAX_RUNS} recent runs
        </span>
      </header>

      {content}

      {selectedRunId ? (
        <div className="rounded-lg border border-slate-800 bg-slate-900/80 p-5">
          <header className="flex items-center justify-between gap-3">
            <h4 className="text-sm font-semibold text-white">Run details</h4>
            <button
              type="button"
              onClick={() => setSelectedRunId(null)}
              className="text-xs font-medium text-slate-400 transition hover:text-white"
            >
              Close
            </button>
          </header>

          {detailLoading ? (
            <p className="mt-4 text-sm text-slate-300">Loading run details…</p>
          ) : detailError ? (
            <p className="mt-4 rounded-md border border-red-500/40 bg-red-500/10 px-3 py-2 text-sm text-red-200">
              {detailError}
            </p>
          ) : selectedRun ? (
            <dl className="mt-4 grid gap-3 text-sm text-slate-200 sm:grid-cols-2">
              <div>
                <dt className="text-xs uppercase tracking-wide text-slate-400">Started</dt>
                <dd>{formatTimestamp(selectedRun.started_at)}</dd>
              </div>
              <div>
                <dt className="text-xs uppercase tracking-wide text-slate-400">Finished</dt>
                <dd>{formatTimestamp(selectedRun.finished_at)}</dd>
              </div>
              <div>
                <dt className="text-xs uppercase tracking-wide text-slate-400">Status</dt>
                <dd>{STATUS_LABELS[selectedRun.status.toLowerCase()] ?? selectedRun.status}</dd>
              </div>
              <div>
                <dt className="text-xs uppercase tracking-wide text-slate-400">Duration</dt>
                <dd>{formatDuration(selectedRun.duration_ms)}</dd>
              </div>
              <div>
                <dt className="text-xs uppercase tracking-wide text-slate-400">Messages ingested</dt>
                <dd>{selectedRun.ingested_count}</dd>
              </div>
              <div>
                <dt className="text-xs uppercase tracking-wide text-slate-400">Important detected</dt>
                <dd>{selectedRun.important_count}</dd>
              </div>
              <div>
                <dt className="text-xs uppercase tracking-wide text-slate-400">Drafts created</dt>
                <dd>{selectedRun.draft_count_created}</dd>
              </div>
              <div>
                <dt className="text-xs uppercase tracking-wide text-slate-400">Correlation ID</dt>
                <dd>{selectedRun.correlation_id ?? "–"}</dd>
              </div>
              <div>
                <dt className="text-xs uppercase tracking-wide text-slate-400">Run source</dt>
                <dd className="capitalize">{selectedRun.run_source}</dd>
              </div>
              <div>
                <dt className="text-xs uppercase tracking-wide text-slate-400">Schedule ID</dt>
                <dd>{selectedRun.schedule_id ?? "–"}</dd>
              </div>
              {selectedRun.error_message ? (
                <div className="sm:col-span-2">
                  <dt className="text-xs uppercase tracking-wide text-slate-400">Error message</dt>
                  <dd className="mt-1 rounded-md border border-red-500/40 bg-red-500/10 px-3 py-2 text-sm text-red-200">
                    {selectedRun.error_message}
                  </dd>
                </div>
              ) : null}
            </dl>
          ) : null}
        </div>
      ) : null}
    </section>
  );
}
