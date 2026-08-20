import { afterEach, describe, expect, it, vi } from "vitest";

vi.mock("@/lib/db", () => ({ db: { query: vi.fn() } }));

import {
  analyticsVisitorHash,
  isTrackableAnalyticsPath,
  normalizeTrackedPath,
} from "./analytics";

describe("analytics paths", () => {
  it("stores only the pathname and drops query data", () => {
    expect(normalizeTrackedPath("/pricing?campaign=private-value")).toBe("/pricing");
  });

  it("rejects external-looking and malformed paths", () => {
    expect(normalizeTrackedPath("https://example.com/path")).toBeNull();
    expect(normalizeTrackedPath("//example.com/path")).toBeNull();
  });

  it("keeps internal and admin routes out of consent-time tracking", () => {
    expect(isTrackableAnalyticsPath("/admin/analytics")).toBe(false);
    expect(isTrackableAnalyticsPath("/api/rulings")).toBe(false);
    expect(isTrackableAnalyticsPath("/pricing")).toBe(true);
  });
});

describe("analytics secret selection", () => {
  afterEach(() => {
    delete process.env.ANALYTICS_ID_SECRET;
    delete process.env.ANONYMOUS_ID_SECRET;
    delete process.env.BETTER_AUTH_SECRET;
  });

  it("ignores a blank optional secret and uses the configured fallback", () => {
    process.env.ANALYTICS_ID_SECRET = "   ";
    process.env.ANONYMOUS_ID_SECRET = "fallback-secret";
    expect(analyticsVisitorHash("visitor-token")).toMatch(/^[a-f0-9]{64}$/);
  });
});
