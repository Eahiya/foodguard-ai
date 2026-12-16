"use client";

import { motion, useReducedMotion, useScroll, useSpring } from "framer-motion";
import { CloudLightning, ShieldCheck, Users } from "lucide-react";
import * as React from "react";

import { Card, IconCircle, type IconTone } from "@/components/ui/card";
import { FadeUp } from "@/lib/motion";
import { cn } from "@/lib/utils";

const STEPS: { key: string; title: string; icon: typeof Users; tone: IconTone; text: string }[] = [
  {
    key: "problem",
    title: "The problem",
    icon: CloudLightning,
    tone: "crimson",
    text: "External shocks (rainfall anomalies, fuel price jumps, currency depreciation, conflict) can push staple prices up within weeks.",
  },
  {
    key: "impact",
    title: "The impact",
    icon: Users,
    tone: "amber",
    text: "Low-income households spend most of their income on food. When rice, wheat, maize or cooking oil spike, they lose access to affordable meals first.",
  },
  {
    key: "response",
    title: "Our response",
    icon: ShieldCheck,
    tone: "leaf",
    text: "Early, calibrated and explainable forecasts of prices and spike risk, so governments and aid agencies have time to act before prices spike.",
  },
];

/** Problem → impact → response, with a progress line that fills as the section scrolls. */
export function Story() {
  const ref = React.useRef<HTMLElement>(null);
  const reduce = useReducedMotion();
  const { scrollYProgress } = useScroll({ target: ref, offset: ["start 80%", "end 60%"] });
  const progress = useSpring(scrollYProgress, { stiffness: 120, damping: 30 });
  const [active, setActive] = React.useState(0);
  React.useEffect(
    () => scrollYProgress.on("change", (v) => setActive(Math.min(2, Math.floor(v * 3)))),
    [scrollYProgress],
  );

  return (
    <section ref={ref} aria-labelledby="story-heading" className="mx-auto max-w-7xl px-4 py-16 sm:px-6">
      <h2 id="story-heading" className="font-serif text-3xl font-semibold text-ink">
        From shock to response
      </h2>
      <div className="relative mt-6 h-1 overflow-hidden rounded-full bg-line" aria-hidden>
        <motion.div
          className="absolute inset-y-0 left-0 w-full origin-left rounded-full bg-gradient-to-r from-crimson via-amber to-leaf"
          style={reduce ? undefined : { scaleX: progress }}
        />
      </div>
      <ol className="mt-8 grid gap-4 md:grid-cols-3">
        {STEPS.map((s, i) => (
          <li key={s.key}>
            <FadeUp delay={i * 0.1}>
              <Card className={cn("h-full p-6 transition-shadow", active === i && "ring-2 ring-navy/20 dark:ring-white/20")}>
                <div className="flex items-center gap-3">
                  <IconCircle icon={s.icon} tone={s.tone} />
                  <div>
                    <p className="text-xs font-semibold uppercase tracking-wide text-muted">Step {i + 1}</p>
                    <h3 className="font-serif text-xl font-semibold text-ink">{s.title}</h3>
                  </div>
                </div>
                <p className="mt-4 text-ink/90">{s.text}</p>
              </Card>
            </FadeUp>
          </li>
        ))}
      </ol>
    </section>
  );
}
