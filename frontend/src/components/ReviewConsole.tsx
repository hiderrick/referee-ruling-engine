import { WhistleIcon } from "./WhistleIcon";

interface ReviewConsoleProps {
  value: string;
  onChange: (v: string) => void;
  onSubmit: () => void;
  busy: boolean;
}

export function ReviewConsole({
  value,
  onChange,
  onSubmit,
  busy,
}: ReviewConsoleProps) {
  const canSubmit = value.trim().length > 3 && !busy;

  return (
    <section className="mx-auto w-full max-w-[51.84rem] px-4 sm:px-6">
      {/* Thesis line — the most characteristic thing in the ref's world */}
      <div className="mb-8 text-center sm:mb-10">
        <p className="nb mx-auto mb-6 inline-block rotate-[-1.5deg] bg-ink px-4 py-1.5 font-mono text-xs font-bold uppercase tracking-widest text-whistle">
          Take it to the monitor
        </p>
        <h2 className="font-display text-5xl uppercase leading-[0.85] tracking-wide sm:text-7xl">
          Legal or <span className="text-foul">illegal</span>?
        </h2>
        <div className="mx-auto mt-5 max-w-2xl space-y-2 text-base text-ink/80 sm:text-lg">
          <p className="text-ink">Describe the play.</p>
          <p>
            We pull the exact NBA rule and hand back a citation-backed ruling.
          </p>
          <p className="text-ink/70">No bias. No guessing.</p>
        </div>
      </div>

      {/* Console */}
      <div className="nb-lg bg-paper p-5 sm:p-8">
        <label
          htmlFor="play"
          className="mb-2 block font-mono text-xs font-bold uppercase tracking-widest text-ink/70"
        >
          Describe the play
        </label>
        <textarea
          id="play"
          value={value}
          onChange={(e) => onChange(e.target.value)}
          onKeyDown={(e) => {
            if ((e.metaKey || e.ctrlKey) && e.key === "Enter" && canSubmit) {
              onSubmit();
            }
          }}
          rows={7}
          placeholder="A player gathers the ball, takes three steps, then shoots…"
          className="nb w-full resize-y bg-wood px-4 py-3 text-base leading-relaxed text-ink placeholder:text-ink/40 focus:bg-white"
        />

        <div className="mt-4 flex flex-col items-center gap-3 sm:flex-row sm:justify-between">
          <p className="font-mono text-[11px] text-ink/50">
            Tip: press ⌘/Ctrl + Enter to send it upstairs
          </p>
          <button
            type="button"
            onClick={onSubmit}
            disabled={!canSubmit}
            className="nb-btn flex w-full items-center justify-center gap-3 bg-orange px-6 py-3 font-display text-2xl uppercase tracking-wide text-white sm:w-auto"
          >
            <WhistleIcon className="w-8" />
            Official Review
          </button>
        </div>
      </div>
    </section>
  );
}
