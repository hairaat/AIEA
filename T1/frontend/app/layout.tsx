import type { Metadata } from "next";
import Link from "next/link";
import type { ReactNode } from "react";
import "../styles/globals.css";

import { AuthProvider } from "@/components/auth-provider";
import { AuthStatus } from "@/components/auth-status";
import { AdminNav } from "@/components/admin-nav";

export const metadata: Metadata = {
  title: "AI Inbox Ops Manager",
  description: "Operational dashboard for managing AI-powered inbox workflows",
};

export default function RootLayout({
  children,
}: {
  children: ReactNode;
}) {
  return (
    <html lang="en" className="h-full bg-slate-950 text-slate-100">
      <body className="min-h-full antialiased">
        <AuthProvider>
          <div className="flex min-h-screen flex-col">
            <header className="border-b border-slate-800 bg-slate-900/80 p-4 backdrop-blur">
              <div className="mx-auto flex w-full max-w-6xl items-center justify-between">
                <Link href="/" className="text-xl font-semibold text-white">
                  AI Inbox Ops Manager
                </Link>
                <nav className="flex items-center gap-4 text-sm text-slate-300">
                  <Link href="/" className="hover:text-white">
                    Dashboard
                  </Link>
                  <AdminNav />
                  <AuthStatus />
                </nav>
              </div>
            </header>
            <main className="mx-auto flex w-full max-w-6xl flex-1 flex-col gap-6 p-6">
              {children}
            </main>
            <footer className="border-t border-slate-800 bg-slate-900/80 p-4 text-center text-xs text-slate-500">
              &copy; {new Date().getFullYear()} AI Inbox Ops Manager. All rights reserved.
            </footer>
          </div>
        </AuthProvider>
      </body>
    </html>
  );
}

