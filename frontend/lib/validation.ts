/** Client-side validation mirroring the API's Pydantic rules (the API re-checks everything). */
import { z } from "zod";

const email = z
  .string()
  .trim()
  .toLowerCase()
  .max(254)
  .regex(/^[^@\s]{1,64}@[^@\s]{1,189}\.[A-Za-z0-9-]{2,63}$/, "Enter a valid email address");

export const loginSchema = z.object({
  email,
  password: z.string().min(1, "Enter your password").max(256),
});

export const registerSchema = z.object({
  full_name: z.string().trim().min(1, "Enter your name").max(120),
  email,
  password: z
    .string()
    .min(10, "Use at least 10 characters")
    .max(256)
    .refine((v) => v.trim() === v, "No spaces at the start or end")
    .refine((v) => new Set(v).size >= 4, "Use at least 4 different characters"),
});

export const alertRuleSchema = z.object({
  name: z.string().trim().min(1, "Give the rule a name").max(120),
  iso3: z.string().length(3).nullable(),
  commodity: z.string().nullable(),
  threshold: z.number().min(0.05, "At least 5%").max(0.99, "At most 99%"),
  horizon: z.union([z.literal(1), z.literal(3)]),
  email: z.boolean(),
  is_active: z.boolean(),
});

export type FieldErrors = Partial<Record<string, string>>;

export function fieldErrors(error: z.ZodError): FieldErrors {
  const out: FieldErrors = {};
  for (const issue of error.issues) {
    const key = String(issue.path[0] ?? "form");
    out[key] ??= issue.message;
  }
  return out;
}
