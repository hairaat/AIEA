"use client";

import { useEffect, useMemo, useState } from "react";

import { useAuth } from "@/components/auth-provider";
import {
  fetchSyncSchedule,
  updateSyncSchedule,
  type SyncSchedule,
} from "@/lib/api";

const FREQUENCY_OPTIONS = [5, 10, 15, 30, 60];

function formatTimestamp(value: string | null): string {
  if (!value) return "–";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) {
    return value;
  }
  return date.toLocaleString();
}

function formatRelative(value: string | null): string {
  if (!value) return "";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) {
    return "";
  }
  const diffMs = date.getTime() - Date.now();
  if (diffMs <= 0) {
    return "(queued)";
  }
  const minutes = Math.round(diffMs / 60000);
  if (minutes < 60) {
    return `(in ${minutes} min)`;
  }
  const hours = Math.floor(minutes / 60);
  const remainingMinutes = minutes % 60;
  if (remainingMinutes === 0) {
    return `(in ${hours} hr${hours === 1 ? "" : "s"})`;
  }
  return `(in ${hours} hr${hours === 1 ? "" : "s"} ${remainingMinutes} min)`;
}

export default function SyncSettingsSection(): JSX.Element {
  const { user, loading: authLoading } = useAuth();
  const isAuthenticated = Boolean(user);

  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);
  const [schedule, setSchedule] = useState<SyncSchedule | null>(null);
  const [enabled, setEnabled] = useState(false);
  const [frequency, setFrequency] = useState<number>(15);

  useEffect(() => {
    if (!isAuthenticated) {
      setLoading(false);
      return;
    }

    let isMounted = true;
    setLoading(true);
    setError(null);
    setSuccess(null);

    fetchSyncSchedule()
      .then((data) => {
        if (!isMounted) return;
        setSchedule(data);
        setEnabled(data.enabled);
        setFrequency(data.frequency_minutes);
      })
      .catch((err) => {
        if (!isMounted) return;
        const message = err instanceof Error ? err.message : "Failed to load sync settings";
        setError(message);
      })
      .finally(() => {
        if (!isMounted) return;
        setLoading(false);
      });

    return () => {
      isMounted = false;
    };
  }, [isAuthenticated]);

  const dirty = useMemo(() => {
    if (!schedule) {
      return enabled !== false || frequency !== 15;
    }
    return schedule.enabled !== enabled || schedule.frequency_minutes !== frequency;
  }, [schedule, enabled, frequency]);

  const handleToggle = () => {
    setEnabled((current) => !current);
    setSuccess(null);
  };

  const handleFrequencyChange = (event: React.ChangeEvent<HTMLSelectElement>) => {
    const value = Number(event.target.value);
    setFrequency(value);
    setSuccess(null);
  };

  const handleSave = async () => {
    if (!isAuthenticated || saving) return;
    setSaving(true);
    setError(null);
    setSuccess(null);

    try {
      const payload = enabled ? { enabled: true, frequency_minutes: frequency } : { enabled: false };
      const updated = await updateSyncSchedule(payload);
      setSchedule(updated);
      setEnabled(updated.enabled);
      setFrequency(updated.frequency_minutes);
      setSuccess("Autosync settings saved.");
    } catch (err) {
      const message = err instanceof Error ? err.message : "Failed to save autosync settings";
      setError(message);
    } finally {
      setSaving(false);
    }
  };

  const nextRunDisplay = useMemo(() => {
    if (!schedule || !schedule.next_run_at) {
      return "–";
    }
    return `${formatTimestamp(schedule.next_run_at)} ${formatRelative(schedule.next_run_at)}`.trim();
  }, [schedule]);

  return (
    <section className="rounded-xl border border-slate-800 bg-slate-900/70 p-6 shadow-xl shadow-slate-950/30">
      <header className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h3 className="text-lg font-semibold text-white">Sync Settings</h3>
          <p className="text-sm text-slate-300">Automatically pull Gmail updates without manual clicks.</p>
        </div>
      </header>

      {!isAuthenticated && !authLoading ? (
        <p className="mt-4 rounded-md border border-slate-700 bg-slate-900/60 px-3 py-2 text-xs text-slate-300">
          Sign in to configure background autosync.
        </p>
      ) : null}

      {isAuthenticated ? (
        <div className="mt-4 space-y-4">
          {error ? (
            <p className="rounded-md border border-red-500/40 bg-red-500/10 px-3 py-2 text-sm text-red-200">
              {error}
            </p>
          ) : null}
          {success ? (
            <p className="rounded-md border border-emerald-500/30 bg-emerald-500/10 px-3 py-2 text-sm text-emerald-200">
              {success}
            </p>
          ) : null}

          {loading ? (
            <p className="text-sm text-slate-300">Loading autosync settings…</p>
          ) : (
            <div className="space-y-4">
              <div className="flex items-center justify-between gap-4">
                <div>
                  <p className="text-sm font-medium text-white">Autosync enabled</p>
                  <p className="text-xs text-slate-400">
                    When enabled, the backend scheduler syncs based on your preferred interval.
                  </p>
                </div>
                <button
                  type="button"
                  onClick={handleToggle}
                  className={`inline-flex items-center rounded-full border px-3 py-1 text-xs font-semibold transition ${
                    enabled
                      ? "border-emerald-500/60 bg-emerald-500/20 text-emerald-100"
                      : "border-slate-600 bg-slate-800 text-slate-300"
                  }`}
                >
                  {enabled ? "Enabled" : "Disabled"}
                </button>
              </div>

              <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
                <label className="text-sm font-medium text-white" htmlFor="sync-frequency">
                  Sync interval
                </label>
                <select
                  id="sync-frequency"
                  value={frequency}
                  onChange={handleFrequencyChange}
                  disabled={!enabled}
                  className="rounded-md border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-white focus:border-emerald-500 focus:outline-none focus:ring-emerald-500 disabled:opacity-60"
                >
                  {FREQUENCY_OPTIONS.map((option) => (
                    <option key={option} value={option}>
                      Every {option} minute{option === 1 ? "" : "s"}
                    </option>
                  ))}
                </select>
              </div>

              <div className="grid gap-3 text-sm text-slate-200 sm:grid-cols-2">
                <div>
                  <p className="text-xs uppercase tracking-wide text-slate-400">Last scheduled</p>
                  <p>{formatTimestamp(schedule?.last_scheduled_at ?? null)}</p>
                </div>
                <div>
                  <p className="text-xs uppercase tracking-wide text-slate-400">Next run</p>
                  <p>{nextRunDisplay}</p>
                </div>
              </div>

              <div className="flex flex-wrap items-center justify-between gap-3 text-xs text-slate-400">
                <span>Allowed intervals: 5, 10, 15, 30, or 60 minutes.</span>
                <span>Locks prevent overlapping syncs per user.</span>
              </div>

              <button
                type="button"
                onClick={handleSave}
                disabled={!dirty || saving}
                className="inline-flex items-center justify-center rounded-md bg-emerald-500 px-4 py-2 text-sm font-semibold text-white transition hover:bg-emerald-400 disabled:cursor-not-allowed disabled:bg-emerald-500/60"
              >
                {saving ? "Saving…" : "Save settings"}
              </button>
            </div>
          )}
        </div>
      ) : null}
    </section>
  );
}
