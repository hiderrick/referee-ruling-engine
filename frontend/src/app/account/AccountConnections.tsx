"use client";

import Link from "next/link";
import { ArrowLeft, Check, LoaderCircle } from "lucide-react";
import { useState } from "react";
import { authClient } from "@/lib/auth-client";

type AccountConnectionsProps = {
  email: string;
  googleEnabled: boolean;
  googleLinked: boolean;
  initialError: string;
  showConnectPrompt: boolean;
  showConnectedMessage: boolean;
};

export function AccountConnections({
  email,
  googleEnabled,
  googleLinked,
  initialError,
  showConnectPrompt,
  showConnectedMessage,
}: AccountConnectionsProps) {
  const [pending, setPending] = useState(false);
  const [error, setError] = useState(initialError);

  async function connectGoogle() {
    setPending(true);
    setError("");

    try {
      const result = await authClient.linkSocial({
        provider: "google",
        callbackURL: "/account?connected=google",
        errorCallbackURL: "/account",
      });

      if (result.error) {
        setError(result.error.message || "We couldn't connect Google. Please try again.");
        setPending(false);
      }
    } catch {
      setError("Google account linking is unavailable. Please try again shortly.");
      setPending(false);
    }
  }

  return (
    <main className="mx-auto flex w-full max-w-md flex-1 flex-col justify-center px-4 py-10 sm:px-6">
      <Link href="/" className="mb-6 flex items-center gap-2 self-start font-mono text-xs font-bold uppercase">
        <ArrowLeft className="size-4" aria-hidden="true" />
        Back to review
      </Link>

      <section className="nb-lg bg-paper p-5 sm:p-8">
        <p className="font-mono text-xs font-bold uppercase text-orange">Your profile</p>
        <h1 className="mt-2 font-display text-4xl uppercase leading-none sm:text-5xl">
          Account
        </h1>
        <p className="mt-3 truncate text-sm text-ink/70">{email}</p>

        {showConnectPrompt && !googleLinked && (
          <p className="mt-5 border-2 border-review bg-review/10 p-3 text-sm font-bold text-ink">
            You&apos;re signed in. Connect Google now to use it the next time you sign in.
          </p>
        )}

        {showConnectedMessage && googleLinked && (
          <p role="status" className="mt-5 border-2 border-whistle bg-whistle/20 p-3 text-sm font-bold text-ink">
            Google was connected successfully.
          </p>
        )}

        {error && (
          <p role="alert" className="mt-5 border-2 border-foul bg-foul/10 p-3 text-sm font-bold text-ink">
            {error}
          </p>
        )}

        <div className="mt-6 border-3 border-ink bg-white p-4">
          <div className="flex items-center gap-3">
            <span className="flex size-10 shrink-0 items-center justify-center border-2 border-ink font-mono text-lg font-bold text-review">
              G
            </span>
            <div className="min-w-0 flex-1">
              <p className="font-bold">Google</p>
              <p className="text-xs text-ink/60">
                {googleLinked ? "Connected" : "Not connected"}
              </p>
            </div>
            {googleLinked && <Check className="size-6 text-review" aria-label="Connected" />}
          </div>

          {!googleLinked && googleEnabled && (
            <button
              type="button"
              disabled={pending}
              onClick={connectGoogle}
              className="nb-btn mt-4 flex h-11 w-full items-center justify-center gap-2 bg-orange px-4 font-mono text-xs font-bold uppercase text-white"
            >
              {pending && <LoaderCircle className="size-4 animate-spin" aria-hidden="true" />}
              Connect Google
            </button>
          )}

          {!googleLinked && !googleEnabled && (
            <p className="mt-4 text-xs text-ink/60">Google sign-in is not configured.</p>
          )}
        </div>
      </section>
    </main>
  );
}
