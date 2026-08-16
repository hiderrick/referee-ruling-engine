"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { Scoreboard } from "@/components/Scoreboard";
import { ReviewConsole } from "@/components/ReviewConsole";
import { ReviewingOverlay } from "@/components/ReviewingOverlay";
import { RulingCard } from "@/components/RulingCard";
import { UsageBadge } from "@/components/UsageBadge";
import { requestRuling, RulingRequestError } from "@/lib/api";
import type { AccountStatus, Ruling, UsageStatus } from "@/lib/types";

type Phase = "input" | "reviewing" | "result" | "error";

export default function Home() {
  const [phase, setPhase] = useState<Phase>("input");
  const [question, setQuestion] = useState("");
  const [ruling, setRuling] = useState<Ruling | null>(null);
  const [errorMessage, setErrorMessage] = useState("");
  const [errorCode, setErrorCode] = useState("");
  const [usage, setUsage] = useState<UsageStatus | null>(null);

  useEffect(() => {
    fetch("/api/account/status", { cache: "no-store" })
      .then((response) => response.json())
      .then((status: AccountStatus) => setUsage(status.usage))
      .catch(() => undefined);
  }, []);

  async function runReview() {
    const text = question.trim();
    if (text.length < 4) return;
    setPhase("reviewing");
    try {
      const result = await requestRuling(text);
      setRuling(result);
      setUsage(result.usage);
      setErrorMessage("");
      setErrorCode("");
      setPhase("result");
    } catch (error) {
      if (error instanceof RulingRequestError && error.usage) {
        setUsage(error.usage);
      }
      setErrorCode(error instanceof RulingRequestError ? error.code ?? "" : "");
      setErrorMessage(error instanceof Error ? error.message : "Unknown backend error.");
      setPhase("error");
    }
  }

  function reset() {
    setRuling(null);
    setErrorMessage("");
    setErrorCode("");
    setPhase("input");
  }

  return (
    <>
      <Scoreboard />

      <main className="flex flex-1 flex-col pt-8 pb-12 sm:-mt-[8vh] sm:pt-8 sm:pb-16">
        {phase === "input" && (
          <>
            <UsageBadge usage={usage} />
            <ReviewConsole
              value={question}
              onChange={setQuestion}
              onSubmit={runReview}
              busy={false}
            />
          </>
        )}

        {phase === "reviewing" && <ReviewingOverlay />}

        {phase === "result" && ruling && (
          <RulingCard ruling={ruling} onReset={reset} />
        )}

        {phase === "error" && (
          <section className="mx-auto w-full max-w-xl px-4 text-center sm:px-6">
            <div className="nb-lg bg-paper p-6 sm:p-8">
              <p className="font-mono text-xs font-bold uppercase tracking-[0.2em] text-foul">
                {errorCode === "quota_exceeded" ? "Review limit reached" : "No signal from the monitor"}
              </p>
              <h2 className="mt-2 font-display text-4xl uppercase leading-none tracking-wide sm:text-5xl">
                {errorCode === "quota_exceeded" ? "Call stands—for now" : "Review unavailable"}
              </h2>
              <p className="mt-4 text-ink/80">
                {errorCode === "quota_exceeded"
                  ? "Your next free review unlocks at the reset time shown below. Upgrade for more reviews."
                  : "Couldn't reach the ruling service. Check that the backend is running, then send the play back up."}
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
              {errorCode === "quota_exceeded" && (
                <Link
                  href="/pricing"
                  className="nb-btn ml-3 inline-block bg-whistle px-6 py-3 font-display text-xl uppercase tracking-wide text-ink"
                >
                  See plans
                </Link>
              )}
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
