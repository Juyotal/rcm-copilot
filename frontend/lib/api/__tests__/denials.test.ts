import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import {
  DenialApiError,
  explainDenial,
  type DenialExplainResponse,
} from "@/lib/api/denials";

const FAKE_RESPONSE: DenialExplainResponse = {
  explanation: "x",
  root_cause: "y",
  next_steps: ["a"],
  appeal_letter_draft: "z",
  confidence: "high",
  sources: [],
  llm_metadata: {
    model: "claude-sonnet-4-6",
    cost_cents: 0.04,
    latency_ms: 1234,
    cache_hit: false,
  },
};

function mockFetch(
  status: number,
  body: unknown,
  headers: Record<string, string> = {},
) {
  return vi.fn().mockResolvedValue(
    new Response(JSON.stringify(body), {
      status,
      headers: { "Content-Type": "application/json", ...headers },
    }),
  );
}

describe("explainDenial", () => {
  beforeEach(() => {
    vi.stubGlobal("fetch", mockFetch(200, FAKE_RESPONSE));
  });
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("POSTs to /api/v1/denials/explain with JSON body", async () => {
    const fetchSpy = mockFetch(200, FAKE_RESPONSE);
    vi.stubGlobal("fetch", fetchSpy);

    await explainDenial({ carc_code: "16" });

    expect(fetchSpy).toHaveBeenCalledTimes(1);
    const [url, init] = fetchSpy.mock.calls[0];
    expect(url).toMatch(/\/api\/v1\/denials\/explain$/);
    expect(init.method).toBe("POST");
    expect(JSON.parse(init.body)).toEqual({ carc_code: "16" });
  });

  it("returns the parsed response on 200", async () => {
    const result = await explainDenial({ carc_code: "16" });
    expect(result).toEqual(FAKE_RESPONSE);
  });

  it("throws DenialApiError with a user-friendly 429 message", async () => {
    vi.stubGlobal(
      "fetch",
      mockFetch(429, { detail: "Rate limit exceeded" }, { "Retry-After": "30" }),
    );

    await expect(explainDenial({ carc_code: "16" })).rejects.toMatchObject({
      name: "DenialApiError",
      status: 429,
      retryAfterSeconds: 30,
    });
  });

  it("throws DenialApiError with friendly copy on 502", async () => {
    vi.stubGlobal("fetch", mockFetch(502, { detail: "Upstream gone" }));

    try {
      await explainDenial({ carc_code: "16" });
      throw new Error("expected throw");
    } catch (error) {
      expect(error).toBeInstanceOf(DenialApiError);
      const apiError = error as DenialApiError;
      expect(apiError.status).toBe(502);
      // 5xx should never leak the raw backend detail to the user.
      expect(apiError.message).not.toContain("Upstream gone");
      expect(apiError.message.toLowerCase()).toContain("language model");
    }
  });

  it("surfaces backend detail on 422 validation errors", async () => {
    vi.stubGlobal(
      "fetch",
      mockFetch(422, { detail: "carc_code is too long" }),
    );

    await expect(explainDenial({ carc_code: "16" })).rejects.toMatchObject({
      status: 422,
      message: "carc_code is too long",
    });
  });

  it("handles non-JSON error bodies gracefully", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response("not json", {
          status: 500,
          headers: { "Content-Type": "text/plain" },
        }),
      ),
    );

    await expect(explainDenial({ carc_code: "16" })).rejects.toBeInstanceOf(
      DenialApiError,
    );
  });
});
