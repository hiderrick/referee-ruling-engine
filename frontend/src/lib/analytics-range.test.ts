import { describe, expect, it } from "vitest";
import { parseAnalyticsRange } from "./analytics-range";

const now = new Date("2026-08-20T16:00:00.000Z");

describe("analytics ranges", () => {
  it("defaults to the last seven days", () => {
    const range = parseAnalyticsRange({}, now);
    expect(range.key).toBe("7d");
    expect(range.from?.toISOString()).toBe("2026-08-13T16:00:00.000Z");
    expect(range.to).toBe(now);
    expect(range.bucket).toBe("day");
  });

  it("supports an unbounded all-time start", () => {
    const range = parseAnalyticsRange({ range: "all" }, now);
    expect(range.from).toBeNull();
    expect(range.bucket).toBe("month");
  });

  it("uses hourly buckets for a short custom interval", () => {
    const range = parseAnalyticsRange(
      {
        range: "custom",
        from: "2026-08-20T12:00:00.000Z",
        to: "2026-08-20T16:00:00.000Z",
      },
      now,
    );
    expect(range.key).toBe("custom");
    expect(range.bucket).toBe("hour");
  });

  it("falls back safely when custom dates are invalid", () => {
    const range = parseAnalyticsRange(
      { range: "custom", from: "later", to: "earlier" },
      now,
    );
    expect(range.key).toBe("7d");
  });
});
