import type Stripe from "stripe";
import { beforeEach, describe, expect, it, vi } from "vitest";

const { query } = vi.hoisted(() => ({ query: vi.fn() }));

vi.mock("@/lib/db", () => ({ db: { query } }));

import { syncSubscription, tierForPriceId } from "./billing";

function subscription(priceId: string): Stripe.Subscription {
  return {
    id: "sub_test",
    customer: "cus_test",
    status: "active",
    cancel_at_period_end: false,
    metadata: { userId: "user-test" },
    items: {
      data: [
        {
          price: { id: priceId },
          current_period_start: 1_786_600_000,
          current_period_end: 1_789_200_000,
        },
      ],
    },
  } as unknown as Stripe.Subscription;
}

describe("Stripe subscription synchronization", () => {
  beforeEach(() => {
    process.env.STRIPE_BASIC_PRICE_ID = "price_basic_test";
    process.env.STRIPE_PREMIUM_PRICE_ID = "price_premium_test";
    query.mockReset().mockResolvedValue({ rows: [], rowCount: 1 });
  });

  it("maps only configured server-side prices to entitlements", () => {
    expect(tierForPriceId("price_basic_test")).toBe("basic");
    expect(tierForPriceId("price_premium_test")).toBe("premium");
    expect(tierForPriceId("price_client_supplied")).toBeNull();
  });

  it("guards subscription upserts against delayed older Stripe events", async () => {
    await syncSubscription(
      subscription("price_premium_test"),
      "user-test",
      1_786_641_500,
    );

    expect(query).toHaveBeenCalledTimes(2);
    const [statement, values] = query.mock.calls[1] as [string, unknown[]];
    expect(statement).toContain(
      "billing_subscriptions.stripe_event_created_at <= EXCLUDED.stripe_event_created_at",
    );
    expect(values[3]).toBe("premium");
    expect(values[8]).toBe(1_786_641_500);
  });
});
