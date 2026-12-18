"use client";

import { useMutation } from "@tanstack/react-query";
import { CheckCircle2, MessageSquare } from "lucide-react";
import Link from "next/link";
import * as React from "react";

import { useAuth } from "@/components/auth/auth-provider";

import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Field } from "@/components/ui/form";
import { api, unwrap } from "@/lib/api/client";
import type { Forecast, Verdict } from "@/lib/api/types";
import { VERDICTS } from "@/lib/feedback";

const MAX = 1000;

/** "Was this forecast right?": a verdict and an optional comment, sent to the analysts. */
export function FeedbackCard({ forecasts, context }: { forecasts: Forecast[]; context: string }) {
  const { user } = useAuth();
  const [forecastId, setForecastId] = React.useState(forecasts[0]?.id);
  const [verdict, setVerdict] = React.useState<Verdict | null>(null);
  const [comment, setComment] = React.useState("");
  const send = useMutation({
    mutationFn: () =>
      unwrap(
        api.POST("/api/v1/feedback", {
          body: { forecast_id: forecastId!, verdict: verdict!, comment },
        }),
      ),
  });

  if (forecasts.length === 0) return null;
  if (user?.is_guest)
    return (
      <Card>
        <CardHeader
          title="Was this forecast right?"
          description="Analysts review what people see on the ground before each model update."
        />
        <CardBody>
          <p className="text-muted text-sm">
            <Link
              href="/login"
              className="text-navy font-medium underline underline-offset-2 dark:text-[#8fbaf0]"
            >
              Sign in
            </Link>{" "}
            or{" "}
            <Link
              href="/register"
              className="text-navy font-medium underline underline-offset-2 dark:text-[#8fbaf0]"
            >
              create an account
            </Link>{" "}
            to send feedback. Guests can look around but not write.
          </p>
        </CardBody>
      </Card>
    );
  return (
    <Card>
      <CardHeader
        title="Was this forecast right?"
        description="Tell the analysts what you see on the ground. They review every answer before the next model update."
      />
      <CardBody>
        {send.isSuccess ? (
          <p role="status" className="text-ink flex items-center gap-2 text-sm">
            <CheckCircle2 className="text-leaf-dark size-4" aria-hidden />
            Thank you. Your feedback on the {context} forecast was sent to the analysts.
          </p>
        ) : (
          <form
            className="space-y-4"
            onSubmit={(e) => {
              e.preventDefault();
              if (verdict && forecastId) send.mutate();
            }}
          >
            {forecasts.length > 1 && (
              <fieldset className="flex flex-wrap gap-3">
                <legend className="text-ink mb-1.5 text-sm font-medium">Forecast</legend>
                {forecasts.map((f) => (
                  <label key={f.id} className="flex items-center gap-1.5 text-sm">
                    <input
                      type="radio"
                      name="feedback-horizon"
                      checked={forecastId === f.id}
                      onChange={() => setForecastId(f.id)}
                    />
                    {f.horizon}-month
                  </label>
                ))}
              </fieldset>
            )}
            <fieldset>
              <legend className="text-ink mb-1.5 text-sm font-medium">Your verdict</legend>
              <div className="grid gap-2 sm:grid-cols-2">
                {VERDICTS.map((v) => (
                  <label
                    key={v.value}
                    className="border-line has-[:checked]:border-navy has-[:checked]:bg-navy/5 flex cursor-pointer gap-2 rounded-lg border p-2.5 text-sm"
                  >
                    <input
                      type="radio"
                      name="feedback-verdict"
                      value={v.value}
                      checked={verdict === v.value}
                      onChange={() => setVerdict(v.value)}
                      className="mt-0.5"
                    />
                    <span>
                      <span className="text-ink font-medium">{v.label}</span>
                      <span className="text-muted block text-xs">{v.help}</span>
                    </span>
                  </label>
                ))}
              </div>
            </fieldset>
            <Field
              label="Comment (optional)"
              htmlFor="feedback-comment"
              hint={`What do you see? No names or personal details. ${comment.length}/${MAX}`}
            >
              <textarea
                id="feedback-comment"
                aria-describedby="feedback-comment-hint"
                maxLength={MAX}
                rows={3}
                value={comment}
                onChange={(e) => setComment(e.target.value)}
                className="border-line bg-card text-ink w-full rounded-lg border px-3 py-2 text-sm"
              />
            </Field>
            {send.isError && (
              <p role="alert" className="text-crimson text-sm">
                Could not send your feedback. Please try again.
              </p>
            )}
            <Button type="submit" disabled={!verdict || send.isPending}>
              <MessageSquare className="size-4" aria-hidden />
              {send.isPending ? "Sending…" : "Send feedback"}
            </Button>
          </form>
        )}
      </CardBody>
    </Card>
  );
}
