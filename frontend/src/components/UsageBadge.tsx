import Link from "next/link";
import type { UsageStatus } from "@/lib/types";

interface UsageBadgeProps {
  usage: UsageStatus | null;
}

function resetLabel(resetAt: string | null): string {
  if (!resetAt) return "";
  return ` · resets ${new Intl.DateTimeFormat(undefined, {
    hour: "numeric",
    minute: "2-digit",
    timeZoneName: "short",
  }).format(new Date(resetAt))}`;
}

export function UsageBadge({ usage }: UsageBadgeProps) {
  if (!usage) return <div className="h-8" aria-hidden="true" />;
  const label =
    usage.tier === "premium"
      ? "Premium · unlimited reviews"
      : `${usage.tier === "basic" ? "Basic" : "Free"} · ${usage.remaining ?? 0} review${usage.remaining === 1 ? "" : "s"} left${resetLabel(usage.resetAt)}`;
  return (
    <div className="mx-auto mb-5 flex w-full max-w-[51.84rem] items-center justify-between gap-3 px-4 sm:px-6">
      <p className="font-mono text-[11px] font-bold uppercase text-ink/65">{label}</p>
      <Link href="/pricing" className="font-mono text-[11px] font-bold uppercase text-orange underline">
        Plans
      </Link>
    </div>
  );
}
