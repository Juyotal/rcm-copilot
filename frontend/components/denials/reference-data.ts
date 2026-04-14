/**
 * Static reference data for the Denial Decoder form.
 *
 * Two curated lists:
 *   - `COMMON_CARC_CODES` — the ~40 CARCs that account for the bulk of
 *     denials seen in small-practice billing. Not the full ~300-code set;
 *     a focused list autocompletes faster and matches what users mostly
 *     paste in. Full-list lookup happens server-side via the retriever.
 *   - `TOP_US_PAYERS` — top 20 commercial + government payers by claim
 *     volume in the US. Used to seed the payer combobox; users can type
 *     a free-form name if their payer isn't listed.
 *
 * Sources:
 *   - CARCs: X12 Claim Adjustment Reason Codes, common-denial heuristics
 *     from public AAPC / AHIMA training materials.
 *   - Payers: AMA National Health Insurer Report Card, KFF market share
 *     data. Names use the customer-facing brand, not the legal entity.
 */

export interface CarcCode {
  code: string;
  description: string;
}

export interface Payer {
  name: string;
  category: "commercial" | "government" | "blues" | "managed-care";
}

export const COMMON_CARC_CODES: CarcCode[] = [
  { code: "1", description: "Deductible amount" },
  { code: "2", description: "Coinsurance amount" },
  { code: "3", description: "Co-payment amount" },
  { code: "4", description: "Procedure code inconsistent with modifier used" },
  {
    code: "11",
    description: "Diagnosis inconsistent with the procedure",
  },
  { code: "16", description: "Claim/service lacks information or has errors" },
  { code: "18", description: "Exact duplicate claim/service" },
  { code: "19", description: "Work-related injury / workers' comp" },
  { code: "22", description: "Care may be covered by another payer (COB)" },
  { code: "23", description: "Impact of prior payer adjudication" },
  { code: "24", description: "Charges covered under a capitation agreement" },
  { code: "26", description: "Expenses incurred prior to coverage" },
  { code: "27", description: "Expenses incurred after coverage terminated" },
  { code: "29", description: "Time limit for filing has expired" },
  { code: "31", description: "Patient cannot be identified as our insured" },
  { code: "39", description: "Services denied at time authorization requested" },
  {
    code: "45",
    description: "Charge exceeds fee schedule / maximum allowable",
  },
  { code: "49", description: "Routine/preventive exam not covered" },
  { code: "50", description: "Non-covered services — not medically necessary" },
  { code: "54", description: "Multiple physicians/assistants not covered" },
  { code: "55", description: "Procedure/treatment is deemed experimental" },
  { code: "58", description: "Treatment was deemed not medically necessary" },
  { code: "96", description: "Non-covered charge(s)" },
  { code: "97", description: "Benefit included in payment for another service" },
  { code: "109", description: "Claim not covered by this payer/contractor" },
  {
    code: "119",
    description: "Benefit maximum for this time period reached",
  },
  { code: "150", description: "Payer deems information submitted insufficient" },
  { code: "151", description: "Payment adjusted — info does not support level" },
  { code: "167", description: "Diagnosis is not covered" },
  { code: "170", description: "Payment denied — provider type not covered" },
  { code: "171", description: "Payment denied — provider type/specialty" },
  { code: "181", description: "Procedure code was invalid on date of service" },
  { code: "182", description: "Procedure modifier invalid on date of service" },
  { code: "183", description: "Referring provider is not eligible" },
  { code: "185", description: "Rendering provider is not eligible" },
  { code: "197", description: "Precertification/authorization absent" },
  { code: "198", description: "Precertification/authorization exceeded" },
  { code: "204", description: "Service not covered under patient's plan" },
  { code: "234", description: "Procedure is not paid separately" },
  { code: "252", description: "Attachment/documentation required for adjudication" },
];

export const TOP_US_PAYERS: Payer[] = [
  { name: "UnitedHealthcare", category: "commercial" },
  { name: "Anthem Blue Cross Blue Shield", category: "blues" },
  { name: "Aetna", category: "commercial" },
  { name: "Cigna", category: "commercial" },
  { name: "Humana", category: "commercial" },
  { name: "Blue Cross Blue Shield of Texas", category: "blues" },
  { name: "Blue Shield of California", category: "blues" },
  { name: "Kaiser Permanente", category: "managed-care" },
  { name: "Centene / Ambetter", category: "managed-care" },
  { name: "Molina Healthcare", category: "managed-care" },
  { name: "WellCare", category: "managed-care" },
  { name: "Health Net", category: "commercial" },
  { name: "Highmark BCBS", category: "blues" },
  { name: "Independence Blue Cross", category: "blues" },
  { name: "Medicare (CMS)", category: "government" },
  { name: "Medicare Advantage", category: "government" },
  { name: "Medicaid", category: "government" },
  { name: "TRICARE", category: "government" },
  { name: "VA Community Care", category: "government" },
  { name: "Oscar Health", category: "commercial" },
];
