import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { NextRequest } from "next/server";
import { unstable_doesMiddlewareMatch } from "next/experimental/testing/server";

const { query } = vi.hoisted(() => ({ query: vi.fn() }));
vi.mock("@/lib/db", () => ({ db: { query } }));

import { config, proxy } from "./proxy";

const humanUserAgent =
  "Mozilla/5.0 AppleWebKit/537.36 Chrome/140.0 Safari/537.36";

async function runProxy(request: NextRequest) {
  const pending: Promise<unknown>[] = [];
  const response = await proxy(request, {
    waitUntil(promise: Promise<unknown>) {
      pending.push(promise);
    },
  } as never);
  await Promise.all(pending);
  return response;
}

describe("analytics proxy matcher", () => {
  beforeEach(() => {
    query.mockReset().mockResolvedValue({ rows: [], rowCount: 1 });
  });

  afterEach(() => {
    vi.restoreAllMocks();
    delete process.env.ANALYTICS_ID_SECRET;
    delete process.env.ANONYMOUS_ID_SECRET;
    delete process.env.BETTER_AUTH_SECRET;
  });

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

  it.each([
    ["without a saved choice", undefined],
    ["after declining", "asktheref_analytics_consent=declined"],
  ])("records an anonymous human visit %s", async (_label, cookie) => {
    const request = new NextRequest("https://ask-the-ref.com/pricing?campaign=private", {
      headers: {
        ...(cookie ? { cookie } : {}),
        "user-agent": humanUserAgent,
      },
    });

    await runProxy(request);

    expect(query).toHaveBeenCalledOnce();
    expect(query).toHaveBeenCalledWith(expect.stringContaining("is_automated"), [
      "/pricing",
      null,
      false,
    ]);
  });

  it("records one identified visit after consent", async () => {
    process.env.ANALYTICS_ID_SECRET = "test-analytics-secret";
    const request = new NextRequest("https://ask-the-ref.com/pricing", {
      headers: {
        cookie:
          "asktheref_analytics_consent=accepted; asktheref_analytics_visitor=test-token",
        "user-agent": humanUserAgent,
      },
    });

    await runProxy(request);

    expect(query).toHaveBeenCalledOnce();
    expect(query).toHaveBeenCalledWith(expect.stringContaining("is_automated"), [
      "/pricing",
      expect.stringMatching(/^[a-f0-9]{64}$/),
      false,
    ]);
  });

  it("classifies automated traffic separately", async () => {
    const request = new NextRequest("https://ask-the-ref.com/pricing", {
      headers: { "user-agent": "Googlebot/2.1" },
    });

    await runProxy(request);

    expect(query).toHaveBeenCalledOnce();
    expect(query).toHaveBeenCalledWith(expect.stringContaining("is_automated"), [
      "/pricing",
      null,
      true,
    ]);
  });

  it("fails open when an accepted visit cannot be hashed", async () => {
    process.env.ANALYTICS_ID_SECRET = "";
    process.env.ANONYMOUS_ID_SECRET = " ";
    process.env.BETTER_AUTH_SECRET = "";
    vi.spyOn(console, "error").mockImplementation(() => undefined);
    const request = new NextRequest("https://ask-the-ref.com/pricing", {
      headers: {
        cookie:
          "asktheref_analytics_consent=accepted; asktheref_analytics_visitor=test-token",
        "user-agent": humanUserAgent,
      },
    });

    const response = await runProxy(request);

    expect(response?.status).toBe(200);
    expect(query).toHaveBeenCalledOnce();
    expect(query).toHaveBeenCalledWith(expect.stringContaining("is_automated"), [
      "/pricing",
      null,
      false,
    ]);
  });
});
