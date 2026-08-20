import type { NextRequest } from "next/server";

export function isSameOriginAnalyticsRequest(request: NextRequest): boolean {
  const origin = request.headers.get("origin");
  const fetchSite = request.headers.get("sec-fetch-site");
  if (!origin || (fetchSite && fetchSite !== "same-origin")) return false;

  const allowedOrigins = new Set([request.nextUrl.origin]);
  const configuredOrigin = process.env.BETTER_AUTH_URL;
  if (configuredOrigin) {
    try {
      allowedOrigins.add(new URL(configuredOrigin).origin);
    } catch {
      // The app's startup validation is responsible for malformed config.
    }
  }
  return allowedOrigins.has(origin);
}
