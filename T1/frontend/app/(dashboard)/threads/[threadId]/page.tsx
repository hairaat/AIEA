"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";

import { useAuth } from "@/components/auth-provider";
import {
  fetchThreadDetail,
  generateDraft,
  sendDraft,
  updateDraft,
  type DraftResponse,
  type DraftTone,
  type ThreadDetail,
} from "@/lib/api";

const CATEGORY_COLORS: Record<string, string> = {
  INVOICE: "bg-purple-500/10 text-purple-200 border-purple-500/30",
  CUSTOMER_SUPPORT: "bg-emerald-500/10 text-emerald-200 border-emerald-500/30",
  LEAD: "bg-cyan-500/10 text-cyan-200 border-cyan-500/30",
  ADMIN: "bg-slate-500/10 text-slate-200 border-slate-500/30",
  PERSONAL: "bg-amber-500/10 text-amber-200 border-amber-500/30",
  UNCATEGORIZED: "bg-slate-800 text-slate-200 border-slate-700",
};

const IMPORTANT_BADGE = "border-rose-500/40 bg-rose-500/10 text-rose-200";

const DRAFT_TONES: DraftTone[] = ["professional", "friendly", "casual", "brief"];

type ThreadDetailPageProps = {
  params: { threadId: string };
};

export default function ThreadDetailPage({ params }: ThreadDetailPageProps): JSX.Element {
  const threadId = useMemo(() => decodeURIComponent(params.threadId), [params.threadId]);
  const { user, loading: authLoading } = useAuth();

  const [thread, setThread] = useState<ThreadDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [draft, setDraft] = useState<DraftResponse | null>(null);
  const [draftText, setDraftText] = useState("");
  const [draftTone, setDraftTone] = useState<DraftTone>("professional");
  const [draftLoading, setDraftLoading] = useState(false);
  const [draftError, setDraftError] = useState<string | null>(null);
  const [draftSuccess, setDraftSuccess] = useState<string | null>(null);

  useEffect(() => {
    if (!user) {
      setThread(null);
      setLoading(false);
      return;
    }

    let isMounted = true;
    setLoading(true);
    setError(null);

    fetchThreadDetail(threadId)
      .then((data) => {
        if (isMounted) {
          setThread(data);
        }
      })
      .catch((err) => {
        if (isMounted) {
          const message = err instanceof Error ? err.message : "Failed to load thread";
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
  }, [user, threadId]);

  const latestMessage = useMemo(() => {
    if (!thread || thread.messages.length === 0) {
      return null;
    }
    return thread.messages[thread.messages.length - 1];
  }, [thread]);

  const userAddress = useMemo(() => {
    if (!user) {
      return null;
    }
    return (user.gmail_email ?? user.email).toLowerCase();
  }, [user]);

  const handleGenerateDraft = async () => {
    if (!user || !latestMessage) return;

    setDraftLoading(true);
    setDraftError(null);
    setDraftSuccess(null);

    try {
      const newDraft = await generateDraft(latestMessage.id, draftTone);
      setDraft(newDraft);
      setDraftText(newDraft.draft_text);
    } catch (err) {
      const message = err instanceof Error ? err.message : "Failed to generate draft";
      setDraftError(message);
    } finally {
      setDraftLoading(false);
    }
  };

  const handleSaveDraft = async () => {
    if (!user || !draft) return;

    setDraftLoading(true);
    setDraftError(null);

    try {
      const updated = await updateDraft(draft.id, draftText);
      setDraft(updated);
      setDraftSuccess("Draft saved");
    } catch (err) {
      const message = err instanceof Error ? err.message : "Failed to save draft";
      setDraftError(message);
    } finally {
      setDraftLoading(false);
    }
  };

  const handleSendDraft = async () => {
    if (!user || !draft) return;

    setDraftLoading(true);
    setDraftError(null);
    setDraftSuccess(null);

    try {
      const response = await sendDraft(draft.id);
      setDraftSuccess(response.message ?? "Reply sent via Gmail.");
    } catch (err) {
      const message = err instanceof Error ? err.message : "Failed to send draft";
      setDraftError(message);
    } finally {
      setDraftLoading(false);
    }
  };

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
        Sign in to view this conversation.
      </div>
    );
  }

  if (loading) {
    return (
      <div className="rounded-md border border-slate-800 bg-slate-900/70 p-6 text-sm text-slate-300">
        Loading thread…
      </div>
    );
  }

  if (error || !thread) {
    return (
      <div className="rounded-md border border-red-500/40 bg-red-500/10 p-6 text-sm text-red-300">
        {error || "Thread not found"}
      </div>
    );
  }

  const categories = thread.categories.length > 0 ? thread.categories : ["UNCATEGORIZED"];
  const messageCountLabel = `${thread.messages.length} message${thread.messages.length === 1 ? "" : "s"}`;

  return (
    <section className="space-y-6">
      <header className="flex flex-wrap items-start justify-between gap-4">
        <div className="space-y-2">
          <h1 className="text-3xl font-semibold tracking-tight text-white">Thread conversation</h1>
          <p className="text-sm text-slate-400">{messageCountLabel}</p>
          <div className="flex flex-wrap gap-2">
            {categories.map((category) => {
              const colorClass = CATEGORY_COLORS[category] ?? CATEGORY_COLORS.UNCATEGORIZED;
              return (
                <span key={category} className={`rounded-full border px-3 py-1 text-xs font-medium ${colorClass}`}>
                  {category.replace(/_/g, " ")}
                </span>
              );
            })}
            {thread.has_important ? (
              <span className={`rounded-full border px-3 py-1 text-xs font-medium ${IMPORTANT_BADGE}`}>
                Important
              </span>
            ) : null}
          </div>
        </div>
        <Link
          href="/threads"
          className="rounded-md border border-slate-700 px-3 py-1 text-xs uppercase tracking-wide text-slate-200 transition hover:border-emerald-400 hover:text-white"
        >
          Back to threads
        </Link>
      </header>

      <div className="space-y-6">
        <div className="space-y-4 rounded-lg border border-slate-800 bg-slate-950/40 p-4 md:p-6">
          {thread.messages.map((message) => {
            const isOwn = userAddress ? message.from_address?.toLowerCase() === userAddress : false;
            const timestamp = new Date(message.received_at).toLocaleString();
            const badgeColor = message.ai_category
              ? CATEGORY_COLORS[message.ai_category] ?? CATEGORY_COLORS.UNCATEGORIZED
              : CATEGORY_COLORS.UNCATEGORIZED;

            return (
              <div key={message.id} className={`flex flex-col ${isOwn ? "items-end" : "items-start"}`}>
                <div
                  className={`w-full max-w-2xl rounded-lg border px-4 py-3 shadow-sm transition ${
                    isOwn
                      ? "border-emerald-500/40 bg-emerald-500/10"
                      : "border-slate-800 bg-slate-900/60"
                  }`}
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="text-xs uppercase tracking-wide text-slate-400">
                      <span className="font-medium text-slate-200">{message.subject || "(No subject)"}</span>
                    </div>
                    <span className="text-xs text-slate-400">{timestamp}</span>
                  </div>
                  <div className="mt-2 text-xs text-slate-400">
                    <span>From {message.from_address ?? "unknown"}</span>
                    {message.to_address ? <span className="ml-2">→ {message.to_address}</span> : null}
                  </div>
                  <div className="mt-3 text-sm text-slate-200">
                    {message.body_html ? (
                      <div
                        className="prose prose-sm prose-invert max-w-none"
                        dangerouslySetInnerHTML={{ __html: message.body_html }}
                      />
                    ) : (
                      <pre className="whitespace-pre-wrap break-words font-mono text-xs">
                        {message.body_text ?? message.snippet}
                      </pre>
                    )}
                  </div>
                  <div className="mt-3 flex flex-wrap items-center gap-2">
                    <span className={`rounded-full border px-2 py-1 text-xs font-medium ${badgeColor}`}>
                      {(message.ai_category ?? "UNCATEGORIZED").replace(/_/g, " ")}
                    </span>
                    {message.is_important ? (
                      <span className={`rounded-full border px-2 py-1 text-xs font-medium ${IMPORTANT_BADGE}`}>
                        Important
                      </span>
                    ) : null}
                  </div>
                </div>
              </div>
            );
          })}
        </div>

        <div className="space-y-4 rounded-lg border border-slate-800 bg-slate-900/70 p-6">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div>
              <p className="text-xs uppercase tracking-wide text-slate-400">Draft reply</p>
              {latestMessage ? (
                <p className="text-sm text-slate-300">
                  Draft a reply to the latest message received at {new Date(latestMessage.received_at).toLocaleString()}.
                </p>
              ) : null}
            </div>
            <div className="flex items-center gap-3">
              <label className="text-xs uppercase tracking-wide text-slate-400" htmlFor="draft-tone">
                Tone
              </label>
              <select
                id="draft-tone"
                value={draftTone}
                onChange={(event) => setDraftTone(event.target.value as DraftTone)}
                className="rounded-md border border-slate-700 bg-slate-950 px-2 py-1 text-sm text-slate-200 focus:border-emerald-500 focus:outline-none focus:ring-1 focus:ring-emerald-500"
                disabled={draftLoading}
              >
                {DRAFT_TONES.map((tone) => (
                  <option key={tone} value={tone}>
                    {tone.charAt(0).toUpperCase() + tone.slice(1)}
                  </option>
                ))}
              </select>
              <button
                type="button"
                onClick={handleGenerateDraft}
                disabled={draftLoading || !latestMessage}
                className="rounded-md bg-emerald-500 px-4 py-2 text-sm font-medium text-white transition hover:bg-emerald-400 disabled:bg-emerald-500/60"
              >
                {draftLoading ? "Working…" : draft ? "Regenerate" : "Generate"}
              </button>
            </div>
          </div>

          {draftError ? (
            <div className="rounded-md border border-red-500/40 bg-red-500/10 p-3 text-sm text-red-300">{draftError}</div>
          ) : null}

          {draftSuccess ? (
            <div className="rounded-md border border-emerald-500/40 bg-emerald-500/10 p-3 text-sm text-emerald-200">
              {draftSuccess}
            </div>
          ) : null}

          {draft ? (
            <div className="space-y-4">
              <textarea
                value={draftText}
                onChange={(event) => setDraftText(event.target.value)}
                className="h-48 w-full rounded-md border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100 focus:border-emerald-500 focus:outline-none focus:ring-1 focus:ring-emerald-500"
              />
              <div className="flex flex-wrap gap-2">
                <button
                  type="button"
                  onClick={handleSaveDraft}
                  disabled={draftLoading}
                  className="rounded-md bg-emerald-600 px-3 py-2 text-sm font-medium text-white transition hover:bg-emerald-500 disabled:bg-emerald-600/60"
                >
                  {draftLoading ? "Saving…" : "Save draft"}
                </button>
                <button
                  type="button"
                  onClick={handleSendDraft}
                  disabled={draftLoading}
                  className="rounded-md border border-emerald-500 px-3 py-2 text-sm font-medium text-emerald-200 transition hover:bg-emerald-500/10 disabled:border-emerald-500/60 disabled:text-emerald-200/60"
                >
                  {draftLoading ? "Sending…" : "Send reply"}
                </button>
              </div>
            </div>
          ) : null}
        </div>
      </div>
    </section>
  );
}
