import { beforeEach, describe, expect, it, vi } from "vitest";
import { MAX_BODY_BYTES } from "@/lib/body-limit";

const { handler } = vi.hoisted(() => ({ handler: vi.fn() }));
vi.mock("@/lib/auth", () => ({ auth: { handler } }));

import { POST } from "./route";

function signIn(body: string) {
  return new Request("https://ask-the-ref.com/api/auth/sign-in/email", {
    method: "POST",
    headers: { "content-type": "application/json" },
    body,
  });
}

describe("auth route", () => {
  beforeEach(() => {
    handler.mockReset().mockResolvedValue(new Response("ok"));
  });

  it("forwards a normal request to Better Auth", async () => {
    const response = await POST(signIn('{"email":"a@example.com"}'));
    expect(response.status).toBe(200);
    expect(await handler.mock.calls[0][0].json()).toEqual({ email: "a@example.com" });
  });

  it("rejects an oversized body before Better Auth parses it", async () => {
    const response = await POST(signIn("a".repeat(MAX_BODY_BYTES + 1)));
    expect(response.status).toBe(413);
    expect(handler).not.toHaveBeenCalled();
  });
});
