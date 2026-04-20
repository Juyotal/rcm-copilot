/**
 * Typed client for the Denial Decoder API.
 *
 * Mirrors the Pydantic contract in
 * backend/app/services/denial_schemas.py — keep these in sync. When the
 * backend gains an OpenAPI generator, regenerate from there; until then,
 * the hand-typed version is authoritative.
 */

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export type Confidence = "high" | "medium" | "low";

export interface DenialExplainRequest {
  carc_code: string;
  rarc_code?: string;
  payer?: string;
  claim_context?: string;
}

export interface Source {
  code: string;
  excerpt: string;
}

export interface LLMMetadata {
  model: string;
  cost_cents: number;
  latency_ms: number;
  cache_hit: boolean;
}

export interface DenialExplainResponse {
  explanation: string;
  root_cause: string;
  next_steps: string[];
  appeal_letter_draft: string;
  confidence: Confidence;
  sources: Source[];
  llm_metadata: LLMMetadata;
}

/**
 * Thrown for any non-2xx response. `status` lets callers branch on
 * 429 (rate limit) vs 502 (LLM down) vs 4xx (user error) and produce
 * different toast copy.
 */
export class DenialApiError extends Error {
  constructor(
    message: string,
    public readonly status: number,
    public readonly retryAfterSeconds?: number,
  ) {
    super(message);
    this.name = "DenialApiError";
  }
}

function userFacingMessage(status: number, fallback?: string): string {
  if (status === 401) {
    return "Your session has expired. Please sign in again.";
  }
  if (status === 429) {
    return "You've hit the rate limit. Wait a moment and try again.";
  }
  if (status === 502 || status === 503) {
    return "Our language model is temporarily unavailable. Please retry shortly.";
  }
  if (status >= 500) {
    return "Something went wrong on our end. Please retry.";
  }
  if (status === 400 || status === 422) {
    // Surface the backend's detail when it's a validation error — it's
    // already user-safe (no PHI, no stack traces).
    return fallback ?? "Please check your inputs and try again.";
  }
  return fallback ?? `Request failed (status ${status}).`;
}

export async function explainDenial(
  body: DenialExplainRequest,
  init?: {
    signal?: AbortSignal;
    /**
     * Bearer token for the request. Pass the Clerk session JWT here
     * (resolved on the client via `useAuth().getToken()`). Omitting
     * the token is allowed for tests / unauthenticated probing — the
     * server will respond 401.
     */
    token?: string | null;
  },
): Promise<DenialExplainResponse> {
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
  };
  if (init?.token) {
    headers["Authorization"] = `Bearer ${init.token}`;
  }

  const response = await fetch(`${API_URL}/api/v1/denials/explain`, {
    method: "POST",
    headers,
    body: JSON.stringify(body),
    signal: init?.signal,
  });

  if (!response.ok) {
    let detail: string | undefined;
    try {
      const data = (await response.json()) as { detail?: unknown };
      if (typeof data.detail === "string") detail = data.detail;
    } catch {
      // Body wasn't JSON — fall through to status-based message.
    }
    const retryAfter = response.headers.get("Retry-After");
    throw new DenialApiError(
      userFacingMessage(response.status, detail),
      response.status,
      retryAfter ? Number(retryAfter) : undefined,
    );
  }

  return (await response.json()) as DenialExplainResponse;
}
