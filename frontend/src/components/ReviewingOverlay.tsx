"use client";

import { useEffect, useState } from "react";
import { WhistleIcon } from "./WhistleIcon";

const STEPS = [
  "Reading the play…",
  "Pulling the rulebook…",
  "Matching the exact rule…",
  "Writing the ruling…",
];

// The one orchestrated motion moment: a broadcast-style replay review.
export function ReviewingOverlay() {
  const [step, setStep] = useState(0);

  useEffect(() => {
    const id = setInterval(
      () => setStep((s) => Math.min(s + 1, STEPS.length - 1)),
      650,
    );
    return () => clearInterval(id);
  }, []);

  return (
    <div
      className="mx-auto w-full max-w-2xl px-4 sm:px-6"
      role="status"
      aria-live="polite"
    >
      <div className="nb-lg overflow-hidden bg-ink text-white">
        {/* sweeping stripe rail */}
        <div className="ref-stripes animate-stripe h-6 w-full" />

        <div className="flex flex-col items-center gap-5 px-6 py-10 text-center">
          <div className="nb animate-buzz flex size-20 items-center justify-center bg-orange">
            <WhistleIcon className="w-12" />
          </div>

          <p className="font-mono text-xs font-bold uppercase tracking-[0.3em] text-whistle">
            Official Review
            <span className="animate-blink">_</span>
          </p>
          <h2 className="font-display text-4xl uppercase leading-none tracking-wide sm:text-5xl">
            Review in progress
          </h2>

          <p className="min-h-6 font-mono text-sm text-white/80">
            {STEPS[step]}
          </p>

          {/* step pips */}
          <div className="mt-1 flex gap-2">
            {STEPS.map((_, i) => (
              <span
                key={i}
                className={`h-3 w-8 border-2 border-white ${
                  i <= step ? "bg-whistle" : "bg-transparent"
                }`}
              />
            ))}
          </div>
        </div>

        <div className="ref-stripes animate-stripe h-6 w-full" />
      </div>
    </div>
  );
}
