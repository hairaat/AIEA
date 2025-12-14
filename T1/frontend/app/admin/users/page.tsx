"use client";

import { useEffect, useMemo, useState } from "react";

import { useAuth } from "@/components/auth-provider";
import { fetchAdminUsers, type AdminUserSummary } from "@/lib/api";

type AsyncState = "idle" | "loading" | "loaded" | "error";

type SortKey = "email" | "total_emails" | "important_emails" | "last_sync_at";

export default function AdminUsersPage(): JSX.Element {
  const { user, loading: authLoading } = useAuth();
  const [users, setUsers] = useState<AdminUserSummary[]>([]);
  const [status, setStatus] = useState<AsyncState>("idle");
  const [error, setError] = useState<string | null>(null);
  const [sortKey, setSortKey] = useState<SortKey>("total_emails");
  const [sortAsc, setSortAsc] = useState(false);

  const isAdmin = Boolean(user?.is_admin);

  useEffect(() => {
    if (!user || !isAdmin) {
      return;
    }

    let isMounted = true;
    setStatus("loading");
    setError(null);

    fetchAdminUsers()
      .then((response) => {
        if (!isMounted) return;
        setUsers(response.items);
        setStatus("loaded");
      })
      .catch((err) => {
        if (!isMounted) return;
        const message = err instanceof Error ? err.message : "Failed to load admin users.";
        setError(message);
        setStatus("error");
      });

    return () => {
      isMounted = false;
    };
  }, [user, isAdmin]);

  const sortedUsers = useMemo(() => {
    const copy = [...users];
    copy.sort((a, b) => {
      let cmp = 0;
      switch (sortKey) {
        case "email":
          cmp = a.email.localeCompare(b.email);
          break;
        case "total_emails":
          cmp = a.total_emails - b.total_emails;
          break;
        case "important_emails":
          cmp = a.important_emails - b.important_emails;
          break;
        case "last_sync_at": {
          const aDate = a.last_sync_at ? new Date(a.last_sync_at).getTime() : 0;
          const bDate = b.last_sync_at ? new Date(b.last_sync_at).getTime() : 0;
          cmp = aDate - bDate;
          break;
        }
        default:
          cmp = 0;
      }

      return sortAsc ? cmp : -cmp;
    });
    return copy;
  }, [users, sortKey, sortAsc]);

  const toggleSort = (key: SortKey) => {
    setSortKey((previous) => {
      if (previous === key) {
        setSortAsc((prev) => !prev);
        return previous;
      }
      setSortAsc(key === "email");
      return key;
    });
  };

  const formatSyncTime = (value: string | null) => {
    if (!value) return "Never";
    return new Date(value).toLocaleString();
  };

  const showLoading = status === "loading" || status === "idle";

  if (authLoading) {
    return (
      <section className="rounded-md border border-slate-800 bg-slate-900/70 p-6 text-sm text-slate-300">
        Loading users…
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

  return (
    <section className="space-y-6">
      <header className="space-y-1">
        <h1 className="text-3xl font-semibold tracking-tight text-white">Users Directory</h1>
        <p className="text-sm text-slate-300">High-level stats for each connected account.</p>
      </header>

      {error ? (
        <div className="rounded-md border border-rose-500/40 bg-rose-500/10 p-4 text-sm text-rose-200">{error}</div>
      ) : null}

      {showLoading ? (
        <p className="rounded-md border border-slate-800 bg-slate-900/60 p-4 text-sm text-slate-300">
          Loading accounts…
        </p>
      ) : sortedUsers.length === 0 ? (
        <p className="rounded-md border border-slate-800 bg-slate-900/60 p-4 text-sm text-slate-300">
          No users found.
        </p>
      ) : (
        <div className="overflow-x-auto">
          <table className="min-w-full divide-y divide-slate-800 text-sm">
            <thead className="bg-slate-900/60 text-xs uppercase tracking-wide text-slate-400">
              <tr>
                <th className="px-3 py-2 text-left">
                  <button
                    type="button"
                    onClick={() => toggleSort("email")}
                    className="flex items-center gap-1 hover:text-white"
                  >
                    Email
                    {sortKey === "email" ? (
                      <span>{sortAsc ? "▲" : "▼"}</span>
                    ) : null}
                  </button>
                </th>
                <th className="px-3 py-2 text-left">Gmail</th>
                <th className="px-3 py-2 text-left">
                  <button
                    type="button"
                    onClick={() => toggleSort("total_emails")}
                    className="flex items-center gap-1 hover:text-white"
                  >
                    Total emails
                    {sortKey === "total_emails" ? (
                      <span>{sortAsc ? "▲" : "▼"}</span>
                    ) : null}
                  </button>
                </th>
                <th className="px-3 py-2 text-left">
                  <button
                    type="button"
                    onClick={() => toggleSort("important_emails")}
                    className="flex items-center gap-1 hover:text-white"
                  >
                    Important
                    {sortKey === "important_emails" ? (
                      <span>{sortAsc ? "▲" : "▼"}</span>
                    ) : null}
                  </button>
                </th>
                <th className="px-3 py-2 text-left">
                  <button
                    type="button"
                    onClick={() => toggleSort("last_sync_at")}
                    className="flex items-center gap-1 hover:text-white"
                  >
                    Last sync
                    {sortKey === "last_sync_at" ? (
                      <span>{sortAsc ? "▲" : "▼"}</span>
                    ) : null}
                  </button>
                </th>
                <th className="px-3 py-2 text-left">Admin</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800 text-slate-200">
              {sortedUsers.map((item) => (
                <tr key={item.id} className="hover:bg-slate-900/50">
                  <td className="px-3 py-2 align-top">
                    <div className="font-medium text-white">{item.email}</div>
                  </td>
                  <td className="px-3 py-2 align-top text-xs text-slate-400">
                    {item.gmail_email ?? "Not connected"}
                  </td>
                  <td className="px-3 py-2 align-top text-sm">{item.total_emails}</td>
                  <td className="px-3 py-2 align-top text-sm">{item.important_emails}</td>
                  <td className="px-3 py-2 align-top text-xs text-slate-400">{formatSyncTime(item.last_sync_at)}</td>
                  <td className="px-3 py-2 align-top">
                    <span
                      className={`inline-flex items-center rounded-full px-2 py-0.5 text-xs font-semibold uppercase tracking-wide ${
                        item.is_admin
                          ? "bg-emerald-500/10 text-emerald-200"
                          : "bg-slate-800 text-slate-300"
                      }`}
                    >
                      {item.is_admin ? "Admin" : "Member"}
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
