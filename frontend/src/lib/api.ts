import type { RulingResult, UsageStatus } from "./types";

/**
 * Real backend call — POST /api/v1/rulings (see MVP.md).
 * The base URL is configurable so the frontend can point at a local FastAPI
 * server in dev and the deployed API in production.
 */
export class RulingRequestError extends Error {
  constructor(
    message: string,
    public readonly status: number,
    public readonly code?: string,
    public readonly usage?: UsageStatus,
  ) {
    super(message);
  }
}

export async function requestRuling(question: string): Promise<RulingResult> {
  const controller = new AbortController();
  const timeout = window.setTimeout(() => controller.abort(), 20000);

  let res: Response;
  try {
    res = await fetch("/api/rulings", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question }),
      signal: controller.signal,
    });
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") {
      throw new Error("Backend request timed out after 20 seconds.");
    }
    throw new Error("Could not connect to the backend API.");
  } finally {
    window.clearTimeout(timeout);
  }

  if (!res.ok) {
    let detail = "";
    let code: string | undefined;
    let usage: UsageStatus | undefined;
    try {
      const body = (await res.json()) as {
        detail?: unknown;
        code?: string;
        usage?: UsageStatus;
      };
      detail = typeof body.detail === "string" ? `: ${body.detail}` : "";
      code = body.code;
      usage = body.usage;
    } catch {
      // Keep the original status-only error if the response is not JSON.
    }
    throw new RulingRequestError(
      `Ruling request failed (${res.status})${detail}`,
      res.status,
      code,
      usage,
    );
  }

  return (await res.json()) as RulingResult;
}
