import type { Ruling, RulingVerdict } from "@/lib/types";

interface VerdictTheme {
  bg: string; // tailwind bg-* for the stamp
  text: string; // text color on the stamp
  stamp: string; // big word on the stamp
  tag: string; // small eyebrow
}

const THEME: Record<RulingVerdict, VerdictTheme> = {
  Legal: {
    bg: "bg-legal",
    text: "text-ink",
    stamp: "LEGAL",
    tag: "Call confirmed",
  },
  Illegal: {
    bg: "bg-foul",
    text: "text-white",
    stamp: "ILLEGAL",
    tag: "Violation on the play",
  },
  "Insufficient information": {
    bg: "bg-review",
    text: "text-white",
    stamp: "UNDER REVIEW",
    tag: "Not enough to call it",
  },
};

interface RulingCardProps {
  ruling: Ruling;
  onReset: () => void;
}

export function RulingCard({ ruling, onReset }: RulingCardProps) {
  const theme = THEME[ruling.ruling];

  return (
    <section className="mx-auto w-full max-w-3xl px-4 sm:px-6">
      {/* The stamp — signature element, slapped on the scorer's table */}
      <div className="mb-8 flex justify-center">
        <div
          className={`nb-lg animate-stamp ${theme.bg} ${theme.text} px-8 py-5 text-center`}
        >
          <p className="font-mono text-[11px] font-bold uppercase tracking-[0.3em] opacity-80">
            {theme.tag}
          </p>
          <p className="font-display text-5xl uppercase leading-none tracking-wide sm:text-6xl">
            {theme.stamp}
          </p>
        </div>
      </div>

      <div className="animate-pop nb-lg bg-paper">
        <div className="ref-stripes h-4 w-full border-b-4 border-ink" />

        <div className="space-y-6 p-5 sm:p-7">
          {/* Call on the floor */}
          {ruling.call && (
            <Field label="Call on the floor">
              <p className="font-display text-3xl uppercase leading-none tracking-wide sm:text-4xl">
                {ruling.call}
              </p>
            </Field>
          )}

          {/* After review */}
          <Field label="After review">
            <p className="text-lg leading-relaxed">{ruling.explanation}</p>
          </Field>

          {/* Relevant rule — box-score style */}
          {(ruling.rule_number || ruling.section || ruling.penalty) && (
            <Field label="Relevant rule">
              <div className="nb bg-wood p-4 font-mono text-sm">
                {ruling.rule_number && (
                  <BoxLine k="Rule" v={ruling.rule_number} />
                )}
                {ruling.section && <BoxLine k="Section" v={ruling.section} />}
                {ruling.penalty && <BoxLine k="Penalty" v={ruling.penalty} />}
              </div>
            </Field>
          )}

          {/* Assumptions */}
          {ruling.assumptions.length > 0 && (
            <Field label="Assumptions">
              <TagList items={ruling.assumptions} className="bg-whistle" />
            </Field>
          )}

          {/* Missing info */}
          {ruling.missing_information.length > 0 && (
            <Field label="Need more to make the call">
              <TagList
                items={ruling.missing_information}
                className="bg-review text-white"
              />
            </Field>
          )}

          {/* Citations */}
          {ruling.citations.length > 0 && (
            <Field label="Official source">
              <div className="flex flex-wrap gap-3">
                {ruling.citations.map((c) => (
                  <a
                    key={c.title}
                    href={c.source_url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="nb-btn inline-flex items-center gap-2 bg-ink px-4 py-2 text-sm font-bold text-whistle"
                  >
                    {c.title} ↗
                  </a>
                ))}
              </div>
            </Field>
          )}
        </div>
      </div>

      <div className="mt-8 text-center">
        <button
          type="button"
          onClick={onReset}
          className="nb-btn bg-orange px-6 py-3 font-display text-xl uppercase tracking-wide text-white"
        >
          Review another play
        </button>
      </div>
    </section>
  );
}

function Field({
  label,
  children,
}: {
  label: string;
  children: React.ReactNode;
}) {
  return (
    <div>
      <p className="mb-2 font-mono text-[11px] font-bold uppercase tracking-[0.2em] text-ink/60">
        {label}
      </p>
      {children}
    </div>
  );
}

function BoxLine({ k, v }: { k: string; v: string }) {
  return (
    <div className="flex gap-3 border-b border-dashed border-ink/30 py-1 last:border-0">
      <span className="w-16 shrink-0 font-bold uppercase text-ink/60">{k}</span>
      <span>{v}</span>
    </div>
  );
}

function TagList({
  items,
  className = "",
}: {
  items: string[];
  className?: string;
}) {
  return (
    <ul className="space-y-2">
      {items.map((item, i) => (
        <li key={i} className={`nb px-3 py-2 text-sm ${className}`}>
          {item}
        </li>
      ))}
    </ul>
  );
}
