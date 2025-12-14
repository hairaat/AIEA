"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";

import { useAuth } from "@/components/auth-provider";
import { fetchThreads, type ThreadListItem } from "@/lib/api";

const CATEGORY_FILTERS = [
  { key: "all", label: "All" },
  { key: "invoice", label: "Invoices" },
  { key: "customer_support", label: "Customer Support" },
  { key: "lead", label: "Leads" },
  { key: "admin", label: "Admin" },
  { key: "personal", label: "Personal" },
] as const;

const CATEGORY_COLORS: Record<string, string> = {
  INVOICE: "bg-purple-500/10 text-purple-200 border-purple-500/30",
  CUSTOMER_SUPPORT: "bg-emerald-500/10 text-emerald-200 border-emerald-500/30",
  LEAD: "bg-cyan-500/10 text-cyan-200 border-cyan-500/30",
  ADMIN: "bg-slate-500/10 text-slate-200 border-slate-500/30",
  PERSONAL: "bg-amber-500/10 text-amber-200 border-amber-500/30",
};

const IMPORTANT_BADGE = "border-rose-500/40 bg-rose-500/10 text-rose-200";

export default function ThreadListPage(): JSX.Element {
  const { user, loading: authLoading } = useAuth();
  const [threads, setThreads] = useState<ThreadListItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [activeCategory, setActiveCategory] = useState<(typeof CATEGORY_FILTERS)[number]["key"]>("all");

  const normalizedCategory = useMemo(() => {
    if (activeCategory === "all") {
      return undefined;
    }
    return activeCategory;
  }, [activeCategory]);

  useEffect(() => {
    if (!user) {
      setThreads([]);
      setLoading(false);
      return;
    }

    let isMounted = true;
    setLoading(true);
    setError(null);

    fetchThreads(normalizedCategory)
      .then((items) => {
        if (isMounted) {
          setThreads(items);
        }
      })
      .catch((err) => {
        if (isMounted) {
          const message = err instanceof Error ? err.message : "Failed to load threads";
          setError(message);
        }
      })
      .finally(() => {
        if (isMounted) {
          setLoading(false);
        }
      });

    return () => {
      isMounted = false;
    };
  }, [user, normalizedCategory]);

  if (authLoading) {
    return (
      <div className="rounded-md border border-slate-800 bg-slate-900/70 p-6 text-sm text-slate-300">
        Loading…
      </div>
    );
  }

  if (!user) {
    return (
      <div className="rounded-md border border-amber-500/40 bg-amber-500/10 p-6 text-sm text-amber-200">
        Sign in to view conversation threads.
      </div>
    );
  }

  const categorySummary = CATEGORY_FILTERS.find((item) => item.key === activeCategory)?.label ?? "All";

  return (
    <section className="space-y-6">
      <header className="space-y-2">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="text-3xl font-semibold tracking-tight text-white">Conversation Threads</h1>
            <p className="mt-1 text-sm text-slate-300">
              View grouped conversations with the latest message context and quick drafting access.
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {CATEGORY_FILTERS.map((category) => {
            const isActive = category.key === activeCategory;
            return (
              <button
                key={category.key}
                type="button"
                onClick={() => setActiveCategory(category.key)}
                className={`rounded-full border px-3 py-1 text-xs font-medium uppercase tracking-wide transition ${
                  isActive
                    ? "border-emerald-500/60 bg-emerald-500/20 text-emerald-200"
                    : "border-slate-700 bg-slate-900/70 text-slate-300 hover:border-emerald-500/40 hover:text-emerald-100"
                }`}
              >
                {category.label}
              </button>
            );
          })}
        </div>
      </header>

      {error ? (
        <div className="rounded-md border border-red-500/40 bg-red-500/10 p-4 text-sm text-red-300">{error}</div>
      ) : null}

      {loading ? (
        <div className="rounded-md border border-slate-800 bg-slate-900/70 p-6 text-sm text-slate-300">
          Loading threads…
        </div>
      ) : threads.length === 0 ? (
        <div className="rounded-md border border-slate-800 bg-slate-900/70 p-6 text-sm text-slate-300">
          No threads found for {categorySummary.toLowerCase()} conversations.
        </div>
      ) : (
        <div className="space-y-3">
          {threads.map((thread) => {
            const latest = thread.latest_message;
            const receivedDate = new Date(latest.received_at);
            const formattedDate = receivedDate.toLocaleString();
            const threadCategories = thread.categories.length > 0 ? thread.categories : ["UNCATEGORIZED"];

            return (
              <Link
                key={thread.thread_id}
                href={`/threads/${encodeURIComponent(thread.thread_id)}`}
                className="block rounded-lg border border-slate-800 bg-slate-900/70 p-4 transition hover:border-emerald-500/40 hover:bg-slate-900"
              >
                <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
                  <div className="flex-1 min-w-0 space-y-2">
                    <div className="flex items-center gap-2 text-xs text-slate-400">
                      <span>{formattedDate}</span>
                      <span aria-hidden="true">•</span>
                      <span>{thread.message_count} messages</span>
                    </div>
                    <h2 className="truncate text-lg font-medium text-white">{latest.subject}</h2>
                    <p className="line-clamp-2 text-sm text-slate-300">{latest.snippet}</p>
                    <div className="flex flex-wrap gap-2 pt-1">
                      {threadCategories.map((category) => {
                        const colorClass = CATEGORY_COLORS[category] ?? "bg-slate-800 text-slate-200 border-slate-700";
                        return (
                          <span
                            key={category}
                            className={`rounded-full border px-2 py-1 text-xs font-medium ${colorClass}`}
                          >
                            {category.replace(/_/g, " ")}
                          </span>
                        );
                      })}
                      {thread.has_important ? (
                        <span className={`rounded-full border px-2 py-1 text-xs font-medium ${IMPORTANT_BADGE}`}>
                          Important
                        </span>
                      ) : null}
                    </div>
                  </div>
                </div>
              </Link>
            );
          })}
        </div>
      )}
    </section>
  );
}
