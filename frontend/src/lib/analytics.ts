import { createHmac, randomBytes } from "node:crypto";
import { db } from "@/lib/db";
export {
  ANALYTICS_CONSENT_COOKIE,
  ANALYTICS_COOKIE_MAX_AGE,
  ANALYTICS_VISITOR_COOKIE,
} from "@/lib/analytics-constants";

function analyticsSecret(): string {
  const secret = [
    process.env.ANALYTICS_ID_SECRET,
    process.env.ANONYMOUS_ID_SECRET,
    process.env.BETTER_AUTH_SECRET,
  ].find((value) => value?.trim());
  if (!secret) {
    throw new Error(
      "ANALYTICS_ID_SECRET, ANONYMOUS_ID_SECRET, or BETTER_AUTH_SECRET is required.",
    );
  }
  return secret;
}

export function newAnalyticsVisitorToken(): string {
  return randomBytes(32).toString("base64url");
}

export function analyticsVisitorHash(rawToken: string): string {
  return createHmac("sha256", analyticsSecret())
    .update(`analytics:${rawToken}`)
    .digest("hex");
}

export function normalizeTrackedPath(path: unknown): string | null {
  if (typeof path !== "string") return null;
  const trimmed = path.trim();
  if (
    !trimmed.startsWith("/") ||
    trimmed.startsWith("//") ||
    trimmed.length > 2048
  ) {
    return null;
  }
  try {
    const url = new URL(trimmed, "https://ask-the-ref.invalid");
    return url.pathname;
  } catch {
    return null;
  }
}

export function isTrackableAnalyticsPath(path: string): boolean {
  return !(
    path === "/admin" ||
    path.startsWith("/admin/") ||
    path === "/api" ||
    path.startsWith("/api/") ||
    path === "/_next" ||
    path.startsWith("/_next/")
  );
}

export async function recordVisit(
  path: string,
  visitorHash: string | null,
  isAutomated: boolean,
): Promise<void> {
  await db.query(
    `INSERT INTO visit_events (path, visitor_hash, is_automated) VALUES ($1, $2, $3)`,
    [path, visitorHash, isAutomated],
  );
}

export async function recordConsentedVisit(
  path: string,
  rawVisitorToken: string,
): Promise<void> {
  await recordVisit(path, analyticsVisitorHash(rawVisitorToken), false);
}
