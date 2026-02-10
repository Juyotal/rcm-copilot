"use client";

import { useEffect, useState } from "react";

import { getHealth, type HealthStatus } from "@/lib/api";

type HealthState =
  | { kind: "loading" }
  | { kind: "ok"; data: HealthStatus }
  | { kind: "error"; message: string };

export default function HomePage() {
  const [state, setState] = useState<HealthState>({ kind: "loading" });

  useEffect(() => {
    let cancelled = false;
    getHealth()
      .then((data) => {
        if (!cancelled) setState({ kind: "ok", data });
      })
      .catch((error: unknown) => {
        const message = error instanceof Error ? error.message : "Unknown error";
        if (!cancelled) setState({ kind: "error", message });
      });
    return () => {
      cancelled = true;
    };
  }, []);

  return (
    <main className="container flex min-h-screen flex-col items-center justify-center gap-6 py-16">
      <h1 className="text-4xl font-semibold tracking-tight">RCM Copilot</h1>
      <p className="text-muted-foreground">
        AI-powered assistant for medical billing teams.
      </p>
      <HealthBadge state={state} />
    </main>
  );
}

function HealthBadge({ state }: { state: HealthState }) {
  if (state.kind === "loading") {
    return (
      <span className="rounded-full border px-3 py-1 text-sm text-muted-foreground">
        Checking backend…
      </span>
    );
  }
  if (state.kind === "error") {
    return (
      <span className="rounded-full border border-destructive px-3 py-1 text-sm text-destructive">
        Backend unreachable: {state.message}
      </span>
    );
  }
  return (
    <span className="rounded-full border border-green-500 px-3 py-1 text-sm text-green-600">
      Backend: {state.data.status}
    </span>
  );
}
