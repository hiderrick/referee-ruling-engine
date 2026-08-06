import { WhistleIcon } from "./WhistleIcon";

// Top scoreboard bar: referee-stripe rail + arena marquee title.
export function Scoreboard() {
  return (
    <header className="w-full">
      <div className="ref-stripes h-3 w-full border-b-4 border-ink" />
      <div className="mx-auto flex max-w-5xl items-center gap-4 px-4 py-4 sm:px-6">
        <div className="nb flex size-14 shrink-0 items-center justify-center bg-orange sm:size-16">
          <WhistleIcon className="w-9 sm:w-11" />
        </div>
        <div className="leading-none">
          <p className="font-mono text-[11px] font-bold uppercase tracking-[0.25em] text-ink/70">
            Official NBA Rulebook · RAG
          </p>
          <h1 className="font-display text-3xl uppercase leading-[0.9] tracking-wide sm:text-4xl">
            The Instant Replay Room
          </h1>
        </div>
      </div>
    </header>
  );
}
