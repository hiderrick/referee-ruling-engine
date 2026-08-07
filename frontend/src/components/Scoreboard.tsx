import { WhistleIcon } from "./WhistleIcon";

// Top scoreboard bar: referee-stripe rail + arena marquee title.
export function Scoreboard() {
  return (
    <header className="w-full">
      <div className="ref-stripes h-3 w-full border-b-4 border-ink" />
      <div className="flex w-full items-center justify-start gap-4 px-6 py-6 sm:gap-5 sm:px-10 sm:py-8">
        <div className="nb flex size-16 shrink-0 items-center justify-center bg-orange sm:size-20">
          <WhistleIcon className="w-10 sm:w-14" />
        </div>
        <div className="leading-none">
          <p className="font-mono text-[10px] font-bold uppercase tracking-[0.25em] text-ink/70 sm:text-xs">
            Official NBA Rulebook · RAG
          </p>
          {/* AskTheRef wordmark — chunky arena marquee logo */}
          <h1 className="mt-1.5 flex items-baseline font-display text-5xl uppercase leading-[0.85] tracking-tight sm:text-7xl">
            <span className="text-ink">Ask</span>
            <span className="text-orange">The</span>
            <span className="nb ml-1.5 -rotate-2 bg-ink px-2.5 text-whistle">Ref</span>
          </h1>
        </div>
      </div>
    </header>
  );
}
