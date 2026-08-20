import { describe, expect, it, vi } from "vitest";
import { NextRequest } from "next/server";
import { unstable_doesMiddlewareMatch } from "next/experimental/testing/server";

const { query } = vi.hoisted(() => ({ query: vi.fn() }));
vi.mock("@/lib/db", () => ({ db: { query } }));

import { config, proxy } from "./proxy";

describe("analytics proxy matcher", () => {
  it.each(["/", "/pricing", "/sign-in"])("tracks page route %s", (url) => {
    expect(unstable_doesMiddlewareMatch({ config, nextConfig: {}, url })).toBe(true);
  });

  it.each([
    "/api/health",
    "/api/rulings",
    "/admin/analytics",
    "/_next/static/chunk.js",
    "/favicon.ico",
  ])("does not track internal route %s", (url) => {
    expect(unstable_doesMiddlewareMatch({ config, nextConfig: {}, url })).toBe(false);
  });

  it("does not count router prefetches", () => {
    expect(
      unstable_doesMiddlewareMatch({
        config,
        nextConfig: {},
        url: "/pricing",
        headers: { "next-router-prefetch": "1" },
      }),
    ).toBe(false);
  });

  it("fails open when an accepted visit cannot be hashed", async () => {
    process.env.ANALYTICS_ID_SECRET = "";
    process.env.ANONYMOUS_ID_SECRET = " ";
    process.env.BETTER_AUTH_SECRET = "";
    query.mockReset();
    const pending: Promise<unknown>[] = [];
    vi.spyOn(console, "error").mockImplementation(() => undefined);
    const request = new NextRequest("https://ask-the-ref.com/pricing", {
      headers: {
        cookie:
          "asktheref_analytics_consent=accepted; asktheref_analytics_visitor=test-token",
        "user-agent":
          "Mozilla/5.0 AppleWebKit/537.36 Chrome/140.0 Safari/537.36",
      },
    });

    const response = await proxy(request, {
      waitUntil(promise: Promise<unknown>) {
        pending.push(promise);
      },
    } as never);
    await Promise.all(pending);

    expect(response?.status).toBe(200);
    expect(query).not.toHaveBeenCalled();
    vi.restoreAllMocks();
    delete process.env.ANALYTICS_ID_SECRET;
    delete process.env.ANONYMOUS_ID_SECRET;
    delete process.env.BETTER_AUTH_SECRET;
  });
});
