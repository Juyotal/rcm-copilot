import { Zap } from "lucide-react";

import type { LLMMetadata } from "@/lib/api/denials";

function formatCents(cents: number): string {
  // The backend returns floats like 0.0421 (¢). Show 3 decimals when the
  // value is sub-cent, otherwise 2 — billers care that we're cheap, not
  // about trailing zeros.
  return cents < 0.01 ? `${cents.toFixed(4)}¢` : `${cents.toFixed(2)}¢`;
}

function formatLatency(ms: number): string {
  return ms < 1000 ? `${ms} ms` : `${(ms / 1000).toFixed(1)} s`;
}

export function LLMMetadataStrip({ metadata }: { metadata: LLMMetadata }) {
  return (
    <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-muted-foreground">
      <span className="font-mono">{metadata.model}</span>
      <span aria-hidden="true">·</span>
      <span>{formatCents(metadata.cost_cents)}</span>
      <span aria-hidden="true">·</span>
      <span>{formatLatency(metadata.latency_ms)}</span>
      {metadata.cache_hit && (
        <>
          <span aria-hidden="true">·</span>
          <span className="inline-flex items-center gap-1 text-emerald-700 dark:text-emerald-400">
            <Zap className="h-3 w-3" />
            cached
          </span>
        </>
      )}
    </div>
  );
}
