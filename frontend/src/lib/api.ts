import type { Ruling } from "./types";

/**
 * Real backend call — POST /api/v1/rulings (see MVP.md).
 * The base URL is configurable so the frontend can point at a local FastAPI
 * server in dev and the deployed API in production.
 */
const API_BASE = process.env.NEXT_PUBLIC_API_BASE_URL ?? "";

export async function requestRuling(question: string): Promise<Ruling> {
  const res = await fetch(`${API_BASE}/api/v1/rulings`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question }),
  });

  if (!res.ok) {
    throw new Error(`Ruling request failed (${res.status})`);
  }

  return (await res.json()) as Ruling;
}
