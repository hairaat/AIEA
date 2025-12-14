"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";

import { useAuth } from "@/components/auth-provider";
import {
  fetchAdminIngestionRuns,
  fetchAdminUsers,
  type AdminIngestionRun,
  type AdminUsersResponse,
} from "@/lib/api";

const RUN_LIMIT = 25;

type DashboardState = {
  users: AdminUsersResponse | null;
  runs: AdminIngestionRun[];
};

type AsyncState = "idle" | "loading" | "loaded" | "error";

export default function AdminDashboardPage(): JSX.Element {
  const { user, loading: authLoading } = useAuth();
  const [state, setState] = useState<DashboardState>({ users: null, runs: [] });
  const [status, setStatus] = useState<AsyncState>("idle");
  const [error, setError] = useState<string | null>(null);

  const isAdmin = Boolean(user?.is_admin);

  useEffect(() => {
    if (!user || !isAdmin) {
      return;
    }

    let isMounted = true;
    setStatus("loading");
    setError(null);

    Promise.all([fetchAdminUsers(), fetchAdminIngestionRuns(RUN_LIMIT, 0)])
      .then(([usersResponse, runsResponse]) => {
        if (!isMounted) return;
        setState({ users: usersResponse, runs: runsResponse.items });
        setStatus("loaded");
      })
      .catch((err) => {
        if (!isMounted) return;
        const message = err instanceof Error ? err.message : "Failed to load admin dashboard.";
        setError(message);
        setStatus("error");
      });

    return () => {
      isMounted = false;
    };
  }, [user, isAdmin]);

  const totalUsers = state.users?.total ?? 0;
  const totalEmails = useMemo(() => {
    if (!state.users) return 0;
    return state.users.items.reduce((sum, item) => sum + item.total_emails, 0);
  }, [state.users]);

  const recentErrors = useMemo(() => {
    if (state.runs.length === 0) return 0;
    return state.runs.filter((run) => run.status !== "success").length;
  }, [state.runs]);

  const latestRun = state.runs.length > 0 ? state.runs[0] : null;

  const renderStatusBadge = (run: AdminIngestionRun) => {
    const base = "inline-flex items-center rounded-full px-2 py-0.5 text-xs font-semibold uppercase tracking-wide";
    if (run.status === "success") {
      return <span className={`${base} bg-emerald-500/10 text-emerald-200`}>Success</span>;
    }
    if (run.status === "partial") {
      return <span className={`${base} bg-amber-500/10 text-amber-200`}>Partial</span>;
    }
    return <span className={`${base} bg-rose-500/10 text-rose-200`}>Error</span>;
  };

  if (authLoading) {
    return (
      <section className="rounded-md border border-slate-800 bg-slate-900/70 p-6 text-sm text-slate-300">
        Loading admin dashboard…
      </section>
    );
  }

  if (!user) {
    return (
      <section className="rounded-md border border-amber-500/40 bg-amber-500/10 p-6 text-sm text-amber-200">
        Sign in to access admin tooling.
      </section>
    );
  }

  if (!isAdmin) {
    return (
      <section className="rounded-md border border-rose-500/40 bg-rose-500/10 p-6 text-sm text-rose-200">
        You do not have admin permissions.
      </section>
    );
  }

  const showLoading = status === "loading" || status === "idle";

  return (
    <section className="space-y-6">
      <header className="flex flex-wrap items-start justify-between gap-4">
        <div className="space-y-1">
          <h1 className="text-3xl font-semibold tracking-tight text-white">Admin Dashboard</h1>
          <p className="text-sm text-slate-300">
            Overview of user activity, ingestion health, and recent system signals.
          </p>
        </div>
        <div className="flex items-center gap-3 text-xs uppercase tracking-wide text-slate-400">
          <span>Admin access granted</span>
          <span className="rounded-full border border-emerald-500/40 bg-emerald-500/10 px-2 py-1 text-emerald-200">
            {user.email}
          </span>
        </div>
      </header>

      {error ? (
        <div className="rounded-md border border-rose-500/40 bg-rose-500/10 p-4 text-sm text-rose-200">{error}</div>
      ) : null}

      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
        <article className="rounded-xl border border-slate-800 bg-slate-900/70 p-4 shadow-sm shadow-slate-950/40">
          <p className="text-xs uppercase tracking-wide text-slate-400">Total users</p>
          <p className="mt-2 text-3xl font-semibold text-white">{showLoading ? "…" : totalUsers}</p>
          <p className="mt-1 text-xs text-slate-400">Active accounts with workspace access</p>
        </article>

        <article className="rounded-xl border border-slate-800 bg-slate-900/70 p-4 shadow-sm shadow-slate-950/40">
          <p className="text-xs uppercase tracking-wide text-slate-400">Total emails tracked</p>
          <p className="mt-2 text-3xl font-semibold text-white">{showLoading ? "…" : totalEmails}</p>
          <p className="mt-1 text-xs text-slate-400">Across all customer inboxes</p>
        </article>

        <article className="rounded-xl border border-slate-800 bg-slate-900/70 p-4 shadow-sm shadow-slate-950/40">
          <p className="text-xs uppercase tracking-wide text-slate-400">Recent ingestion alerts</p>
          <p className={`mt-2 text-3xl font-semibold ${recentErrors > 0 ? "text-rose-200" : "text-emerald-200"}`}>
            {showLoading ? "…" : recentErrors}
          </p>
          <p className="mt-1 text-xs text-slate-400">Runs with partial or error status in latest batch</p>
        </article>

        <article className="rounded-xl border border-slate-800 bg-slate-900/70 p-4 shadow-sm shadow-slate-950/40">
          <p className="text-xs uppercase tracking-wide text-slate-400">Latest ingestion run</p>
          <p className="mt-2 text-lg font-medium text-white">
            {showLoading
              ? "Loading…"
              : latestRun
              ? `${latestRun.user_email}`
              : "No runs recorded"}
          </p>
          <p className="mt-1 text-xs text-slate-400">
            {showLoading
              ? ""
              : latestRun
              ? `Started ${latestRun.started_at ? new Date(latestRun.started_at).toLocaleString() : "unknown"}`
              : "Automations will appear here"}
          </p>
        </article>
      </div>

      <section className="space-y-3 rounded-xl border border-slate-800 bg-slate-950/40 p-6 shadow-sm shadow-slate-950/40">
        <header className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h2 className="text-xl font-semibold text-white">Latest ingestion runs</h2>
            <p className="text-sm text-slate-300">
              Recent sync attempts across manuals and autosync schedules.
            </p>
          </div>
          <Link
            href="/admin/users"
            className="rounded-md border border-emerald-500/40 px-3 py-1 text-xs uppercase tracking-wide text-emerald-200 transition hover:border-emerald-400 hover:text-white"
          >
            View users
          </Link>
        </header>

        {showLoading ? (
          <p className="rounded-md border border-slate-800 bg-slate-900/60 p-4 text-sm text-slate-300">
            Loading ingestion history…
          </p>
        ) : state.runs.length === 0 ? (
          <p className="rounded-md border border-slate-800 bg-slate-900/60 p-4 text-sm text-slate-300">
            No ingestion runs recorded yet.
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-800 text-sm">
              <thead className="bg-slate-900/60 text-xs uppercase tracking-wide text-slate-400">
                <tr>
                  <th className="px-3 py-2 text-left">Started</th>
                  <th className="px-3 py-2 text-left">User</th>
                  <th className="px-3 py-2 text-left">Source</th>
                  <th className="px-3 py-2 text-left">Status</th>
                  <th className="px-3 py-2 text-right">Ingested</th>
                  <th className="px-3 py-2 text-right">Important</th>
                  <th className="px-3 py-2 text-right">Drafts</th>
                  <th className="px-3 py-2 text-left">Duration</th>
                  <th className="px-3 py-2 text-left">Correlation</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800 text-slate-200">
                {state.runs.map((run) => {
                  const durationLabel = run.duration_ms ? `${run.duration_ms} ms` : "—";
                  const started = run.started_at ? new Date(run.started_at).toLocaleString() : "Unknown";

                  return (
                    <tr key={run.id} className="hover:bg-slate-900/50">
                      <td className="px-3 py-2 align-top text-xs text-slate-400">{started}</td>
                      <td className="px-3 py-2 align-top">
                        <div className="font-medium text-white">{run.user_email}</div>
                        {run.error_message ? (
                          <p className="mt-1 text-xs text-rose-300">{run.error_message}</p>
                        ) : null}
                      </td>
                      <td className="px-3 py-2 align-top text-xs uppercase tracking-wide text-slate-400">
                        {run.run_source}
                      </td>
                      <td className="px-3 py-2 align-top">{renderStatusBadge(run)}</td>
                      <td className="px-3 py-2 align-top text-right">{run.ingested_count}</td>
                      <td className="px-3 py-2 align-top text-right">{run.important_count}</td>
                      <td className="px-3 py-2 align-top text-right">{run.draft_count_created}</td>
                      <td className="px-3 py-2 align-top text-xs text-slate-400">{durationLabel}</td>
                      <td className="px-3 py-2 align-top text-xs text-slate-400">
                        {run.correlation_id ?? "—"}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </section>
  );
}
