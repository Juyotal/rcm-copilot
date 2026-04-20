"use client";

import { useAuth } from "@clerk/nextjs";
import { useMutation } from "@tanstack/react-query";
import { toast } from "sonner";

import {
  Card,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { DenialForm } from "@/components/denials/denial-form";
import { DenialResults } from "@/components/denials/denial-results";
import { ResultsSkeleton } from "@/components/denials/results-skeleton";
import { EmptyState } from "@/components/denials/empty-state";
import { ErrorState } from "@/components/denials/error-state";
import { LLMMetadataStrip } from "@/components/denials/llm-metadata-strip";
import type { DenialFormValues } from "@/components/denials/schema";
import {
  DenialApiError,
  explainDenial,
  type DenialExplainRequest,
  type DenialExplainResponse,
} from "@/lib/api/denials";

export default function DenialDecodePage() {
  const { getToken } = useAuth();

  const mutation = useMutation<
    DenialExplainResponse,
    Error,
    DenialExplainRequest
  >({
    mutationFn: async (body) => {
      // Clerk-issued JWTs are short-lived (~1 min by default and
      // auto-refreshed by the SDK); fetching one per request is the
      // documented pattern and is just a memory read after the first
      // call within the token's lifetime.
      const token = await getToken();
      return explainDenial(body, { token });
    },
    onSuccess: (data) => {
      const cached = data.llm_metadata.cache_hit ? " (cached)" : "";
      toast.success(`Denial decoded${cached}`);
    },
    onError: (error) => {
      toast.error(error.message);
    },
  });

  function handleSubmit(values: DenialFormValues) {
    // zod has already stripped empty optional fields to undefined.
    const body: DenialExplainRequest = {
      carc_code: values.carc_code,
      rarc_code: values.rarc_code,
      payer: values.payer,
      claim_context: values.claim_context,
    };
    mutation.mutate(body);
  }

  const errorMessage =
    mutation.error instanceof DenialApiError
      ? mutation.error.message
      : mutation.error?.message;

  return (
    <main className="min-h-screen bg-muted/20">
      <div className="container max-w-7xl py-8 md:py-12">
        <header className="mb-8 space-y-2">
          <p className="text-sm font-medium uppercase tracking-wide text-brand">
            Denial Decoder
          </p>
          <h1 className="text-3xl font-semibold tracking-tight md:text-4xl">
            Decode a denial in seconds
          </h1>
          <p className="max-w-2xl text-muted-foreground">
            Paste in a CARC (and any extra context you have). We&apos;ll explain
            what it means in plain English, why it probably happened, what to
            do next, and draft an appeal letter you can send.
          </p>
        </header>

        <div className="grid grid-cols-1 gap-6 lg:grid-cols-5">
          <Card className="lg:col-span-2">
            <CardHeader>
              <CardTitle>Denial details</CardTitle>
              <CardDescription>
                Only the CARC code is required.
              </CardDescription>
            </CardHeader>
            <CardContent>
              <DenialForm
                onSubmit={handleSubmit}
                isPending={mutation.isPending}
              />
            </CardContent>
          </Card>

          <Card className="lg:col-span-3">
            <CardHeader>
              <CardTitle>Results</CardTitle>
              <CardDescription>
                Plain-English breakdown, root cause, next steps, and a draft
                appeal letter.
              </CardDescription>
            </CardHeader>
            <CardContent className="min-h-[420px]">
              {mutation.isPending ? (
                <ResultsSkeleton />
              ) : mutation.isError ? (
                <ErrorState
                  message={errorMessage ?? "Unknown error"}
                  onRetry={() => mutation.reset()}
                />
              ) : mutation.data ? (
                <DenialResults data={mutation.data} />
              ) : (
                <EmptyState />
              )}
            </CardContent>
            {mutation.data && (
              <CardFooter className="border-t pt-4">
                <LLMMetadataStrip metadata={mutation.data.llm_metadata} />
              </CardFooter>
            )}
          </Card>
        </div>
      </div>
    </main>
  );
}
