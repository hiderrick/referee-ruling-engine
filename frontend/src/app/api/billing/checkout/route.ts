import { NextRequest, NextResponse } from "next/server";
import { auth } from "@/lib/auth";
import {
  billingSummaryForUser,
  customerIdForUser,
  getStripe,
  priceIdForTier,
  saveCustomer,
} from "@/lib/billing";

export const runtime = "nodejs";

export async function POST(request: NextRequest) {
  const session = await auth.api.getSession({ headers: request.headers });
  if (!session?.user) {
    return NextResponse.json(
      { detail: "Sign in before choosing a paid plan." },
      { status: 401 },
    );
  }
  const body = (await request.json().catch(() => null)) as { tier?: unknown } | null;
  if (body?.tier !== "basic" && body?.tier !== "premium") {
    return NextResponse.json({ detail: "Unknown subscription tier." }, { status: 400 });
  }

  const current = await billingSummaryForUser(session.user.id);
  const reusableStatuses = new Set(["canceled", "incomplete_expired"]);
  if (
    current.subscriptionStatus &&
    !reusableStatuses.has(current.subscriptionStatus)
  ) {
    return NextResponse.json(
      { detail: "Manage your existing subscription in the billing portal." },
      { status: 409 },
    );
  }

  const stripe = getStripe();
  let customerId = await customerIdForUser(session.user.id);
  if (!customerId) {
    const customer = await stripe.customers.create({
      email: session.user.email,
      name: session.user.name,
      metadata: { userId: session.user.id },
    });
    customerId = customer.id;
    await saveCustomer(session.user.id, customerId);
  }

  const existingSubscriptions = await stripe.subscriptions.list({
    customer: customerId,
    status: "all",
    limit: 10,
  });
  if (
    existingSubscriptions.data.some(
      (subscription) =>
        subscription.status !== "canceled" &&
        subscription.status !== "incomplete_expired",
    )
  ) {
    return NextResponse.json(
      { detail: "Manage your existing subscription in the billing portal." },
      { status: 409 },
    );
  }

  const origin = request.nextUrl.origin;
  const checkout = await stripe.checkout.sessions.create({
    mode: "subscription",
    customer: customerId,
    client_reference_id: session.user.id,
    line_items: [{ price: priceIdForTier(body.tier), quantity: 1 }],
    allow_promotion_codes: true,
    success_url: `${origin}/pricing?checkout=success`,
    cancel_url: `${origin}/pricing?checkout=cancelled`,
    metadata: { userId: session.user.id, tier: body.tier },
    subscription_data: {
      metadata: { userId: session.user.id, tier: body.tier },
    },
  });
  if (!checkout.url) {
    return NextResponse.json({ detail: "Stripe did not return a Checkout URL." }, { status: 502 });
  }
  return NextResponse.json({ url: checkout.url });
}
