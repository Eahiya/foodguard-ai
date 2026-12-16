import { BookOpen, BrainCircuit, Database, GraduationCap, Info, Landmark, Lightbulb, Scale, Users } from "lucide-react";
import type { Metadata } from "next";

import { PageContainer, PageHeader } from "@/components/layout/page-header";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { ATTRIBUTIONS, CONTRIBUTIONS, DISCLAIMER, REFERENCES, SDGS, TEAM } from "@/lib/content";

export const metadata: Metadata = { title: "About · FoodGuard AI" };

const METHOD = [
  {
    title: "Data",
    text: "Monthly retail prices for rice, wheat, maize and vegetable oil (WFP via HDX), world commodity and fuel prices (World Bank Pink Sheet), exchange rates, ERA5 or Open-Meteo weather, and ACLED conflict events, harmonised to one country × commodity × month panel. Gaps are left as gaps: nothing is invented.",
  },
  {
    title: "Labels",
    text: "Spikes follow WFP’s Alert for Price Spikes (ALPS) [4]: the price’s distance above its seasonal trend, in standard deviations, banded Normal (< 0.25), Stress (0.25–1), Alert (1–2) and Crisis (≥ 2). A spike event is ALPS Alert or worse within the next 3 months.",
  },
  {
    title: "Features",
    text: "Lags and rolling statistics of prices, world prices, fuel, exchange rates, rainfall and temperature anomalies, conflict counts and seasonality (including Kharif and Rabi flags for South Asia). Every feature uses only information available at the forecast month.",
  },
  {
    title: "Models",
    text: "Regression of the 1- and 3-month log price against a seasonal-naive baseline, elastic net [6], random forest [5], XGBoost [7] and LightGBM [8], with quantile models and conformal calibration for the 80% interval. A classifier gives the spike probability, Platt-calibrated, and an anomaly detector flags unusual months.",
  },
  {
    title: "Evaluation",
    text: "A rolling-origin, chronological back-test with a final hold-out period that tuning never sees. Reported: MAE, RMSE, MAPE, MASE against the seasonal-naive baseline, ROC-AUC, PR-AUC, Brier score, calibration and warning lead time.",
  },
  {
    title: "Explanations",
    text: "SHAP values [9] for every forecast, grouped into driver families (prices, world markets, fuel, currency, weather, conflict, season) with a plain-language narrative.",
  },
];

function Section({ id, title, icon, children }: { id: string; title: string; icon: React.ComponentProps<typeof CardHeader>["icon"]; children: React.ReactNode }) {
  return (
    <section id={id} aria-labelledby={`${id}-heading`} className="scroll-mt-24">
      <Card>
        <CardHeader icon={icon} title={title} as="h2" id={`${id}-heading`} />
        <CardBody>{children}</CardBody>
      </Card>
    </section>
  );
}

