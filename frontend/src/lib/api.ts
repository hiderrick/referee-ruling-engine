import type { Ruling } from "./types";

/**
 * Real backend call — POST /api/v1/rulings (see MVP.md).
 * The base URL is configurable so the frontend can point at a local FastAPI
 * server in dev and the deployed API in production.
 */
const API_BASE = process.env.NEXT_PUBLIC_API_BASE_URL ?? "";

export async function requestRuling(question: string): Promise<Ruling> {
  const controller = new AbortController();
  const timeout = window.setTimeout(() => controller.abort(), 20000);

  let res: Response;
  try {
    res = await fetch(`${API_BASE}/api/v1/rulings`, {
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
    try {
      const body = (await res.json()) as { detail?: unknown };
      detail = typeof body.detail === "string" ? `: ${body.detail}` : "";
    } catch {
      // Keep the original status-only error if the response is not JSON.
    }
    throw new Error(`Ruling request failed (${res.status})${detail}`);
  }

  return (await res.json()) as Ruling;
}
