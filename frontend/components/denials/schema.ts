/**
 * zod schema for the Denial Decoder form.
 *
 * Mirrors backend constraints in DenialExplainRequest
 * (backend/app/services/denial_schemas.py) but is intentionally a touch
 * stricter on the client — the form caps claim_context at 500 chars
 * because that's what the UI shows in a single textarea without
 * scrolling. The backend accepts up to 4000, leaving room for future
 * multi-line input fields.
 */

import { z } from "zod";

const codePattern = /^[A-Za-z0-9-]+$/;

/**
 * react-hook-form sends "" for unfilled optional inputs. We want the
 * resulting request body to omit those fields, not send empty strings
 * the backend would have to ignore. Pre-normalise "" to undefined
 * before validation so the rest of the chain stays simple.
 */
const emptyToUndefined = (v: unknown) =>
  typeof v === "string" && v.trim() === "" ? undefined : v;

export const denialFormSchema = z.object({
  carc_code: z
    .string({ required_error: "CARC code is required" })
    .trim()
    .min(1, "CARC code is required")
    .max(32, "CARC code is too long")
    .regex(codePattern, "CARC codes are letters, digits, or hyphens only"),
  rarc_code: z.preprocess(
    emptyToUndefined,
    z
      .string()
      .trim()
      .max(32, "RARC code is too long")
      .regex(codePattern, "RARC codes are letters, digits, or hyphens only")
      .optional(),
  ),
  payer: z.preprocess(
    emptyToUndefined,
    z.string().trim().max(128, "Payer name is too long").optional(),
  ),
  claim_context: z.preprocess(
    emptyToUndefined,
    z
      .string()
      .trim()
      .max(500, "Keep claim context under 500 characters")
      .optional(),
  ),
});

export type DenialFormValues = z.infer<typeof denialFormSchema>;
