"use client";

import { Check, Copy } from "lucide-react";
import * as React from "react";

import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Field, Select } from "@/components/ui/form";
import { QueryState } from "@/components/ui/states";
import { useBrief } from "@/lib/api/hooks";

export type BriefLang = "en" | "fr" | "es" | "bn";
const LANGS: { code: BriefLang; name: string }[] = [
  { code: "en", name: "English" },
  { code: "fr", name: "Français" },
  { code: "es", name: "Español" },
  { code: "bn", name: "বাংলা" },
];

/** The country's forecasts as a short plain text, to send by SMS or WhatsApp or read on radio. */
export function BriefCard({ iso3 }: { iso3: string }) {
  const [lang, setLang] = React.useState<BriefLang>("en");
  const [copied, setCopied] = React.useState(false);
  const q = useBrief(iso3, lang);

  return (
    <Card>
      <CardHeader
        title="Text brief"
        description="All of this country's latest forecasts as plain text, for SMS, WhatsApp or a radio script. Each figure keeps its 80% range, and the brief names the model version and data date."
      />
      <CardBody className="space-y-4">
        <Field label="Language" htmlFor="brief-lang" className="max-w-xs">
          <Select
            id="brief-lang"
            value={lang}
            onChange={(e) => {
              setLang(e.target.value as BriefLang);
              setCopied(false);
            }}
          >
            {LANGS.map((l) => (
              <option key={l.code} value={l.code} lang={l.code}>
                {l.name}
              </option>
            ))}
          </Select>
        </Field>
        <QueryState query={q}>
          {(b) => (
            <div className="space-y-3">
              <pre
                lang={b.lang}
                className="bg-surface border-line text-ink rounded-lg border p-4 text-sm whitespace-pre-wrap"
              >
                {b.text}
              </pre>
              <div className="flex flex-wrap items-center gap-3">
                <Button
                  variant="secondary"
                  onClick={() => {
                    void navigator.clipboard?.writeText(b.text).then(() => setCopied(true));
                  }}
                >
                  {copied ? <Check aria-hidden /> : <Copy aria-hidden />}
                  {copied ? "Copied" : "Copy text"}
                </Button>
                <p className="text-muted text-sm">
                  {b.chars} characters, about {b.sms_parts} SMS{" "}
                  {b.sms_parts === 1 ? "message" : "messages"}.
                </p>
              </div>
              {lang !== "en" && (
                <p className="text-muted text-xs">
                  Translations are drafts from fixed templates; ask a native speaker to check them
                  before wide use.
                </p>
              )}
            </div>
          )}
        </QueryState>
      </CardBody>
    </Card>
  );
}
