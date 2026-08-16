import { NextRequest, NextResponse } from "next/server";
import { getStripe, processStripeEvent } from "@/lib/billing";

export const runtime = "nodejs";

export async function POST(request: NextRequest) {
  const signature = request.headers.get("stripe-signature");
  const webhookSecret = process.env.STRIPE_WEBHOOK_SECRET;
  if (!signature || !webhookSecret) {
    return NextResponse.json(
      { detail: "Stripe webhook is not configured." },
      { status: 400 },
    );
  }

  let event;
  try {
    event = getStripe().webhooks.constructEvent(
      await request.text(),
      signature,
      webhookSecret,
    );
  } catch {
    return NextResponse.json({ detail: "Invalid webhook signature." }, { status: 400 });
  }

  try {
    await processStripeEvent(event);
  } catch (error) {
    console.error("Stripe webhook processing failed", error);
    return NextResponse.json({ detail: "Webhook processing failed." }, { status: 500 });
  }
  return NextResponse.json({ received: true });
}
