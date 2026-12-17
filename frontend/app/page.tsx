import { ArrowRight, Leaf } from "lucide-react";
import Link from "next/link";

import { KeyNumbers } from "@/components/landing/key-numbers";
import { Story } from "@/components/landing/story";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { SDGS } from "@/lib/content";
import { FadeUp } from "@/lib/motion";

export default function Landing() {
  return (
    <>
      <section className="from-navy to-navy-deep relative overflow-hidden bg-gradient-to-b text-white">
        <div className="mx-auto grid max-w-7xl gap-10 px-4 pt-16 pb-24 sm:px-6 md:grid-cols-[1.4fr_1fr] md:pt-24 md:pb-32">
          <FadeUp>
            <p className="text-amber text-sm font-semibold tracking-widest uppercase">
              FoodGuard AI
            </p>
            <h1 className="mt-3 font-serif text-4xl leading-tight font-semibold sm:text-5xl">
              Predicting food price risks before they become crises
            </h1>
            <p className="mt-5 max-w-xl text-lg text-white/85">
              One- and three-month forecasts of rice, wheat, maize and vegetable oil prices, a
              calibrated spike-risk score, and a plain-language explanation of every forecast.
            </p>
            <div className="mt-8 flex flex-wrap gap-3">
              <Button
                asChild
                size="lg"
                className="bg-amber text-on-amber dark:bg-amber hover:bg-[#e09a2c] dark:hover:bg-[#e09a2c]"
              >
                <Link href="/dashboard">
                  Open the dashboard <ArrowRight />
                </Link>
              </Button>
              <Button
                asChild
                size="lg"
                variant="ghost"
                className="text-white hover:bg-white/10 dark:hover:bg-white/10"
              >
                <Link href="/about">How it works</Link>
              </Button>
            </div>
          </FadeUp>
          <FadeUp delay={0.15} className="hidden items-center justify-center md:flex">
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img src="/brand/logo-shield.svg" alt="" className="w-56 drop-shadow-2xl" />
          </FadeUp>
        </div>
      </section>

      <section
        aria-labelledby="numbers-heading"
        className="relative z-10 mx-auto -mt-12 max-w-7xl px-4 sm:px-6"
      >
        <h2 id="numbers-heading" className="sr-only">
          Key numbers
        </h2>
        <KeyNumbers />
      </section>

      <Story />

      <section aria-labelledby="sdg-heading" className="mx-auto max-w-7xl px-4 py-8 sm:px-6">
        <h2 id="sdg-heading" className="text-ink font-serif text-3xl font-semibold">
          Sustainable Development Goals
        </h2>
        <ul className="mt-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {SDGS.map((s, i) => (
            <li key={s.n}>
              <FadeUp delay={i * 0.06} className="h-full">
                <Card className="h-full overflow-hidden">
                  <div
                    className="flex items-center gap-3 px-5 py-4 lg:min-h-[6.5rem]"
                    style={{ background: s.color, color: s.ink ?? "#FFFFFF" }}
                  >
                    <span className="font-serif text-3xl font-bold">{s.n}</span>
                    {/* bold 18px counts as large text (3:1); white on SDG red is 4.2:1 */}
                    <span className="text-lg leading-tight font-bold">{s.title}</span>
                  </div>
                  <p className="text-ink p-4 text-sm sm:p-5">{s.text}</p>
                </Card>
              </FadeUp>
            </li>
          ))}
        </ul>
      </section>

      <section aria-labelledby="annam-heading" className="mx-auto max-w-7xl px-4 py-12 sm:px-6">
        <FadeUp>
          <Card className="grid gap-6 p-8 md:grid-cols-[auto_1fr] md:items-center">
            <span
              aria-hidden
              className="bg-leaf/10 text-leaf-dark inline-flex size-16 items-center justify-center rounded-full dark:text-[#6fd08b]"
            >
              <Leaf className="size-8" />
            </span>
            <div>
              <h2 id="annam-heading" className="text-ink font-serif text-2xl font-semibold">
                Annam Bahu Kurvita
              </h2>
              <p lang="sa" className="text-navy mt-2 font-serif text-xl dark:text-[#8fbaf0]">
                अन्नं बहु कुर्वीत । तद् व्रतम् ॥
              </p>
              <p className="text-muted mt-1">
                “Make food plentiful; that is the vow.” (Taittiriya Upanishad 3.9)
              </p>
              <p className="text-ink mt-4">
                This principle from the Indian Knowledge Systems guides the project. In the app it
                means seasonal context from Kharif and Rabi crop calendars, and traditional
                early-warning signs kept as optional, credited notes alongside the model.
              </p>
            </div>
          </Card>
        </FadeUp>
      </section>

      <section className="mx-auto max-w-7xl px-4 pb-8 sm:px-6">
        <Card className="bg-navy flex flex-col items-start justify-between gap-4 p-8 text-white sm:flex-row sm:items-center dark:bg-[#123a6b]">
          <div>
            <h2 className="font-serif text-2xl font-semibold">See this month’s risk map</h2>
            <p className="mt-1 text-white/85">
              Spike probabilities by country, with the drivers behind each forecast.
            </p>
          </div>
          <Button
            asChild
            size="lg"
            className="text-navy dark:text-navy bg-white hover:bg-white/90 dark:bg-white"
          >
            <Link href="/dashboard">
              Go to the dashboard <ArrowRight />
            </Link>
          </Button>
        </Card>
      </section>
    </>
  );
}
