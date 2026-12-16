import { ShieldCheck } from "lucide-react";
import { RiskBadge } from "@/components/risk-badge";

/**
 * Phase 0 hello page: proves the brand tokens, fonts and build pipeline work.
 * The real landing page (PROMPT.md §7.2) arrives in Phase 5.
 */
export default function Home() {
  return (
    <main className="mx-auto flex min-h-screen max-w-3xl flex-col items-center justify-center gap-8 px-6 py-16 text-center">
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img src="/brand/logo-shield.svg" alt="FoodGuard AI logo" width={88} height={99} />
      <div>
        <h1 className="text-navy font-serif text-4xl font-semibold sm:text-5xl dark:text-white">
          FoodGuard AI
        </h1>
        <p className="text-muted mt-3 text-lg">
          Predicting food price risks before they become crises.
        </p>
      </div>

      <section className="border-line bg-card shadow-card w-full rounded-xl border p-6 text-left">
        <div className="flex items-center gap-3">
          <span className="bg-leaf/15 text-leaf flex size-10 items-center justify-center rounded-full">
            <ShieldCheck aria-hidden className="size-5" />
          </span>
          <h2 className="font-semibold">Scaffold is running</h2>
        </div>
        <p className="text-muted mt-3 text-sm">ALPS risk scale used across the app:</p>
        <div className="mt-2 flex flex-wrap gap-2">
          <RiskBadge band="normal" />
          <RiskBadge band="stress" />
          <RiskBadge band="alert" />
          <RiskBadge band="crisis" />
        </div>
      </section>

      <footer className="text-muted text-xs">
        A research prototype that complements FAO and WFP monitoring; it does not replace it.
      </footer>
    </main>
  );
}
