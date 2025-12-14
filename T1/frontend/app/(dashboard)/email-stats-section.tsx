"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";

import type { EmailStatsResponse } from "@/lib/api";
import { fetchEmailStats } from "@/lib/api";

const EMAIL_STAT_KEYS = ["invoice", "customer_support", "lead", "admin", "personal"] as const;

type EmailStatKey = (typeof EMAIL_STAT_KEYS)[number];

type DashboardCard = {
  key: EmailStatKey;
  title: string;
  description: string;
  format?: (value: number) => string;
};

const CARDS: DashboardCard[] = [
  {
    key: "invoice",
    title: "Invoices",
    description: "Billing and payment conversations",
    format: (value) => `${value} to reconcile`,
  },
  {
    key: "customer_support",
    title: "Support Queue",
    description: "Active customer support threads",
    format: (value) => `${value} open`,
  },
  {
    key: "lead",
    title: "Leads",
    description: "New business opportunities detected",
    format: (value) => `${value} prospects`,
  },
  {
    key: "admin",
    title: "Admin",
    description: "General operations and coordination",
    format: (value) => `${value} items`,
  },
  {
    key: "personal",
    title: "Personal",
    description: "Non-work conversations for awareness",
    format: (value) => `${value} flagged`,
  },
];

const DEFAULT_STATS: EmailStatsResponse = {
  invoice: 0,
  customer_support: 0,
  lead: 0,
  admin: 0,
  personal: 0,
  important: 0,
  total: 0,
};

type EmailStatsSectionProps = {
  refreshKey: number;
};

export default function EmailStatsSection({ refreshKey }: EmailStatsSectionProps): JSX.Element {
  const [stats, setStats] = useState<EmailStatsResponse>(DEFAULT_STATS);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let isMounted = true;

    const loadStats = async () => {
      try {
        const response = await fetchEmailStats();
        if (isMounted) {
          setStats(response);
          setError(null);
        }
      } catch (err) {
        if (isMounted) {
          console.error("Failed to load email stats", err);
          setStats(DEFAULT_STATS);
          setError("Unable to fetch stats for this account");
        }
      } finally {
        if (isMounted) {
          setIsLoading(false);
        }
      }
    };

    setIsLoading(true);
    void loadStats();

    return () => {
      isMounted = false;
    };
  }, [refreshKey]);

  const totalLabel = useMemo(() => {
    if (isLoading) return "Loading email stats…";
    return `${stats.total} total conversations tracked`;
  }, [isLoading, stats.total]);

  return (
    <div className="space-y-4">
      {error && !isLoading ? (
        <div className="rounded-md border border-amber-500/50 bg-amber-500/10 px-3 py-2 text-sm text-amber-300">
          {error}
        </div>
      ) : null}

      <div className="grid gap-6 sm:grid-cols-2 xl:grid-cols-5">
        {CARDS.map((card) => {
          const value = stats[card.key] ?? 0;
          const formattedValue = card.format ? card.format(value) : String(value);

          return (
            <Link
              key={card.key}
              href={`/emails/${card.key}`}
              className="block rounded-xl border border-slate-800 bg-slate-900/70 p-5 shadow-xl shadow-slate-950/30 transition hover:border-emerald-500/40 hover:bg-slate-900"
            >
              <article>
                <header className="flex items-center justify-between">
                  <h3 className="text-lg font-medium text-white">{card.title}</h3>
                  <span className="text-xs uppercase tracking-wide text-emerald-400/80">
                    {isLoading ? "…" : formattedValue}
                  </span>
                </header>
                <p className="mt-3 text-sm text-slate-300">
                  {isLoading ? "Loading email stats…" : card.description}
                </p>
              </article>
            </Link>
          );
        })}
      </div>

      <div className="flex flex-wrap items-center gap-4 text-sm text-slate-300">
        <span className="rounded-full border border-emerald-500/30 bg-emerald-500/10 px-3 py-1 text-xs font-medium uppercase tracking-wider text-emerald-200">
          {isLoading ? "Loading…" : `${stats.important} marked important`}
        </span>
        <p className="text-xs uppercase tracking-wide text-slate-400">{totalLabel}</p>
      </div>
    </div>
  );
}
