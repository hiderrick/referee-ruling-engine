import type { Metadata } from "next";
import Link from "next/link";
import { headers } from "next/headers";
import { notFound, redirect } from "next/navigation";
import { ArrowLeft, Bot, Eye, UsersRound } from "lucide-react";
import { AnalyticsFilters } from "@/components/AnalyticsFilters";
import { Scoreboard } from "@/components/Scoreboard";
import { auth } from "@/lib/auth";
import {
  getAnalyticsSnapshot,
  isAnalyticsAdmin,
} from "@/lib/analytics-dashboard";
import { parseAnalyticsRange } from "@/lib/analytics-range";

export const dynamic = "force-dynamic";

export const metadata: Metadata = {
  title: "Visit Analytics — AskTheRef",
  robots: { index: false, follow: false },
};

const formatter = new Intl.DateTimeFormat("en-US", {
  dateStyle: "medium",
  timeStyle: "short",
  timeZone: process.env.ANALYTICS_TIME_ZONE ?? "America/New_York",
});

function formatCount(value: number): string {
  return new Intl.NumberFormat("en-US").format(value);
}

function MetricCard({
  label,
  value,
  note,
  icon,
  color,
}: {
  label: string;
  value: number;
  note: string;
  icon: React.ReactNode;
  color: string;
}) {
  return (
    <article className={`nb ${color} p-4`}>
      <div className="flex items-center justify-between gap-3">
        <p className="font-mono text-[10px] font-bold uppercase tracking-widest">{label}</p>
        {icon}
      </div>
      <p className="mt-3 font-display text-5xl leading-none">{formatCount(value)}</p>
      <p className="mt-2 text-xs font-medium text-ink/65">{note}</p>
    </article>
  );
}

export default async function AnalyticsPage({
  searchParams,
}: {
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const session = await auth.api.getSession({ headers: await headers() });
  if (!session) redirect("/sign-in?next=/admin/analytics");
  if (!isAnalyticsAdmin(session.user)) notFound();

  const now = new Date();
  const range = parseAnalyticsRange(await searchParams, now);
  const snapshot = await getAnalyticsSnapshot(range);
  const customDefaultFrom = range.from ?? new Date(now.valueOf() - 7 * 86_400_000);
  const chartMax = Math.max(
    1,
    ...snapshot.trend.map((point) => point.visits),
  );

  return (
    <>
      <Scoreboard />
      <main className="mx-auto w-full max-w-6xl flex-1 px-4 pb-16 pt-4 sm:px-6">
        <Link href="/" className="mb-6 inline-flex items-center gap-2 font-mono text-xs font-bold uppercase">
          <ArrowLeft className="size-4" aria-hidden="true" />
          Back to review
        </Link>

        <div className="mb-6">
          <p className="nb inline-block -rotate-1 bg-ink px-4 py-1.5 font-mono text-xs font-bold uppercase tracking-widest text-whistle">
            Traffic replay center
          </p>
          <h1 className="mt-5 font-display text-5xl uppercase leading-none sm:text-7xl">Visit analytics</h1>
          <p className="mt-3 max-w-3xl text-ink/70">
            {range.label}: {range.from ? formatter.format(range.from) : "first recorded visit"} to {formatter.format(range.to)}.
            Human visits are counted whether visitors accept, decline, or ignore analytics cookies.
          </p>
        </div>

        <AnalyticsFilters
          key={`${range.key}:${customDefaultFrom.toISOString()}:${range.to.toISOString()}`}
          activeRange={range.key}
          initialFrom={customDefaultFrom.toISOString()}
          initialTo={range.to.toISOString()}
        />

        <section aria-label="Visit totals" className="mt-6 grid gap-4 sm:grid-cols-3">
          <MetricCard
            label="Overall visits"
            value={snapshot.summary.visits}
            note="All human visits, regardless of cookie choice"
            icon={<Eye className="size-5" aria-hidden="true" />}
            color="bg-paper"
          />
          <MetricCard
            label="Unique consenting visitors"
            value={snapshot.summary.uniqueConsentingVisitors}
            note="Anonymous browser identifiers only"
            icon={<UsersRound className="size-5" aria-hidden="true" />}
            color="bg-whistle"
          />
          <MetricCard
            label="Automated requests"
            value={snapshot.summary.automatedRequests}
            note="Bots and other automated clients, excluded from overall visits"
            icon={<Bot className="size-5" aria-hidden="true" />}
            color="bg-orange/40"
          />
        </section>

        <section className="nb-lg mt-6 bg-paper p-5 sm:p-6" aria-labelledby="traffic-trend">
          <div className="flex flex-wrap items-end justify-between gap-2">
            <div>
              <p className="font-mono text-[10px] font-bold uppercase tracking-widest text-ink/55">By {range.bucket}</p>
              <h2 id="traffic-trend" className="font-display text-3xl uppercase">Traffic trend</h2>
            </div>
            <span className="flex items-center gap-1.5 font-mono text-[10px] font-bold uppercase"><span className="size-3 border border-ink bg-orange" />Visits</span>
          </div>

          {snapshot.trend.length === 0 ? (
            <p className="mt-8 border-2 border-dashed border-ink/30 p-8 text-center text-sm text-ink/55">
              No visits recorded in this range yet.
            </p>
          ) : (
            <div className="mt-6 overflow-x-auto pb-2">
              <div className="flex h-56 min-w-max items-end gap-2 border-b-2 border-ink px-1" role="img" aria-label="Visits over time">
                {snapshot.trend.map((point) => {
                  return (
                    <div
                      key={point.bucket.toISOString()}
                      className="flex h-full w-10 shrink-0 flex-col justify-end"
                      title={`${formatter.format(point.bucket)} — ${point.visits} visits`}
                    >
                      <div className="w-full border-x border-t border-ink bg-orange" style={{ height: `${Math.max(4, (point.visits / chartMax) * 100)}%` }} />
                      <span className="mt-1 truncate text-center font-mono text-[8px] font-bold">{point.visits}</span>
                    </div>
                  );
                })}
              </div>
            </div>
          )}
        </section>

        <div className="mt-6">
          <section className="nb bg-paper p-5" aria-labelledby="top-pages">
            <h2 id="top-pages" className="font-display text-3xl uppercase">Top pages</h2>
            <div className="mt-4 overflow-x-auto">
              <table className="w-full border-collapse text-left text-sm">
                <thead className="font-mono text-[10px] uppercase text-ink/55">
                  <tr className="border-b-2 border-ink">
                    <th className="py-2 pr-4">Path</th><th className="py-2 pl-2 text-right">Visits</th>
                  </tr>
                </thead>
                <tbody>
                  {snapshot.topPages.map((page) => (
                    <tr key={page.path} className="border-b border-ink/20">
                      <td className="max-w-80 truncate py-3 pr-4 font-mono text-xs" title={page.path}>{page.path}</td>
                      <td className="py-3 pl-2 text-right font-bold">{formatCount(page.visits)}</td>
                    </tr>
                  ))}
                  {snapshot.topPages.length === 0 && <tr><td colSpan={2} className="py-8 text-center text-ink/50">No page data yet.</td></tr>}
                </tbody>
              </table>
            </div>
          </section>
        </div>
      </main>
      <div className="ref-stripes mt-auto h-3 w-full border-t-4 border-ink" />
    </>
  );
}
