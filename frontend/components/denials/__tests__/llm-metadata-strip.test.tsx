import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { LLMMetadataStrip } from "@/components/denials/llm-metadata-strip";

describe("LLMMetadataStrip", () => {
  it("renders model, cost in cents, and latency in ms under one second", () => {
    render(
      <LLMMetadataStrip
        metadata={{
          model: "claude-sonnet-4-6",
          cost_cents: 0.42,
          latency_ms: 480,
          cache_hit: false,
        }}
      />,
    );
    expect(screen.getByText("claude-sonnet-4-6")).toBeInTheDocument();
    expect(screen.getByText("0.42¢")).toBeInTheDocument();
    expect(screen.getByText("480 ms")).toBeInTheDocument();
    expect(screen.queryByText(/cached/i)).not.toBeInTheDocument();
  });

  it("renders sub-cent costs with extra precision", () => {
    // Cache hits often come in at 0.001¢ — rounding to 0.00¢ would lie
    // about how cheap they actually are.
    render(
      <LLMMetadataStrip
        metadata={{
          model: "claude-sonnet-4-6",
          cost_cents: 0.0012,
          latency_ms: 25,
          cache_hit: true,
        }}
      />,
    );
    expect(screen.getByText("0.0012¢")).toBeInTheDocument();
  });

  it("renders latency in seconds when over one second", () => {
    render(
      <LLMMetadataStrip
        metadata={{
          model: "claude-sonnet-4-6",
          cost_cents: 1.23,
          latency_ms: 2400,
          cache_hit: false,
        }}
      />,
    );
    expect(screen.getByText("2.4 s")).toBeInTheDocument();
  });

  it("flags cache hits with a 'cached' indicator", () => {
    render(
      <LLMMetadataStrip
        metadata={{
          model: "claude-sonnet-4-6",
          cost_cents: 0.0001,
          latency_ms: 14,
          cache_hit: true,
        }}
      />,
    );
    expect(screen.getByText(/cached/i)).toBeInTheDocument();
  });
});
