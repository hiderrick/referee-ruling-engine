import { WhistleIcon } from "./WhistleIcon";
import { AuthStatus } from "./AuthStatus";

// Top scoreboard bar: referee-stripe rail + arena marquee title.
export function Scoreboard() {
  return (
    <header className="w-full">
      <div className="ref-stripes h-3 w-full border-b-4 border-ink" />
      <div className="flex w-full items-start justify-between gap-4 px-4 py-5 sm:items-center sm:px-10 sm:py-8">
        <div className="flex min-w-0 items-center gap-3 sm:gap-5">
          <div className="nb hidden size-16 shrink-0 items-center justify-center bg-orange min-[390px]:flex sm:size-20">
            <WhistleIcon className="w-10 sm:w-14" />
          </div>
          <div className="min-w-0 leading-none">
            <p className="hidden font-mono text-[10px] font-bold uppercase tracking-[0.25em] text-ink/70 sm:block sm:text-xs">
              Official NBA Rulebook · RAG
            </p>
            {/* AskTheRef wordmark — chunky arena marquee logo */}
            <h1 className="mt-1.5 flex items-baseline font-display text-4xl uppercase leading-[0.85] sm:text-7xl">
              <span className="text-ink">Ask</span>
              <span className="text-orange">The</span>
              <span className="nb ml-1 -rotate-2 bg-ink px-1.5 text-whistle sm:ml-1.5 sm:px-2.5">Ref</span>
            </h1>
          </div>
        </div>
        <AuthStatus />
      </div>
    </header>
  );
}
