export type AnalyticsRangeKey = "24h" | "7d" | "30d" | "90d" | "all" | "custom";
export type AnalyticsBucket = "hour" | "day" | "week" | "month";

export interface AnalyticsRange {
  key: AnalyticsRangeKey;
  label: string;
  from: Date | null;
  to: Date;
  bucket: AnalyticsBucket;
}

type RangeParams = Record<string, string | string[] | undefined>;

function first(value: string | string[] | undefined): string | undefined {
  return Array.isArray(value) ? value[0] : value;
}

function validDate(value: string | undefined): Date | null {
  if (!value) return null;
  const date = new Date(value);
  return Number.isNaN(date.valueOf()) ? null : date;
}

function bucketFor(from: Date | null, to: Date): AnalyticsBucket {
  if (!from) return "month";
  const days = (to.valueOf() - from.valueOf()) / 86_400_000;
  if (days <= 2) return "hour";
  if (days <= 120) return "day";
  if (days <= 730) return "week";
  return "month";
}

export function parseAnalyticsRange(
  params: RangeParams,
  now = new Date(),
): AnalyticsRange {
  const requested = first(params.range);
  if (requested === "all") {
    return { key: "all", label: "All time", from: null, to: now, bucket: "month" };
  }

  if (requested === "custom") {
    const from = validDate(first(params.from));
    const to = validDate(first(params.to));
    if (from && to && from < to) {
      return {
        key: "custom",
        label: "Custom range",
        from,
        to,
        bucket: bucketFor(from, to),
      };
    }
  }

  const presets = {
    "24h": { milliseconds: 86_400_000, label: "Last 24 hours" },
    "7d": { milliseconds: 7 * 86_400_000, label: "Last 7 days" },
    "30d": { milliseconds: 30 * 86_400_000, label: "Last 30 days" },
    "90d": { milliseconds: 90 * 86_400_000, label: "Last 90 days" },
  } as const;
  const key = requested && requested in presets
    ? (requested as keyof typeof presets)
    : "7d";
  const preset = presets[key];
  const from = new Date(now.valueOf() - preset.milliseconds);
  return {
    key,
    label: preset.label,
    from,
    to: now,
    bucket: bucketFor(from, now),
  };
}
