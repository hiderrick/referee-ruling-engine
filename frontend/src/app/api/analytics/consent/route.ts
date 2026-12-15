import { NextRequest, NextResponse } from "next/server";
import { isSameOriginAnalyticsRequest } from "@/lib/analytics-request";
import {
  ANALYTICS_CONSENT_COOKIE,
  ANALYTICS_COOKIE_MAX_AGE,
  ANALYTICS_VISITOR_COOKIE,
  newAnalyticsVisitorToken,
} from "@/lib/analytics";
import { limitBody } from "@/lib/body-limit";

export const runtime = "nodejs";

export async function POST(request: NextRequest) {
  const mediaType = request.headers
    .get("content-type")
    ?.split(";", 1)[0]
    .trim()
    .toLowerCase();
  if (mediaType !== "application/json") {
    return NextResponse.json(
      { detail: "Content-Type must be application/json." },
      { status: 415 },
    );
  }
  if (!isSameOriginAnalyticsRequest(request)) {
    return NextResponse.json({ detail: "Cross-origin request rejected." }, { status: 403 });
  }

  const limited = await limitBody(request);
  if (!limited) {
    return NextResponse.json({ detail: "Request body is too large." }, { status: 413 });
  }
  const body = await limited.json().catch(() => null);
  const choice = body?.choice;
  if (choice !== "accepted" && choice !== "declined") {
    return NextResponse.json({ detail: "Invalid analytics choice." }, { status: 400 });
  }

  const response = NextResponse.json({ choice });
  response.cookies.set(ANALYTICS_CONSENT_COOKIE, choice, {
    httpOnly: false,
    secure: process.env.NODE_ENV === "production",
    sameSite: "lax",
    maxAge: ANALYTICS_COOKIE_MAX_AGE,
    path: "/",
  });

  if (choice === "declined") {
    response.cookies.delete(ANALYTICS_VISITOR_COOKIE);
    return response;
  }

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

  return response;
}
