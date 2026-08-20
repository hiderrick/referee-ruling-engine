"use client";

import Link from "next/link";
import { FormEvent, useState } from "react";
import { useRouter } from "next/navigation";
import type { AnalyticsRangeKey } from "@/lib/analytics-range";

const PRESETS: Array<{ key: AnalyticsRangeKey; label: string }> = [
  { key: "24h", label: "24 hours" },
  { key: "7d", label: "7 days" },
  { key: "30d", label: "30 days" },
  { key: "90d", label: "90 days" },
  { key: "all", label: "All time" },
];

function localInputValue(iso: string): string {
  const date = new Date(iso);
  const local = new Date(date.valueOf() - date.getTimezoneOffset() * 60_000);
  return local.toISOString().slice(0, 16);
}

export function AnalyticsFilters({
  activeRange,
  initialFrom,
  initialTo,
}: {
  activeRange: AnalyticsRangeKey;
  initialFrom: string;
  initialTo: string;
}) {
  const router = useRouter();
  const [from, setFrom] = useState(() => localInputValue(initialFrom));
  const [to, setTo] = useState(() => localInputValue(initialTo));

  function submitCustom(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!from || !to) return;
    const fromDate = new Date(from);
    const toDate = new Date(to);
    if (Number.isNaN(fromDate.valueOf()) || Number.isNaN(toDate.valueOf()) || fromDate >= toDate) {
      return;
    }
    const query = new URLSearchParams({
      range: "custom",
      from: fromDate.toISOString(),
      to: toDate.toISOString(),
    });
    router.push(`/admin/analytics?${query}`);
  }

  return (
    <section aria-label="Analytics date range" className="nb bg-paper p-4">
      <div className="flex flex-wrap gap-2">
        {PRESETS.map((preset) => (
          <Link
            key={preset.key}
            href={`/admin/analytics?range=${preset.key}`}
            aria-current={activeRange === preset.key ? "page" : undefined}
            className={`border-2 border-ink px-3 py-2 font-mono text-[11px] font-bold uppercase ${
              activeRange === preset.key ? "bg-whistle" : "bg-white"
            }`}
          >
            {preset.label}
          </Link>
        ))}
      </div>

      <form onSubmit={submitCustom} className="mt-4 flex flex-col gap-3 lg:flex-row lg:items-end">
        <label className="flex flex-1 flex-col gap-1 font-mono text-[10px] font-bold uppercase">
          From
          <input
            type="datetime-local"
            value={from}
            suppressHydrationWarning
            onChange={(event) => setFrom(event.target.value)}
            className="border-2 border-ink bg-white px-3 py-2 font-body text-sm font-medium normal-case"
            required
          />
        </label>
        <label className="flex flex-1 flex-col gap-1 font-mono text-[10px] font-bold uppercase">
          To
          <input
            type="datetime-local"
            value={to}
            suppressHydrationWarning
            onChange={(event) => setTo(event.target.value)}
            className="border-2 border-ink bg-white px-3 py-2 font-body text-sm font-medium normal-case"
            required
          />
        </label>
        <button
          type="submit"
          className="nb-btn bg-orange px-4 py-2 font-mono text-xs font-bold uppercase text-white"
        >
          Apply custom range
        </button>
      </form>
      <p className="mt-2 font-mono text-[10px] uppercase text-ink/55">
        Custom times use your device timezone.
      </p>
    </section>
  );
}
