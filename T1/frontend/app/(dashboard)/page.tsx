"use client";

import { useState } from "react";

import { useAuth } from "@/components/auth-provider";

import EmailStatsSection from "./email-stats-section";
import GmailActionsSection from "./gmail-actions-section";

export default function DashboardPage() {
  const { user, loading } = useAuth();
  const [refreshKey, setRefreshKey] = useState(0);

  return (
    <section className="space-y-6">
      <div>
        <h2 className="text-2xl font-semibold tracking-tight">Operations Dashboard</h2>
        <p className="mt-2 max-w-2xl text-sm text-slate-300">
          Monitor inbox performance, automation workflows, and human escalations at a glance.
        </p>
      </div>

      <GmailActionsSection onSynced={() => setRefreshKey((value) => value + 1)} />

      {loading || !user ? (
        <div className="rounded-md border border-amber-500/40 bg-amber-500/10 p-6 text-sm text-amber-200">
          {loading ? "Loading account…" : "Sign in to view your inbox performance metrics."}
        </div>
      ) : (
        <EmailStatsSection refreshKey={refreshKey} />
      )}
    </section>
  );
}
