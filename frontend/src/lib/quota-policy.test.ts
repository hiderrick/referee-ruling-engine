import { describe, expect, it } from "vitest";
import {
  PREMIUM_BURST_LIMIT,
  quotaConfig,
  usageForCount,
} from "./quota-policy";

const now = new Date("2026-08-13T17:30:00.000Z");

describe("quota policy", () => {
  it("allows one free prompt in a rolling hour", () => {
    const config = quotaConfig("free", now);
    expect(config.limit).toBe(1);
    expect(config.windowStart.toISOString()).toBe("2026-08-13T16:30:00.000Z");
    expect(usageForCount("free", 0, null, now).remaining).toBe(1);
    expect(
      usageForCount(
        "free",
        1,
        new Date("2026-08-13T17:00:00.000Z"),
        now,
      ),
    ).toMatchObject({
      remaining: 0,
      resetAt: "2026-08-13T18:00:00.000Z",
      period: "rolling_hour",
    });
  });

  it("allows ten Basic prompts and resets at midnight UTC", () => {
    const config = quotaConfig("basic", now);
    expect(config.limit).toBe(10);
    expect(config.windowStart.toISOString()).toBe("2026-08-13T00:00:00.000Z");
    expect(usageForCount("basic", 9, now, now)).toMatchObject({
      remaining: 1,
      resetAt: "2026-08-14T00:00:00.000Z",
      period: "utc_day",
    });
    expect(usageForCount("basic", 10, now, now).remaining).toBe(0);
  });

  it("has no Premium daily quota but exposes a short burst reset when blocked", () => {
    expect(usageForCount("premium", 200, null, now)).toMatchObject({
      limit: null,
      remaining: null,
      period: "unlimited",
    });
    expect(
      usageForCount(
        "premium",
        PREMIUM_BURST_LIMIT,
        new Date("2026-08-13T17:29:30.000Z"),
        now,
      ).resetAt,
    ).toBe("2026-08-13T17:30:30.000Z");
  });
});
