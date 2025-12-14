"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { useAuth } from "@/components/auth-provider";
import { fetchEmails, type EmailListItem } from "@/lib/api";

const CATEGORY_LABELS: Record<string, string> = {
  invoice: "Invoices",
  customer_support: "Customer Support",
  lead: "Leads",
  admin: "Admin",
  personal: "Personal",
};

const CATEGORY_COLORS: Record<string, string> = {
  invoice: "bg-purple-500/10 text-purple-200 border-purple-500/30",
  customer_support: "bg-emerald-500/10 text-emerald-200 border-emerald-500/30",
  lead: "bg-cyan-500/10 text-cyan-200 border-cyan-500/30",
  admin: "bg-slate-500/10 text-slate-200 border-slate-500/30",
  personal: "bg-amber-500/10 text-amber-200 border-amber-500/30",
};

type EmailListPageProps = {
  params: { category: string };
};

export default function EmailListPage({ params }: EmailListPageProps): JSX.Element {
  const { user, loading: authLoading } = useAuth();
  const [emails, setEmails] = useState<EmailListItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const category = params.category;
  const categoryLabel = CATEGORY_LABELS[category] || category;
  const categoryColor = CATEGORY_COLORS[category] || CATEGORY_COLORS.triage;

  useEffect(() => {
    let isMounted = true;
    setLoading(true);
    setError(null);

    fetchEmails(category)
      .then((data) => {
        if (isMounted) {
          setEmails(data);
        }
      })
      .catch((err) => {
        if (isMounted) {
          const message = err instanceof Error ? err.message : "Failed to load emails";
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
  }, [category]);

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
        Sign in to view emails.
      </div>
    );
  }

  return (
    <section className="space-y-6">
      <div>
        <h2 className="text-2xl font-semibold tracking-tight">{categoryLabel}</h2>
        <p className="mt-2 max-w-2xl text-sm text-slate-300">
          Emails classified as <span className="font-medium">{categoryLabel.toLowerCase()}</span>.
        </p>
      </div>

      {error ? (
        <div className="rounded-md border border-red-500/40 bg-red-500/10 p-4 text-sm text-red-300">
          {error}
        </div>
      ) : null}

      {loading ? (
        <div className="rounded-md border border-slate-800 bg-slate-900/70 p-6 text-sm text-slate-300">
          Loading emails…
        </div>
      ) : emails.length === 0 ? (
        <div className="rounded-md border border-slate-800 bg-slate-900/70 p-6 text-sm text-slate-300">
          No emails in this category.
        </div>
      ) : (
        <div className="space-y-3">
          {emails.map((email) => (
            <Link
              key={email.id}
              href={`/emails/detail/${email.id}`}
              className="block rounded-lg border border-slate-800 bg-slate-900/70 p-4 transition hover:border-emerald-500/40 hover:bg-slate-900"
            >
              <div className="flex items-start justify-between gap-4">
                <div className="flex-1 min-w-0">
                  <h3 className="font-medium text-white truncate">{email.subject}</h3>
                  <p className="mt-1 text-sm text-slate-300 line-clamp-2">{email.snippet}</p>
                  <div className="mt-3 flex items-center gap-2">
                    <span
                      className={`rounded-full px-2 py-1 text-xs font-medium border ${categoryColor}`}
                    >
                      {categoryLabel}
                    </span>
                    <span className="text-xs text-slate-400">
                      {new Date(email.received_at).toLocaleDateString()}
                    </span>
                  </div>
                </div>
              </div>
            </Link>
          ))}
        </div>
      )}
    </section>
  );
}
