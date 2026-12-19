import { z } from "zod";
import type { FormSchema } from "./types";

/** Builds the validation schema from the server-provided feature metadata, so client and server never drift. */
export function buildAssessmentSchema(schema: FormSchema) {
  const shape: Record<string, z.ZodTypeAny> = {};
  for (const [name, m] of Object.entries(schema.features)) {
    if (m.type === "numeric") {
      const whole = m.step === 1;
      let s = z.number({ required_error: `${m.label} is required`, invalid_type_error: `${m.label} must be a number` })
        .min(m.min!, `${m.label} must be at least ${m.min}${m.unit ? " " + m.unit : ""}`)
        .max(m.max!, `${m.label} must be at most ${m.max}${m.unit ? " " + m.unit : ""}`);
      if (whole) s = s.int(`${m.label} must be a whole number`);
      shape[name] = s;
    } else {
      const allowed = Object.keys(m.values!).map(Number);
      shape[name] = z.number({ required_error: `Choose an option for ${m.label}`, invalid_type_error: `Choose an option for ${m.label}` })
        .refine((v) => allowed.includes(v), `Choose a valid option for ${m.label}`);
    }
  }
  return z.object(shape);
}

export const passwordRules = z.string().min(10, "At least 10 characters").max(128)
  .regex(/[A-Za-z]/, "Include letters").regex(/\d/, "Include numbers");
export const emailRule = z.string().trim().toLowerCase().email("Enter a valid email address");
export const nameRule = z.string().trim().min(1, "Enter your name").max(100)
  .regex(/^[^\W\d_][\w .,'’\-]*$/u, "Use letters, spaces and . , ' - only");
