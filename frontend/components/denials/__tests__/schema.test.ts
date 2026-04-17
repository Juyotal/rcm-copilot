import { describe, expect, it } from "vitest";

import { denialFormSchema } from "@/components/denials/schema";

describe("denialFormSchema", () => {
  it("requires a carc_code", () => {
    const result = denialFormSchema.safeParse({});
    expect(result.success).toBe(false);
    if (!result.success) {
      const fields = result.error.issues.map((i) => i.path[0]);
      expect(fields).toContain("carc_code");
    }
  });

  it("accepts a bare carc_code", () => {
    const result = denialFormSchema.safeParse({ carc_code: "16" });
    expect(result.success).toBe(true);
    if (result.success) {
      expect(result.data.carc_code).toBe("16");
      expect(result.data.rarc_code).toBeUndefined();
      expect(result.data.payer).toBeUndefined();
      expect(result.data.claim_context).toBeUndefined();
    }
  });

  it("trims surrounding whitespace on codes", () => {
    const result = denialFormSchema.safeParse({ carc_code: "  16 " });
    expect(result.success).toBe(true);
    if (result.success) expect(result.data.carc_code).toBe("16");
  });

  it("transforms empty optional strings to undefined", () => {
    // The form ships "" for unfilled optional fields; we want the
    // resulting request body to omit them, not send empty strings.
    const result = denialFormSchema.safeParse({
      carc_code: "16",
      rarc_code: "",
      payer: "",
      claim_context: "",
    });
    expect(result.success).toBe(true);
    if (result.success) {
      expect(result.data.rarc_code).toBeUndefined();
      expect(result.data.payer).toBeUndefined();
      expect(result.data.claim_context).toBeUndefined();
    }
  });

  it("rejects codes with invalid characters", () => {
    const result = denialFormSchema.safeParse({ carc_code: "16!" });
    expect(result.success).toBe(false);
  });

  it("accepts alphanumeric codes with hyphens (e.g. CARC-derived ids)", () => {
    const result = denialFormSchema.safeParse({
      carc_code: "16",
      rarc_code: "M76-a",
    });
    expect(result.success).toBe(true);
  });

  it("caps claim_context at 500 characters", () => {
    const result = denialFormSchema.safeParse({
      carc_code: "16",
      claim_context: "x".repeat(501),
    });
    expect(result.success).toBe(false);
    if (!result.success) {
      expect(result.error.issues[0].path).toEqual(["claim_context"]);
    }
  });

  it("accepts exactly 500 characters of claim_context", () => {
    const result = denialFormSchema.safeParse({
      carc_code: "16",
      claim_context: "x".repeat(500),
    });
    expect(result.success).toBe(true);
  });

  it("caps payer name length", () => {
    const result = denialFormSchema.safeParse({
      carc_code: "16",
      payer: "P".repeat(129),
    });
    expect(result.success).toBe(false);
  });
});
