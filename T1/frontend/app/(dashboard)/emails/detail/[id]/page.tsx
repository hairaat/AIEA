"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { useAuth } from "@/components/auth-provider";
import {
  fetchEmailDetail,
  generateDraft,
  updateDraft,
  sendDraft,
  type EmailDetail,
  type DraftResponse,
} from "@/lib/api";

const CATEGORY_COLORS: Record<string, string> = {
  action_required: "bg-red-500/10 text-red-200 border-red-500/30",
  awaiting_reply: "bg-amber-500/10 text-amber-200 border-amber-500/30",
  auto_handled: "bg-emerald-500/10 text-emerald-200 border-emerald-500/30",
  triage: "bg-slate-500/10 text-slate-200 border-slate-500/30",
};

type EmailDetailPageProps = {
  params: { id: string };
};

export default function EmailDetailPage({ params }: EmailDetailPageProps): JSX.Element {
  const { user, loading: authLoading } = useAuth();
  const [email, setEmail] = useState<EmailDetail | null>(null);
  const [draft, setDraft] = useState<DraftResponse | null>(null);
  const [draftText, setDraftText] = useState("");
  const [loading, setLoading] = useState(true);
  const [draftLoading, setDraftLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [draftError, setDraftError] = useState<string | null>(null);
  const [draftSuccess, setDraftSuccess] = useState<string | null>(null);

  const emailId = parseInt(params.id, 10);

  useEffect(() => {
    if (!emailId) {
      setLoading(false);
      setError("Invalid email identifier");
      return;
    }

    if (!user) {
      setLoading(false);
      setEmail(null);
      return;
    }

    let isMounted = true;
    setLoading(true);
    setError(null);
    setDraftError(null);
    setDraftSuccess(null);

    fetchEmailDetail(emailId)
      .then((data) => {
        if (isMounted) {
          setEmail(data);
        }
      })
      .catch((err) => {
        if (isMounted) {
          const message = err instanceof Error ? err.message : "Failed to load email";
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
  }, [user, emailId]);

  const handleGenerateDraft = async () => {
    if (!user) return;

    setDraftLoading(true);
    setDraftError(null);
    setDraftSuccess(null);

    try {
      const newDraft = await generateDraft(emailId);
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
      setDraftError(null);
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
        Sign in to view email details.
      </div>
    );
  }

  if (loading) {
    return (
      <div className="rounded-md border border-slate-800 bg-slate-900/70 p-6 text-sm text-slate-300">
        Loading email…
      </div>
    );
  }

  if (error || !email) {
    return (
      <div className="rounded-md border border-red-500/40 bg-red-500/10 p-6 text-sm text-red-300">
        {error || "Email not found"}
      </div>
    );
  }

  const categoryColor = CATEGORY_COLORS[email.ai_category || "triage"] || CATEGORY_COLORS.triage;

  return (
    <section className="space-y-6">
      <div className="flex items-start justify-between gap-4">
        <div>
          <h1 className="text-3xl font-semibold tracking-tight text-white">{email.subject}</h1>
          <p className="mt-2 text-sm text-slate-400">
            {new Date(email.received_at).toLocaleString()}
          </p>
        </div>
        <Link
          href={`/emails/${email.ai_category || "triage"}`}
          className="rounded-md border border-slate-700 px-3 py-1 text-xs uppercase tracking-wide text-slate-200 transition hover:border-emerald-400 hover:text-white"
        >
          Back
        </Link>
      </div>

      <div className="rounded-lg border border-slate-800 bg-slate-900/70 p-6 space-y-6">
        <div className="flex items-center justify-between">
          <div>
            <p className="text-xs uppercase tracking-wide text-slate-400">Classification</p>
            <span
              className={`mt-2 inline-block rounded-full px-3 py-1 text-xs font-medium border ${categoryColor}`}
            >
              {email.ai_category || "triage"}
            </span>
          </div>
          <button
            type="button"
            onClick={handleGenerateDraft}
            disabled={draftLoading}
            className="rounded-md bg-emerald-500 px-4 py-2 text-sm font-medium text-white transition hover:bg-emerald-400 disabled:bg-emerald-500/60"
          >
            {draftLoading ? "Generating…" : draft ? "Regenerate Draft" : "Generate Draft Reply"}
          </button>
        </div>

        {draftError ? (
          <div className="rounded-md border border-red-500/40 bg-red-500/10 p-4 text-sm text-red-300">
            {draftError}
          </div>
        ) : null}

        {draftSuccess ? (
          <div className="rounded-md border border-emerald-500/40 bg-emerald-500/10 p-4 text-sm text-emerald-200">
            {draftSuccess}
          </div>
        ) : null}

        {draft ? (
          <div className="space-y-4 rounded-lg border border-emerald-500/30 bg-emerald-500/5 p-4">
            <div>
              <p className="text-xs uppercase tracking-wide text-slate-400">Draft Reply</p>
              <textarea
                value={draftText}
                onChange={(e) => setDraftText(e.target.value)}
                className="mt-2 w-full rounded-md border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100 placeholder-slate-500 focus:border-emerald-500 focus:outline-none focus:ring-1 focus:ring-emerald-500"
                rows={6}
              />
            </div>
            <div className="flex gap-2">
              <button
                type="button"
                onClick={handleSaveDraft}
                disabled={draftLoading}
                className="flex-1 rounded-md bg-emerald-600 px-3 py-2 text-sm font-medium text-white transition hover:bg-emerald-500 disabled:bg-emerald-600/60"
              >
                {draftLoading ? "Saving…" : "Save Draft"}
              </button>
              <button
                type="button"
                onClick={handleSendDraft}
                disabled={draftLoading || !draft}
                className="flex-1 rounded-md border border-emerald-500 px-3 py-2 text-sm font-medium text-emerald-200 transition hover:bg-emerald-500/10 disabled:border-emerald-500/60 disabled:text-emerald-200/60"
              >
                {draftLoading ? "Sending…" : "Send Reply"}
              </button>
            </div>
          </div>
        ) : null}

        {email.labels && (
          <div>
            <p className="text-xs uppercase tracking-wide text-slate-400">Labels</p>
            <div className="mt-2 flex flex-wrap gap-2">
              {Array.isArray(email.labels)
                ? email.labels.map((label, idx) => (
                    <span
                      key={idx}
                      className="rounded-full bg-slate-800 px-2 py-1 text-xs text-slate-200"
                    >
                      {String(label)}
                    </span>
                  ))
                : Object.entries(email.labels).map(([key, value]) => (
                    <span
                      key={key}
                      className="rounded-full bg-slate-800 px-2 py-1 text-xs text-slate-200"
                    >
                      {key}
                    </span>
                  ))}
            </div>
          </div>
        )}

        <div>
          <p className="text-xs uppercase tracking-wide text-slate-400">Snippet</p>
          <p className="mt-2 text-sm text-slate-200">{email.snippet}</p>
        </div>

        <div>
          <p className="text-xs uppercase tracking-wide text-slate-400">Body</p>
          <div className="mt-2 rounded-md bg-slate-950/50 p-4 text-sm text-slate-200 max-h-96 overflow-y-auto">
            {email.body_html ? (
              <div
                className="prose prose-invert max-w-none"
                dangerouslySetInnerHTML={{ __html: email.body_html }}
              />
            ) : (
              <pre className="whitespace-pre-wrap break-words font-mono text-xs">
                {email.body_text}
              </pre>
            )}
          </div>
        </div>
      </div>
    </section>
  );
}
