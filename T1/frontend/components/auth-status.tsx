"use client";

import Link from "next/link";

import { useAuth } from "@/components/auth-provider";

export function AuthStatus(): JSX.Element {
  const { user, loading, logout } = useAuth();

  if (loading) {
    return <span className="text-slate-400">Loading...</span>;
  }

  if (!user) {
    return (
      <div className="flex items-center gap-3 text-xs uppercase tracking-wide text-slate-400">
        <span>Not signed in</span>
        <Link
          href="/auth/login"
          className="rounded-md border border-slate-700 px-2 py-1 text-slate-200 transition hover:border-emerald-400 hover:text-white"
        >
          Sign in
        </Link>
        <Link
          href="/auth/register"
          className="rounded-md border border-emerald-500/40 px-2 py-1 text-emerald-200 transition hover:border-emerald-400 hover:text-white"
        >
          Register
        </Link>
      </div>
    );
  }

  return (
    <div className="flex items-center gap-3 text-xs uppercase tracking-wide">
      <span className="text-emerald-300">
        Signed in as <span className="text-emerald-200">{user.email}</span>
      </span>
      <span
        className={`rounded-full px-2 py-1 text-[0.7rem] font-semibold ${
          user.gmail_email ? "bg-emerald-500/10 text-emerald-200" : "bg-amber-500/10 text-amber-200"
        }`}
      >
        {user.gmail_email ? `Gmail connected` : "Gmail not connected"}
      </span>
      <button
        type="button"
        onClick={logout}
        className="rounded-md border border-emerald-500/40 px-2 py-1 text-emerald-200 transition hover:border-emerald-400 hover:text-white"
      >
        Logout
      </button>
    </div>
  );
}
