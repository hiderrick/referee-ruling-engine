import { NextRequest, NextResponse } from "next/server";
import { billingSummaryForUser } from "@/lib/billing";
import {
  getUsageStatus,
  resolveRequestActor,
  setAnonymousCookie,
} from "@/lib/usage";

export const runtime = "nodejs";

export async function GET(request: NextRequest) {
  const actor = await resolveRequestActor(request);
  const usage = await getUsageStatus(actor);
  const billing = actor.userId
    ? await billingSummaryForUser(actor.userId)
    : {
        tier: "free" as const,
        subscriptionStatus: null,
        currentPeriodEnd: null,
        cancelAtPeriodEnd: false,
        hasBillingAccount: false,
      };
  const response = NextResponse.json({
    authenticated: Boolean(actor.userId),
    usage,
    billing,
  });
  setAnonymousCookie(response, actor.anonymousCookie);
  return response;
}
