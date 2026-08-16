import { NextRequest, NextResponse } from "next/server";
import {
  completePrompt,
  failPrompt,
  QuotaExceededError,
  reservePrompt,
  resolveRequestActor,
  setAnonymousCookie,
} from "@/lib/usage";

export const runtime = "nodejs";

function jsonWithVisitor(
  body: unknown,
  init: ResponseInit,
  visitorCookie: string | null,
): NextResponse {
  const response = NextResponse.json(body, init);
  setAnonymousCookie(response, visitorCookie);
  return response;
}

export async function POST(request: NextRequest) {
  let payload: { question?: unknown };
  try {
    payload = await request.json();
  } catch {
    return NextResponse.json({ detail: "Request body must be valid JSON." }, { status: 400 });
  }
  const question = typeof payload.question === "string" ? payload.question.trim() : "";
  if (question.length < 4 || question.length > 4000) {
    return NextResponse.json(
      { detail: "Question must be between 4 and 4000 characters." },
      { status: 422 },
    );
  }

  const actor = await resolveRequestActor(request);
  let reservation;
  try {
    reservation = await reservePrompt(actor);
  } catch (error) {
    if (error instanceof QuotaExceededError) {
      return jsonWithVisitor(
        {
          detail: "Prompt limit reached.",
          code: "quota_exceeded",
          usage: error.usage,
        },
        { status: 429 },
        actor.anonymousCookie,
      );
    }
    throw error;
  }

  const backendUrl = process.env.RULING_API_BASE_URL;
  if (!backendUrl) {
    await failPrompt(reservation.attemptId);
    return jsonWithVisitor(
      { detail: "Ruling service is not configured." },
      { status: 503 },
      actor.anonymousCookie,
    );
  }

  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 30_000);
  try {
    const headers: HeadersInit = { "Content-Type": "application/json" };
    if (process.env.RULING_API_INTERNAL_SECRET) {
      headers["x-ruling-api-key"] = process.env.RULING_API_INTERNAL_SECRET;
    }
    const upstream = await fetch(
      `${backendUrl.replace(/\/$/, "")}/api/v1/rulings`,
      {
        method: "POST",
        headers,
        body: JSON.stringify({
          question,
          review_mode: actor.tier === "premium" ? "enhanced" : "standard",
        }),
        cache: "no-store",
        signal: controller.signal,
      },
    );
    const responseBody = await upstream.json().catch(() => ({
      detail: "Ruling service returned an invalid response.",
    }));
    if (!upstream.ok) {
      await failPrompt(reservation.attemptId);
      return jsonWithVisitor(
        responseBody,
        { status: upstream.status },
        actor.anonymousCookie,
      );
    }
    await completePrompt(reservation.attemptId);
    return jsonWithVisitor(
      { ...responseBody, usage: reservation.usage },
      { status: 200 },
      actor.anonymousCookie,
    );
  } catch (error) {
    await failPrompt(reservation.attemptId);
    const timedOut = error instanceof DOMException && error.name === "AbortError";
    return jsonWithVisitor(
      {
        detail: timedOut
          ? "Ruling service timed out. Your prompt was not charged."
          : "Could not connect to the ruling service. Your prompt was not charged.",
      },
      { status: 503 },
      actor.anonymousCookie,
    );
  } finally {
    clearTimeout(timeout);
  }
}
