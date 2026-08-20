"use client";

import Link from "next/link";
import { Suspense, useState } from "react";
import { useSearchParams } from "next/navigation";
import { Scoreboard } from "@/components/Scoreboard";
import { ReviewConsole } from "@/components/ReviewConsole";
import { ReviewingOverlay } from "@/components/ReviewingOverlay";
import { RulingCard } from "@/components/RulingCard";
import { requestRuling } from "@/lib/api";
import { getAuthErrorMessage } from "@/lib/auth-errors";
import type { Ruling } from "@/lib/types";

type Phase = "input" | "reviewing" | "result" | "error";

function AuthErrorBanner() {
  const searchParams = useSearchParams();
  const code = searchParams.get("error");

  if (!code) return null;

  return (
    <div className="mx-auto mt-2 w-full max-w-xl px-4 sm:px-6">
      <div role="alert" className="border-3 border-foul bg-foul/10 p-4 text-sm font-bold text-ink">
        <p>{getAuthErrorMessage(code)}</p>
        {code === "account_not_linked" && (
          <Link
            href="/sign-in?error=account_not_linked"
            className="mt-3 inline-block font-mono text-xs font-bold uppercase underline"
          >
            Sign in to connect Google
          </Link>
        )}
      </div>
    </div>
  );
}

export default function Home() {
  const [phase, setPhase] = useState<Phase>("input");
  const [question, setQuestion] = useState("");
  const [ruling, setRuling] = useState<Ruling | null>(null);
  const [errorMessage, setErrorMessage] = useState("");

  async function runReview() {
    const text = question.trim();
    if (text.length < 4) return;
    setPhase("reviewing");
    try {
      const result = await requestRuling(text);
      setRuling(result);
      setErrorMessage("");
      setPhase("result");
    } catch (error) {
      setErrorMessage(error instanceof Error ? error.message : "Unknown backend error.");
      setPhase("error");
    }
  }

  function reset() {
    setRuling(null);
    setErrorMessage("");
    setPhase("input");
  }

  return (
    <>
      <Scoreboard />

      <Suspense fallback={null}>
        <AuthErrorBanner />
      </Suspense>

      <main className="flex flex-1 flex-col pt-8 pb-12 sm:-mt-[8vh] sm:pt-8 sm:pb-16">
        {phase === "input" && (
          <ReviewConsole
            value={question}
            onChange={setQuestion}
            onSubmit={runReview}
            busy={false}
          />
        )}

        {phase === "reviewing" && <ReviewingOverlay />}

        {phase === "result" && ruling && (
          <RulingCard ruling={ruling} onReset={reset} />
        )}

        {phase === "error" && (
          <section className="mx-auto w-full max-w-xl px-4 text-center sm:px-6">
            <div className="nb-lg bg-paper p-6 sm:p-8">
              <p className="font-mono text-xs font-bold uppercase tracking-[0.2em] text-foul">
                No signal from the monitor
              </p>
              <h2 className="mt-2 font-display text-4xl uppercase leading-none tracking-wide sm:text-5xl">
                Review unavailable
              </h2>
              <p className="mt-4 text-ink/80">
                Couldn&apos;t reach the ruling service. Check that the backend is
                running, then send the play back up.
              </p>
              {errorMessage && (
                <p className="mt-3 rounded border-2 border-ink bg-white p-3 font-mono text-xs text-ink/75">
                  {errorMessage}
                </p>
              )}
              <button
                type="button"
                onClick={reset}
                className="nb-btn mt-6 bg-orange px-6 py-3 font-display text-xl uppercase tracking-wide text-white"
              >
                Back to the table
              </button>
            </div>
          </section>
        )}
      </main>

      <footer className="mt-auto">
        <div className="ref-stripes h-3 w-full border-t-4 border-ink" />
        <div className="mx-auto max-w-5xl px-4 py-4 text-center font-mono text-[11px] uppercase tracking-widest text-ink/60 sm:px-6">
          Rulings are retrieved from the official NBA rulebook · Not affiliated
          with the NBA or any official
        </div>
      </footer>
    </>
  );
}
