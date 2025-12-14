"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";

export default function EmailsPage(): JSX.Element {
  const router = useRouter();

  useEffect(() => {
    router.push("/emails/triage");
  }, [router]);

  return (
    <div className="rounded-md border border-slate-800 bg-slate-900/70 p-6 text-sm text-slate-300">
      Redirecting to triage…
    </div>
  );
}
