export type PlanTier = "free" | "basic" | "premium";

export interface UsageStatus {
  tier: PlanTier;
  limit: number | null;
  remaining: number | null;
  resetAt: string | null;
  period: "rolling_hour" | "utc_day" | "unlimited";
}

export const PREMIUM_BURST_LIMIT = 20;

export function quotaConfig(tier: PlanTier, now: Date) {
  if (tier === "free") {
    return {
      limit: 1,
      windowStart: new Date(now.getTime() - 60 * 60 * 1000),
      period: "rolling_hour" as const,
    };
  }
  if (tier === "basic") {
    return {
      limit: 10,
      windowStart: new Date(
        Date.UTC(now.getUTCFullYear(), now.getUTCMonth(), now.getUTCDate()),
      ),
      period: "utc_day" as const,
    };
  }
  return {
    limit: PREMIUM_BURST_LIMIT,
    windowStart: new Date(now.getTime() - 60 * 1000),
    period: "unlimited" as const,
  };
}

function resetAtFor(
  tier: PlanTier,
  now: Date,
  oldest: Date | null,
): string | null {
  if (tier === "free") {
    return oldest
      ? new Date(oldest.getTime() + 60 * 60 * 1000).toISOString()
      : null;
  }
  if (tier === "basic") {
    return new Date(
      Date.UTC(
        now.getUTCFullYear(),
        now.getUTCMonth(),
        now.getUTCDate() + 1,
      ),
    ).toISOString();
  }
  return oldest ? new Date(oldest.getTime() + 60 * 1000).toISOString() : null;
}

export function usageForCount(
  tier: PlanTier,
  count: number,
  oldest: Date | null,
  now: Date,
): UsageStatus {
  const config = quotaConfig(tier, now);
  const burstBlocked = tier === "premium" && count >= config.limit;
  return {
    tier,
    limit: tier === "premium" ? null : config.limit,
    remaining:
      tier === "premium" ? null : Math.max(0, config.limit - count),
    resetAt:
      tier === "premium" && !burstBlocked
        ? null
        : resetAtFor(tier, now, oldest),
    period: config.period,
  };
}
