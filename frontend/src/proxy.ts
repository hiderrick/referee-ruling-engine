import { NextResponse } from "next/server";
import type { NextProxy } from "next/server";
import { isAutomatedVisitor } from "@/lib/analytics-classifier";
import {
  ANALYTICS_CONSENT_COOKIE,
  ANALYTICS_COOKIE_MAX_AGE,
  ANALYTICS_VISITOR_COOKIE,
  newAnalyticsVisitorToken,
  normalizeTrackedPath,
  recordConsentedVisit,
  recordVisit,
} from "@/lib/analytics";

export const proxy: NextProxy = (request, event) => {
  if (request.method !== "GET") return NextResponse.next();

  const path = normalizeTrackedPath(
    `${request.nextUrl.pathname}${request.nextUrl.search}`,
  );
  if (!path) return NextResponse.next();

  const automated = isAutomatedVisitor(request.headers.get("user-agent"));
  const response = NextResponse.next();

  if (automated) {
    event.waitUntil(
      recordVisit(path, null, true).catch((error) =>
        console.error("Could not record automated visit.", error),
      ),
    );
    return response;
  }

  if (request.cookies.get(ANALYTICS_CONSENT_COOKIE)?.value === "accepted") {
    const existingToken = request.cookies.get(ANALYTICS_VISITOR_COOKIE)?.value;
    const rawToken = existingToken ?? newAnalyticsVisitorToken();
    if (!existingToken) {
      response.cookies.set(ANALYTICS_VISITOR_COOKIE, rawToken, {
        httpOnly: true,
        secure: process.env.NODE_ENV === "production",
        sameSite: "lax",
        maxAge: ANALYTICS_COOKIE_MAX_AGE,
        path: "/",
      });
    }
    event.waitUntil(
      recordConsentedVisit(path, rawToken).catch(
        async (error) => {
          console.error("Could not identify consenting analytics visitor.", error);
          await recordVisit(path, null, false).catch((fallbackError) =>
            console.error("Could not record anonymous analytics visit.", fallbackError),
          );
        },
      ),
    );
    return response;
  }

  event.waitUntil(
    recordVisit(path, null, false).catch((error) =>
      console.error("Could not record anonymous analytics visit.", error),
    ),
  );
  return response;
};

export const config = {
  matcher: [
    {
      source:
        "/((?!api|admin|_next/static|_next/image|favicon.ico|robots.txt|sitemap.xml|.*\\.[a-zA-Z0-9]+$).*)",
      missing: [
        { type: "header", key: "next-router-prefetch" },
        { type: "header", key: "purpose", value: "prefetch" },
      ],
    },
  ],
};
