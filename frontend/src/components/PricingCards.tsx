"use client";

import Link from "next/link";
import { Check, LoaderCircle } from "lucide-react";
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { authClient } from "@/lib/auth-client";
import type { AccountStatus, PlanTier } from "@/lib/types";

const plans: Array<{
  tier: PlanTier;
  name: string;
  price: string;
  cadence: string;
  description: string;
  features: string[];
  color: string;
}> = [
  {
    tier: "free",
    name: "Open Gym",
    price: "$0",
    cadence: "forever",
    description: "For the occasional close call.",
    features: ["1 ruling every rolling hour", "Official-rule citations", "No account required"],
    color: "bg-paper",
  },
  {
    tier: "basic",
    name: "Rotation",
    price: "$3.99",
    cadence: "per month",
    description: "For fans who stay for the whole game.",
    features: ["10 rulings per UTC day", "Official-rule citations", "Manage or cancel in Stripe"],
    color: "bg-whistle",
  },
  {
    tier: "premium",
    name: "Replay Center",
    price: "$5.99",
    cadence: "per month",
    description: "For every angle, every night.",
    features: ["Unlimited daily rulings", "Extra evidence-verification pass", "Same trusted model and rulebook"],
    color: "bg-orange text-white",
  },
];

export function PricingCards() {
  const router = useRouter();
  const { data: session, isPending: sessionPending } = authClient.useSession();
  const [status, setStatus] = useState<AccountStatus | null>(null);
  const [pendingTier, setPendingTier] = useState<PlanTier | "portal" | null>(null);
  const [error, setError] = useState("");
  const [checkoutMessage, setCheckoutMessage] = useState("");

  useEffect(() => {
    let cancelled = false;
    let attempts = 0;
    const checkout = new URLSearchParams(window.location.search).get("checkout");

    async function load() {
      const response = await fetch("/api/account/status", { cache: "no-store" });
      if (!response.ok || cancelled) return;
      const next = (await response.json()) as AccountStatus;
      setStatus(next);
      attempts += 1;
      if (checkout === "success" && next.usage.tier === "free" && attempts < 10) {
        setCheckoutMessage("Payment received. Activating your plan…");
        window.setTimeout(load, 1000);
      } else if (checkout === "success" && next.usage.tier !== "free") {
        setCheckoutMessage("Your paid plan is active.");
      } else if (checkout === "cancelled") {
        setCheckoutMessage("Checkout cancelled. No charge was made.");
      }
    }
    load().catch(() => setError("Could not load plan status."));
    return () => {
      cancelled = true;
    };
  }, [session?.user.id]);

  async function postForRedirect(path: string, body?: object) {
    const response = await fetch(path, {
      method: "POST",
      headers: body ? { "Content-Type": "application/json" } : undefined,
      body: body ? JSON.stringify(body) : undefined,
    });
    const payload = (await response.json().catch(() => ({}))) as {
      url?: string;
      detail?: string;
    };
    if (!response.ok || !payload.url) {
      throw new Error(payload.detail || "Billing request failed.");
    }
    window.location.assign(payload.url);
  }

  async function choosePlan(tier: "basic" | "premium") {
    if (!session) {
      router.push("/sign-in?next=/pricing");
      return;
    }
    setPendingTier(tier);
    setError("");
    try {
      await postForRedirect("/api/billing/checkout", { tier });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not start Checkout.");
      setPendingTier(null);
    }
  }

  async function openPortal() {
    setPendingTier("portal");
    setError("");
    try {
      await postForRedirect("/api/billing/portal");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not open billing.");
      setPendingTier(null);
    }
  }

  const currentTier = status?.usage.tier ?? "free";
  const hasActiveSubscription = currentTier !== "free";

  return (
    <>
      {(checkoutMessage || error) && (
        <div
          role={error ? "alert" : "status"}
          className={`nb mx-auto mb-8 max-w-2xl p-4 text-center font-mono text-xs font-bold uppercase ${error ? "bg-foul/15" : "bg-whistle"}`}
        >
          {error || checkoutMessage}
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-3">
        {plans.map((plan) => {
          const current = currentTier === plan.tier;
          return (
            <article key={plan.tier} className={`nb-lg flex flex-col p-6 ${plan.color}`}>
              <p className="font-mono text-xs font-bold uppercase tracking-widest opacity-70">{plan.name}</p>
              <div className="mt-3 flex items-end gap-2">
                <span className="font-display text-5xl uppercase leading-none">{plan.price}</span>
                <span className="pb-1 font-mono text-[10px] font-bold uppercase opacity-70">{plan.cadence}</span>
              </div>
              <p className="mt-4 min-h-12 text-sm font-bold">{plan.description}</p>
              <ul className="mt-5 flex-1 space-y-3">
                {plan.features.map((feature) => (
                  <li key={feature} className="flex gap-2 text-sm">
                    <Check className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
                    <span>{feature}</span>
                  </li>
                ))}
              </ul>

              {plan.tier === "free" ? (
                <Link href="/" className="nb-btn mt-7 block bg-white px-4 py-3 text-center font-display text-xl uppercase text-ink">
                  {current ? "Current plan" : "Try a ruling"}
                </Link>
              ) : hasActiveSubscription ? (
                <button
                  type="button"
                  onClick={openPortal}
                  disabled={pendingTier !== null}
                  className="nb-btn mt-7 flex items-center justify-center gap-2 bg-white px-4 py-3 font-display text-xl uppercase text-ink"
                >
                  {pendingTier === "portal" && <LoaderCircle className="size-5 animate-spin" />}
                  {current ? "Manage plan" : "Change in portal"}
                </button>
              ) : (
                <button
                  type="button"
                  onClick={() => choosePlan(plan.tier as "basic" | "premium")}
                  disabled={sessionPending || pendingTier !== null}
                  className="nb-btn mt-7 flex items-center justify-center gap-2 bg-white px-4 py-3 font-display text-xl uppercase text-ink"
                >
                  {pendingTier === plan.tier && <LoaderCircle className="size-5 animate-spin" />}
                  {session ? "Choose plan" : "Sign in to subscribe"}
                </button>
              )}
            </article>
          );
        })}
      </div>

      {status?.billing.cancelAtPeriodEnd && status.billing.currentPeriodEnd && (
        <p className="mt-8 text-center text-sm font-bold">
          Your paid access ends {new Date(status.billing.currentPeriodEnd).toLocaleDateString()}.
        </p>
      )}
      <p className="mx-auto mt-8 max-w-2xl text-center text-xs text-ink/65">
        “Unlimited” has no daily quota. A short burst safeguard prevents automated abuse. Enhanced review uses the
        same model with an additional evidence-checking pass—it is not a different model.
      </p>
    </>
  );
}