export default function AboutPage() {
  return (
    <PageContainer>
      <PageHeader
        title="About FoodGuard AI"
        description="Predicting food price risks before they become crises: early, reliable and explainable forecasts that give governments and aid agencies time to act."
      />
      <div className="space-y-6">
        <Card className="border-amber/60">
          <CardBody className="flex items-start gap-3">
            <Info aria-hidden className="mt-0.5 size-5 shrink-0 text-amber-dark dark:text-amber" />
            <p className="text-ink">{DISCLAIMER}</p>
          </CardBody>
        </Card>

        <Section id="method" title="Method" icon={BrainCircuit}>
          <dl className="grid gap-5 md:grid-cols-2">
            {METHOD.map((m) => (
              <div key={m.title}>
                <dt className="font-semibold text-ink">{m.title}</dt>
                <dd className="mt-1 text-sm text-muted">{m.text}</dd>
              </div>
            ))}
          </dl>
        </Section>

        <Section id="contributions" title="Research contributions" icon={Lightbulb}>
          <ol className="list-decimal space-y-2 pl-5 text-ink">
            {CONTRIBUTIONS.map((c) => (
              <li key={c}>{c}</li>
            ))}
          </ol>
        </Section>

        <Section id="team" title="Team" icon={Users}>
          <p className="text-sm text-muted">
            Batch / Team No. 12, B.E. Computer Science and Engineering (AI &amp; ML), Sri Krishna College of Technology, Coimbatore.
          </p>
          <ul className="mt-4 grid gap-4 sm:grid-cols-3">
            {TEAM.map((t) => (
              <li key={t.reg} className="rounded-lg border border-line p-4">
                <p className="font-semibold text-ink">{t.name}</p>
                <p className="text-xs text-muted">{t.reg}</p>
                <p className="mt-2 text-sm text-ink">{t.role}</p>
              </li>
            ))}
          </ul>
        </Section>

        <Section id="alignment" title="Alignment" icon={Landmark}>
          <div className="space-y-6">
            <div>
              <h3 className="font-semibold text-ink">UN Sustainable Development Goals</h3>
              <ul className="mt-3 grid gap-3 sm:grid-cols-2">
                {SDGS.map((s) => (
                  <li key={s.n} className="flex gap-3">
                    <span
                      className="flex size-10 shrink-0 items-center justify-center rounded-lg font-serif text-lg font-bold"
                      style={{ background: s.color, color: s.ink ?? "#FFFFFF" }}
                      aria-hidden
                    >
                      {s.n}
                    </span>
                    <span className="text-sm">
                      <span className="font-medium text-ink">
                        SDG {s.n}: {s.title}.
                      </span>{" "}
                      <span className="text-muted">{s.text}</span>
                    </span>
                  </li>
                ))}
              </ul>
            </div>
            <div>
              <h3 className="flex items-center gap-2 font-semibold text-ink">
                <GraduationCap aria-hidden className="size-4" /> NEP 2020
              </h3>
              <p className="mt-1 text-sm text-muted">
                Research and innovation in an undergraduate project; multidisciplinary and experiential learning across economics, climate science and machine learning; technology for society.
              </p>
            </div>
            <div>
              <h3 className="font-semibold text-ink">Indian Knowledge Systems: Annam Bahu Kurvita</h3>
              <p lang="sa" className="mt-1 font-serif text-lg text-navy dark:text-[#8fbaf0]">
                अन्नं बहु कुर्वीत । तद् व्रतम् ॥
              </p>
              <p className="text-sm text-muted">
                “Make food plentiful; that is the vow.” (Taittiriya Upanishad 3.9). In the app: Kharif and Rabi crop calendars are shown as seasonal context, and traditional early-warning signs are kept as optional, credited notes. They are context for the reader, not model inputs.
              </p>
            </div>
          </div>
        </Section>

        <Section id="data" title="Data attribution and licences" icon={Database}>
          <ul className="divide-y divide-line">
            {ATTRIBUTIONS.map((a) => (
              <li key={a.source} className="flex flex-col gap-1 py-3 sm:flex-row sm:items-start sm:gap-4">
                <span className="w-44 shrink-0 font-medium text-ink">{a.source}</span>
                <span className="flex-1 text-sm text-ink">
                  {a.text}{" "}
                  <a href={a.url} className="text-navy underline underline-offset-2 dark:text-[#8fbaf0]" rel="noopener noreferrer" target="_blank">
                    Source<span className="sr-only"> for {a.source} (opens in a new tab)</span>
                  </a>
                </span>
                <span className="inline-flex shrink-0 items-center gap-1 text-sm text-muted">
                  <Scale aria-hidden className="size-4" /> {a.licence}
                </span>
              </li>
            ))}
          </ul>
          <p className="mt-3 text-sm text-muted">
            In Demo Mode every number is synthetic and describes no real market. The same attributions are printed in every exported PDF brief.
          </p>
        </Section>

        <Section id="references" title="References" icon={BookOpen}>
          <ol className="space-y-2 text-sm text-ink">
            {REFERENCES.map((r, i) => (
              <li key={i} id={`ref-${i + 1}`} className="flex gap-2">
                <span className="w-8 shrink-0 text-muted">[{i + 1}]</span>
                <span>{r}</span>
              </li>
            ))}
          </ol>
        </Section>
      </div>
    </PageContainer>
  );
}
