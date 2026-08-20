"use client";

import { useState, useSyncExternalStore } from "react";
import { usePathname } from "next/navigation";
import { ANALYTICS_CONSENT_COOKIE } from "@/lib/analytics-constants";

function hasAnalyticsChoice(): boolean {
  return document.cookie
    .split(";")
    .some((cookie) =>
      cookie.trim().startsWith(`${ANALYTICS_CONSENT_COOKIE}=`),
    );
}

function subscribeToCookieChoice() {
  return () => undefined;
}

export function AnalyticsConsent() {
  const pathname = usePathname();
  const choiceAlreadySaved = useSyncExternalStore(
    subscribeToCookieChoice,
    hasAnalyticsChoice,
    () => true,
  );
  const [choiceSavedNow, setChoiceSavedNow] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function choose(choice: "accepted" | "declined") {
    setBusy(true);
    setError("");
    try {
      const response = await fetch("/api/analytics/consent", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          choice,
          path: `${window.location.pathname}${window.location.search}`,
        }),
      });
      if (!response.ok) throw new Error("Preference could not be saved.");
      setChoiceSavedNow(true);
    } catch {
      setError("Could not save your choice. Try again.");
    } finally {
      setBusy(false);
    }
  }

  if (pathname.startsWith("/admin") || choiceAlreadySaved || choiceSavedNow) return null;

  return (
    <aside
      aria-label="Analytics cookie choice"
      className="fixed inset-x-3 bottom-3 z-50 mx-auto flex max-w-2xl flex-col gap-3 border-[3px] border-ink bg-paper p-3 shadow-[4px_4px_0_0_var(--ink)] sm:flex-row sm:items-center"
    >
      <p className="flex-1 text-sm font-medium">
        One anonymous cookie helps us count visits. No ads or cross-site tracking.
      </p>
      <div className="flex shrink-0 gap-2">
        <button
          type="button"
          disabled={busy}
          onClick={() => choose("declined")}
          className="border-2 border-ink bg-white px-3 py-2 font-mono text-[11px] font-bold uppercase"
        >
          No thanks
        </button>
        <button
          type="button"
          disabled={busy}
          onClick={() => choose("accepted")}
          className="border-2 border-ink bg-whistle px-3 py-2 font-mono text-[11px] font-bold uppercase"
        >
          Accept
        </button>
      </div>
      {error && <p className="text-xs font-bold text-foul" role="alert">{error}</p>}
    </aside>
  );
}
