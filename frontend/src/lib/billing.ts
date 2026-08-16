import Stripe from "stripe";
import { db } from "@/lib/db";
import type { PlanTier } from "@/lib/usage";

let stripeClient: Stripe | undefined;

export function getStripe(): Stripe {
  const secretKey = process.env.STRIPE_SECRET_KEY;
  if (!secretKey) throw new Error("STRIPE_SECRET_KEY is not configured.");
  stripeClient ??= new Stripe(secretKey);
  return stripeClient;
}

export function priceIdForTier(tier: "basic" | "premium"): string {
  const priceId =
    tier === "basic"
      ? process.env.STRIPE_BASIC_PRICE_ID
      : process.env.STRIPE_PREMIUM_PRICE_ID;
  if (!priceId) {
    throw new Error(`Stripe price for ${tier} is not configured.`);
  }
  return priceId;
}

export function tierForPriceId(priceId: string): "basic" | "premium" | null {
  if (priceId && priceId === process.env.STRIPE_BASIC_PRICE_ID) return "basic";
  if (priceId && priceId === process.env.STRIPE_PREMIUM_PRICE_ID)
    return "premium";
  return null;
}

function objectId(value: string | { id: string } | null): string | null {
  if (!value) return null;
  return typeof value === "string" ? value : value.id;
}

export async function customerIdForUser(userId: string): Promise<string | null> {
  const result = await db.query<{ stripe_customer_id: string }>(
    "SELECT stripe_customer_id FROM billing_customers WHERE user_id = $1",
    [userId],
  );
  return result.rows[0]?.stripe_customer_id ?? null;
}

export async function saveCustomer(
  userId: string,
  stripeCustomerId: string,
): Promise<void> {
  await db.query(
    `INSERT INTO billing_customers (user_id, stripe_customer_id)
         VALUES ($1, $2)
     ON CONFLICT (user_id) DO UPDATE
         SET stripe_customer_id = EXCLUDED.stripe_customer_id, updated_at = now()`,
    [userId, stripeCustomerId],
  );
}

async function userIdForCustomer(customerId: string): Promise<string | null> {
  const result = await db.query<{ user_id: string }>(
    "SELECT user_id FROM billing_customers WHERE stripe_customer_id = $1",
    [customerId],
  );
  return result.rows[0]?.user_id ?? null;
}

export async function syncSubscription(
  subscription: Stripe.Subscription,
  userIdHint?: string | null,
  eventCreated?: number,
): Promise<void> {
  const customerId = objectId(subscription.customer);
  if (!customerId) throw new Error("Subscription is missing a customer.");
  const userId =
    userIdHint ??
    subscription.metadata.userId ??
    (await userIdForCustomer(customerId));
  if (!userId) throw new Error("Could not map Stripe subscription to a user.");

  await saveCustomer(userId, customerId);
  const item = subscription.items.data[0];
  const priceId = item?.price.id;
  const tier = priceId ? tierForPriceId(priceId) : null;
  if (!item || !priceId || !tier) {
    throw new Error(`Subscription ${subscription.id} has an unknown price.`);
  }

  await db.query(
    `INSERT INTO billing_subscriptions (
        user_id, stripe_subscription_id, stripe_price_id, tier, status,
        current_period_start, current_period_end, cancel_at_period_end,
        stripe_event_created_at
     ) VALUES ($1, $2, $3, $4, $5, to_timestamp($6), to_timestamp($7), $8, to_timestamp($9))
     ON CONFLICT (user_id) DO UPDATE SET
        stripe_subscription_id = EXCLUDED.stripe_subscription_id,
        stripe_price_id = EXCLUDED.stripe_price_id,
        tier = EXCLUDED.tier,
        status = EXCLUDED.status,
        current_period_start = EXCLUDED.current_period_start,
        current_period_end = EXCLUDED.current_period_end,
        cancel_at_period_end = EXCLUDED.cancel_at_period_end,
        stripe_event_created_at = EXCLUDED.stripe_event_created_at,
        updated_at = now()
     WHERE billing_subscriptions.stripe_event_created_at IS NULL
        OR billing_subscriptions.stripe_event_created_at <= EXCLUDED.stripe_event_created_at`,
    [
      userId,
      subscription.id,
      priceId,
      tier,
      subscription.status,
      item.current_period_start,
      item.current_period_end,
      subscription.cancel_at_period_end,
      eventCreated ?? Math.floor(Date.now() / 1000),
    ],
  );
}

export interface BillingSummary {
  tier: PlanTier;
  subscriptionStatus: string | null;
  currentPeriodEnd: string | null;
  cancelAtPeriodEnd: boolean;
  hasBillingAccount: boolean;
}

export async function billingSummaryForUser(
  userId: string,
): Promise<BillingSummary> {
  const result = await db.query<{
    tier: "basic" | "premium" | null;
    status: string | null;
    current_period_end: Date | null;
    cancel_at_period_end: boolean | null;
    stripe_customer_id: string | null;
  }>(
    `SELECT bs.tier, bs.status, bs.current_period_end, bs.cancel_at_period_end,
            bc.stripe_customer_id
       FROM billing_customers bc
       LEFT JOIN billing_subscriptions bs ON bs.user_id = bc.user_id
      WHERE bc.user_id = $1`,
    [userId],
  );
  const row = result.rows[0];
  const active = row?.status === "active" || row?.status === "trialing";
  return {
    tier: active && row?.tier ? row.tier : "free",
    subscriptionStatus: row?.status ?? null,
    currentPeriodEnd: row?.current_period_end?.toISOString() ?? null,
    cancelAtPeriodEnd: row?.cancel_at_period_end ?? false,
    hasBillingAccount: Boolean(row?.stripe_customer_id),
  };
}

export async function processStripeEvent(event: Stripe.Event): Promise<void> {
  const seen = await db.query("SELECT 1 FROM stripe_events WHERE event_id = $1", [
    event.id,
  ]);
  if (seen.rowCount) return;

  if (event.type === "checkout.session.completed") {
    const session = event.data.object as Stripe.Checkout.Session;
    const customerId = objectId(session.customer);
    const userId = session.metadata?.userId;
    if (!customerId || !userId) {
      throw new Error("Checkout Session is missing user or customer metadata.");
    }
    await saveCustomer(userId, customerId);
    const subscriptionId = objectId(session.subscription);
    if (subscriptionId) {
      const subscription = await getStripe().subscriptions.retrieve(subscriptionId);
      await syncSubscription(subscription, userId, event.created);
    }
  } else if (
    event.type === "customer.subscription.created" ||
    event.type === "customer.subscription.updated" ||
    event.type === "customer.subscription.deleted"
  ) {
    await syncSubscription(
      event.data.object as Stripe.Subscription,
      null,
      event.created,
    );
  } else if (event.type === "invoice.payment_failed") {
    const invoice = event.data.object as Stripe.Invoice;
    const subscriptionValue = invoice.parent?.subscription_details?.subscription;
    const subscriptionId = subscriptionValue
      ? objectId(subscriptionValue)
      : null;
    if (subscriptionId) {
      const subscription = await getStripe().subscriptions.retrieve(subscriptionId);
      await syncSubscription(subscription, null, event.created);
    }
  }

  await db.query(
    `INSERT INTO stripe_events (event_id, event_type)
         VALUES ($1, $2)
     ON CONFLICT (event_id) DO NOTHING`,
    [event.id, event.type],
  );
}
