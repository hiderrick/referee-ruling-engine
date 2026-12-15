import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { NextRequest } from "next/server";
import { MAX_BODY_BYTES } from "@/lib/body-limit";

const { query } = vi.hoisted(() => ({ query: vi.fn() }));
vi.mock("@/lib/db", () => ({ db: { query } }));

import { POST } from "./route";

function consentRequest(
  headers: Record<string, string>,
  body = JSON.stringify({ choice: "accepted" }),
) {
  return new NextRequest("https://ask-the-ref.com/api/analytics/consent", {
    method: "POST",
    headers,
    body,
  });
}

const validHeaders = {
  "content-type": "application/json",
  origin: "https://ask-the-ref.com",
  "sec-fetch-site": "same-origin",
  "user-agent": "Mozilla/5.0 AppleWebKit/537.36 Chrome/140.0 Safari/537.36",
};

describe("analytics consent route", () => {
  beforeEach(() => {
    query.mockReset().mockResolvedValue({ rows: [], rowCount: 1 });
    process.env.BETTER_AUTH_URL = "https://ask-the-ref.com";
    process.env.BETTER_AUTH_SECRET = "test-auth-secret";
  });

  afterEach(() => {
    vi.restoreAllMocks();
    delete process.env.BETTER_AUTH_URL;
    delete process.env.BETTER_AUTH_SECRET;
    delete process.env.ANALYTICS_ID_SECRET;
    delete process.env.ANONYMOUS_ID_SECRET;
  });

  it("accepts a same-origin JSON choice", async () => {
    const response = await POST(consentRequest(validHeaders));
    expect(response.status).toBe(200);
    expect(response.headers.get("set-cookie")).toContain("asktheref_analytics_consent=accepted");
    expect(query).not.toHaveBeenCalled();
  });

  it("rejects a cross-origin request before setting cookies", async () => {
    const response = await POST(
      consentRequest({ ...validHeaders, origin: "https://attacker.example" }),
    );
    expect(response.status).toBe(403);
    expect(response.headers.get("set-cookie")).toBeNull();
    expect(query).not.toHaveBeenCalled();
  });

  it("rejects a non-JSON request before setting cookies", async () => {
    const response = await POST(
      consentRequest({ ...validHeaders, "content-type": "text/plain" }),
    );
    expect(response.status).toBe(415);
    expect(response.headers.get("set-cookie")).toBeNull();
    expect(query).not.toHaveBeenCalled();
  });

  it("rejects an oversized body before setting cookies", async () => {
    const response = await POST(consentRequest(validHeaders, "a".repeat(MAX_BODY_BYTES + 1)));
    expect(response.status).toBe(413);
    expect(response.headers.get("set-cookie")).toBeNull();
    expect(query).not.toHaveBeenCalled();
  });

  it("does not require an analytics hash secret to save consent", async () => {
    process.env.ANALYTICS_ID_SECRET = "";
    process.env.ANONYMOUS_ID_SECRET = " ";
    process.env.BETTER_AUTH_SECRET = "";
    vi.spyOn(console, "error").mockImplementation(() => undefined);

    const response = await POST(consentRequest(validHeaders));
    expect(response.status).toBe(200);
    expect(response.headers.get("set-cookie")).toContain("asktheref_analytics_consent=accepted");
    expect(query).not.toHaveBeenCalled();
  });
});
