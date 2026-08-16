"use client";

import Link from "next/link";
import { CreditCard, LogIn, LogOut, UserRound } from "lucide-react";
import { authClient } from "@/lib/auth-client";

export function AuthStatus() {
  const { data: session, isPending } = authClient.useSession();

  if (isPending) {
    return <div className="h-11 w-28" aria-hidden="true" />;
  }

  if (!session) {
    return (
      <Link
        href="/sign-in"
        className="nb-btn flex h-11 items-center gap-2 bg-paper px-4 font-mono text-xs font-bold uppercase text-ink"
      >
        <LogIn className="size-4" aria-hidden="true" />
        Sign in
      </Link>
    );
  }

  return (
    <div className="flex items-center gap-2">
      <Link
        href="/pricing"
        title="Plans and billing"
        aria-label="Plans and billing"
        className="nb-btn flex size-11 items-center justify-center bg-whistle"
      >
        <CreditCard className="size-5" aria-hidden="true" />
      </Link>
      <div className="hidden min-w-0 items-center gap-2 sm:flex">
        <span className="flex size-9 shrink-0 items-center justify-center border-2 border-ink bg-whistle">
          <UserRound className="size-5" aria-hidden="true" />
        </span>
        <span className="max-w-40 truncate font-mono text-xs font-bold">
          {session.user.name || session.user.email}
        </span>
      </div>
      <button
        type="button"
        title="Sign out"
        aria-label="Sign out"
        onClick={() => authClient.signOut()}
        className="nb-btn flex size-11 items-center justify-center bg-paper"
      >
        <LogOut className="size-5" aria-hidden="true" />
      </button>
    </div>
  );
}
