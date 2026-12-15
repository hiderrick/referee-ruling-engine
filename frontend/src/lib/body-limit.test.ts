import { describe, expect, it, vi } from "vitest";
import { limitBody, MAX_BODY_BYTES } from "./body-limit";

const url = "https://ask-the-ref.com/api/auth/sign-in/email";

function post(body: BodyInit | null, headers: Record<string, string> = {}) {
  return new Request(url, { method: "POST", headers, body, duplex: "half" } as RequestInit);
}

/** A chunked upload: no Content-Length, and it never ends on its own. */
function endlessBody() {
  const cancel = vi.fn();
  const stream = new ReadableStream({
    pull: (controller) => controller.enqueue(new Uint8Array(16 * 1024)),
    cancel,
  });
  return { stream, cancel };
}

describe("limitBody", () => {
  it("passes a normal request through intact", async () => {
    const headers = {
      "content-type": "application/json",
      cookie: "session=abc",
      origin: "https://ask-the-ref.com",
    };
    const limited = await limitBody(post(JSON.stringify({ email: "a@example.com" }), headers));

    expect(limited?.url).toBe(url);
    expect(limited?.method).toBe("POST");
    expect(Object.fromEntries(limited!.headers)).toEqual(headers);
    expect(await limited?.json()).toEqual({ email: "a@example.com" });
  });

  it("accepts a body exactly at the limit and rejects one byte more", async () => {
    expect(await limitBody(post("a".repeat(MAX_BODY_BYTES)))).not.toBeNull();
    expect(await limitBody(post("a".repeat(MAX_BODY_BYTES + 1)))).toBeNull();
  });

  it("stops reading a chunked body once it passes the limit", async () => {
    const { stream, cancel } = endlessBody();
    expect(await limitBody(post(stream))).toBeNull();
    expect(cancel).toHaveBeenCalled();
  });

  it("rejects an oversized Content-Length without reading the body", async () => {
    const request = post("{}", { "content-length": String(MAX_BODY_BYTES + 1) });
    expect(await limitBody(request)).toBeNull();
    expect(request.bodyUsed).toBe(false);
  });

  it("leaves a request without a body alone", async () => {
    const request = post(null);
    expect(await limitBody(request)).toBe(request);
  });

  it("works on the Proxy that Next.js passes to route handlers", async () => {
    const request = new Proxy(post('{"ok":true}'), {
      get(target, property) {
        const value = Reflect.get(target, property, target);
        return typeof value === "function" ? value.bind(target) : value;
      },
    });
    expect(await (await limitBody(request))?.json()).toEqual({ ok: true });
  });
});
