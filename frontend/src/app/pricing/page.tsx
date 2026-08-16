import Link from "next/link";
import { ArrowLeft } from "lucide-react";
import { PricingCards } from "@/components/PricingCards";
import { Scoreboard } from "@/components/Scoreboard";

export default function PricingPage() {
  return (
    <>
      <Scoreboard />
      <main className="mx-auto w-full max-w-6xl flex-1 px-4 pb-16 pt-4 sm:px-6">
        <Link href="/" className="mb-8 inline-flex items-center gap-2 font-mono text-xs font-bold uppercase">
          <ArrowLeft className="size-4" aria-hidden="true" />
          Back to review
        </Link>
        <div className="mb-10 text-center">
          <p className="nb inline-block -rotate-1 bg-ink px-4 py-1.5 font-mono text-xs font-bold uppercase tracking-widest text-whistle">
            Pick your rotation
          </p>
          <h1 className="mt-6 font-display text-5xl uppercase leading-none sm:text-7xl">More calls. More angles.</h1>
          <p className="mx-auto mt-4 max-w-2xl text-ink/75">
            Every plan uses the official NBA rulebook and citation-backed rulings. Paid subscriptions require an account.
          </p>
        </div>
        <PricingCards />
      </main>
      <div className="ref-stripes mt-auto h-3 w-full border-t-4 border-ink" />
    </>
  );
}
