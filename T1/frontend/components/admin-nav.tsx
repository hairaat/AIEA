"use client";

import Link from "next/link";

import { useAuth } from "@/components/auth-provider";

export function AdminNav(): JSX.Element | null {
  const { user } = useAuth();

  if (!user?.is_admin) {
    return null;
  }

  return (
    <>
      <Link href="/admin/dashboard" className="hover:text-white">
        Admin
      </Link>
      <Link href="/admin/users" className="hover:text-white">
        Users
      </Link>
    </>
  );
}
