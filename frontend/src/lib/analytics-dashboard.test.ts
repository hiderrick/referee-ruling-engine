import { afterEach, describe, expect, it, vi } from "vitest";

vi.mock("@/lib/db", () => ({ db: { query: vi.fn() } }));

import { isAnalyticsAdmin } from "./analytics-dashboard";

describe("analytics dashboard authorization", () => {
  afterEach(() => {
    delete process.env.ANALYTICS_ADMIN_EMAILS;
  });

  it("allows only configured emails, case-insensitively", () => {
    process.env.ANALYTICS_ADMIN_EMAILS = "owner@example.com, Second@Example.com";
    expect(isAnalyticsAdmin({ email: "OWNER@example.com", emailVerified: true })).toBe(true);
    expect(isAnalyticsAdmin({ email: "second@example.com", emailVerified: true })).toBe(true);
    expect(isAnalyticsAdmin({ email: "visitor@example.com", emailVerified: true })).toBe(false);
  });

  it("denies an allowlisted but unverified account", () => {
    process.env.ANALYTICS_ADMIN_EMAILS = "owner@example.com";
    expect(isAnalyticsAdmin({ email: "owner@example.com", emailVerified: false })).toBe(false);
  });

  it("denies access when no admin allowlist is configured", () => {
    expect(isAnalyticsAdmin({ email: "owner@example.com", emailVerified: true })).toBe(false);
    expect(isAnalyticsAdmin({})).toBe(false);
  });
});
