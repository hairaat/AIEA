"use client";

import { useState } from "react";

import { useAuth } from "@/components/auth-provider";
import {
  getGoogleAuthUrl,
  triggerGmailSync,
  type GmailSyncError,
  type GmailSyncSuccessResponse,
} from "@/lib/api";

type GmailActionsSectionProps = {
  onSynced: () => void;
};

export default function GmailActionsSection({ onSynced }: GmailActionsSectionProps): JSX.Element {
  const { user, loading } = useAuth();
  const isAuthenticated = Boolean(user);
  const [authLoading, setAuthLoading] = useState(false);
  const [syncLoading, setSyncLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [errorDetails, setErrorDetails] = useState<string | null>(null);
  const [successMessage, setSuccessMessage] = useState<string | null>(null);

  const handleConnect = async () => {
    if (!isAuthenticated) return;
    setError(null);
    setErrorDetails(null);
    setSuccessMessage(null);
    setAuthLoading(true);

    try {
      const url = await getGoogleAuthUrl("dashboard");
      window.location.href = url;
    } catch (err) {
      const message = err instanceof Error ? err.message : "Failed to start Google OAuth";
      setError(message);
    } finally {
      setAuthLoading(false);
    }
  };

  const handleSync = async () => {
    if (!isAuthenticated) return;
    setError(null);
    setErrorDetails(null);
    setSuccessMessage(null);
    setSyncLoading(true);

    try {
      const result = (await triggerGmailSync()) as GmailSyncSuccessResponse;
      const ingestedCount = result.ingested ?? 0;
      const importantSuffix =
        typeof result.classified === "number" ? ` (${result.classified} classified)` : "";
      setSuccessMessage(`Synced ${ingestedCount} messages from Gmail${importantSuffix}.`);
      onSynced();
    } catch (err) {
      const errorMessage = () => {
        if (!(err instanceof Error)) {
          return "Failed to sync Gmail inbox.";
        }

        const syncError = err as GmailSyncError;

        switch (syncError.code) {
          case "gmail_not_linked":
            return "Gmail is not connected. Use ‘Connect Gmail’ above first.";
          case "gmail_reauth_required":
            return "Your Gmail connection expired. Please reconnect Gmail.";
          case "gmail_rate_limited":
            return "Gmail rate limit reached. Wait a bit and try again.";
          case "gmail_transient_error":
            return "Temporary Gmail issue. Please retry in a minute.";
          case "gmail_unknown_error":
            return "Unexpected Gmail error. Please try again.";
          case "server_error":
            return "Server error while syncing Gmail. Please retry.";
          default:
            return syncError.message || "Failed to sync Gmail inbox.";
        }
      };

      setError(errorMessage());

      if (err instanceof Error && (err as GmailSyncError).correlationId) {
        setErrorDetails(`Correlation ID: ${(err as GmailSyncError).correlationId}`);
      }
    } finally {
      setSyncLoading(false);
    }
  };

  return (
    <section className="rounded-xl border border-slate-800 bg-slate-900/70 p-6 shadow-xl shadow-slate-950/30">
      <header className="flex items-center justify-between gap-4">
        <div>
          <h3 className="text-lg font-semibold text-white">Gmail Actions</h3>
          <p className="mt-1 text-sm text-slate-300">
            Connect your Gmail account and sync recent inbox activity into the dashboard.
          </p>
        </div>
        <span
          className={`rounded-full px-3 py-1 text-xs font-medium uppercase tracking-wide ${
            user?.gmail_email
              ? "bg-emerald-500/10 text-emerald-300"
              : "bg-amber-500/10 text-amber-200"
          }`}
        >
          {user?.gmail_email ? `Connected as ${user.gmail_email}` : "Gmail not connected"}
        </span>
      </header>

      <div className="mt-6 flex flex-wrap gap-3">
        <button
          type="button"
          onClick={handleConnect}
          disabled={authLoading || !isAuthenticated}
          className="inline-flex items-center justify-center rounded-md border border-emerald-500/40 bg-emerald-500/10 px-4 py-2 text-sm font-medium text-emerald-200 transition hover:border-emerald-400 hover:text-white disabled:cursor-not-allowed disabled:border-emerald-500/20 disabled:text-emerald-200/70"
        >
          {authLoading ? "Redirecting..." : "Connect Gmail"}
        </button>

        <button
          type="button"
          onClick={handleSync}
          disabled={syncLoading || !isAuthenticated}
          className="inline-flex items-center justify-center rounded-md bg-emerald-500 px-4 py-2 text-sm font-medium text-white transition hover:bg-emerald-400 disabled:cursor-not-allowed disabled:bg-emerald-500/60"
        >
          {syncLoading ? "Syncing..." : "Sync Inbox"}
        </button>
      </div>

      {!isAuthenticated && !loading ? (
        <p className="mt-4 rounded-md border border-slate-700 bg-slate-900/60 px-3 py-2 text-xs text-slate-300">
          Sign in to connect Gmail and run a sync.
        </p>
      ) : null}

      {error ? (
        <div>
          <p className="mt-4 rounded-md border border-red-500/40 bg-red-500/10 px-3 py-2 text-sm text-red-300">
            {error}
          </p>
          {errorDetails ? (
            <p className="mt-2 rounded-md border border-red-500/40 bg-red-500/10 px-3 py-2 text-xs text-red-300">
              {errorDetails}
            </p>
          ) : null}
        </div>
      ) : null}

      {successMessage ? (
        <p className="mt-4 rounded-md border border-emerald-500/30 bg-emerald-500/10 px-3 py-2 text-sm text-emerald-200">
          {successMessage}
        </p>
      ) : null}

      <p className="mt-4 text-xs text-slate-400">
        OAuth redirects will open a Google consent screen. After approval, you will return here with the
        connection saved. Sync requests pull the 20 most recent Gmail messages.
      </p>
    </section>
  );
}
