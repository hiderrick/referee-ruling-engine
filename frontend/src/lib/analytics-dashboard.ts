import { db } from "@/lib/db";
import type { AnalyticsRange } from "@/lib/analytics-range";

export interface AnalyticsSnapshot {
  summary: {
    visits: number;
    uniqueConsentingVisitors: number;
    automatedRequests: number;
  };
  topPages: Array<{
    path: string;
    visits: number;
  }>;
  trend: Array<{ bucket: Date; visits: number }>;
}

function number(value: string | number | null | undefined): number {
  return Number(value ?? 0);
}

export function isAnalyticsAdmin(user: {
  email?: string | null;
  emailVerified?: boolean | null;
}): boolean {
  if (!user.email || user.emailVerified !== true) return false;
  const allowed = (process.env.ANALYTICS_ADMIN_EMAILS ?? "")
    .split(",")
    .map((value) => value.trim().toLowerCase())
    .filter(Boolean);
  return allowed.includes(user.email.trim().toLowerCase());
}

export async function getAnalyticsSnapshot(
  range: AnalyticsRange,
): Promise<AnalyticsSnapshot> {
  const params = [range.from, range.to];
  const where = `occurred_at >= COALESCE($1::timestamptz, '-infinity'::timestamptz)
                   AND occurred_at < $2::timestamptz`;
  const bucket = range.bucket;

  const [summaryResult, pagesResult, trendResult] = await Promise.all([
    db.query<{
      visits: string;
      unique_consenting_visitors: string;
      automated_requests: string;
    }>(
      `SELECT
         count(*) FILTER (WHERE NOT is_automated)::text AS visits,
         count(DISTINCT visitor_hash) FILTER (WHERE NOT is_automated)::text AS unique_consenting_visitors,
         count(*) FILTER (WHERE is_automated)::text AS automated_requests
       FROM visit_events
       WHERE ${where}`,
      params,
    ),
    db.query<{ path: string; visits: string }>(
      `SELECT path,
              count(*)::text AS visits
         FROM visit_events
        WHERE ${where}
          AND NOT is_automated
        GROUP BY path
        ORDER BY count(*) DESC, path
        LIMIT 10`,
      params,
    ),
    db.query<{ bucket: Date; visits: string }>(
      `SELECT date_trunc('${bucket}', occurred_at) AS bucket,
              count(*)::text AS visits
         FROM visit_events
        WHERE ${where}
          AND NOT is_automated
        GROUP BY 1
        ORDER BY 1`,
      params,
    ),
  ]);

  const summary = summaryResult.rows[0];
  return {
    summary: {
      visits: number(summary?.visits),
      uniqueConsentingVisitors: number(summary?.unique_consenting_visitors),
      automatedRequests: number(summary?.automated_requests),
    },
    topPages: pagesResult.rows.map((row) => ({
      path: row.path,
      visits: number(row.visits),
    })),
    trend: trendResult.rows.map((row) => ({
      bucket: row.bucket,
      visits: number(row.visits),
    })),
  };
}
