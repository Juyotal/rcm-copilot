"use client";

import * as React from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { Loader2 } from "lucide-react";

import { Button } from "@/components/ui/button";
import {
  Form,
  FormControl,
  FormDescription,
  FormField,
  FormItem,
  FormLabel,
  FormMessage,
} from "@/components/ui/form";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { CodeCombobox } from "@/components/denials/code-combobox";
import {
  COMMON_CARC_CODES,
  TOP_US_PAYERS,
} from "@/components/denials/reference-data";
import {
  denialFormSchema,
  type DenialFormValues,
} from "@/components/denials/schema";

const CARC_OPTIONS = COMMON_CARC_CODES.map((c) => ({
  value: c.code,
  label: c.code,
  hint: c.description,
}));

const PAYER_OPTIONS = TOP_US_PAYERS.map((p) => ({
  value: p.name,
  label: p.name,
  hint: p.category,
}));

const CLAIM_CONTEXT_MAX = 500;

interface DenialFormProps {
  onSubmit: (values: DenialFormValues) => void;
  isPending: boolean;
}

export function DenialForm({ onSubmit, isPending }: DenialFormProps) {
  const form = useForm<DenialFormValues>({
    resolver: zodResolver(denialFormSchema),
    defaultValues: {
      carc_code: "",
      rarc_code: "",
      payer: "",
      claim_context: "",
    },
  });

  const claimContextValue = form.watch("claim_context") ?? "";

  return (
    <Form {...form}>
      <form onSubmit={form.handleSubmit(onSubmit)} className="space-y-5">
        <FormField
          control={form.control}
          name="carc_code"
          render={({ field, fieldState }) => (
            <FormItem>
              <FormLabel>
                CARC code <span className="text-destructive">*</span>
              </FormLabel>
              <FormControl>
                <CodeCombobox
                  id={field.name}
                  options={CARC_OPTIONS}
                  value={field.value ?? ""}
                  onChange={field.onChange}
                  placeholder="e.g. 16 — Claim/service lacks information"
                  ariaInvalid={!!fieldState.error}
                />
              </FormControl>
              <FormDescription>
                Start typing the code or its description.
              </FormDescription>
              <FormMessage />
            </FormItem>
          )}
        />

        <FormField
          control={form.control}
          name="rarc_code"
          render={({ field }) => (
            <FormItem>
              <FormLabel>
                RARC code{" "}
                <span className="text-xs font-normal text-muted-foreground">
                  (optional)
                </span>
              </FormLabel>
              <FormControl>
                <Input
                  placeholder="e.g. M76"
                  autoComplete="off"
                  {...field}
                  value={field.value ?? ""}
                />
              </FormControl>
              <FormMessage />
            </FormItem>
          )}
        />

        <FormField
          control={form.control}
          name="payer"
          render={({ field }) => (
            <FormItem>
              <FormLabel>
                Payer{" "}
                <span className="text-xs font-normal text-muted-foreground">
                  (optional)
                </span>
              </FormLabel>
              <FormControl>
                <CodeCombobox
                  id={field.name}
                  options={PAYER_OPTIONS}
                  value={field.value ?? ""}
                  onChange={field.onChange}
                  placeholder="Select a payer or type a name"
                />
              </FormControl>
              <FormMessage />
            </FormItem>
          )}
        />

        <FormField
          control={form.control}
          name="claim_context"
          render={({ field }) => (
            <FormItem>
              <FormLabel>
                Claim context{" "}
                <span className="text-xs font-normal text-muted-foreground">
                  (optional)
                </span>
              </FormLabel>
              <FormControl>
                <Textarea
                  placeholder="Paste the denial line item, claim notes, or any context that might help…"
                  className="min-h-[120px] resize-none"
                  maxLength={CLAIM_CONTEXT_MAX}
                  {...field}
                  value={field.value ?? ""}
                />
              </FormControl>
              <div className="flex items-center justify-between">
                <FormDescription>
                  No PHI please — we strip but prefer you redact first.
                </FormDescription>
                <span
                  className={
                    claimContextValue.length > CLAIM_CONTEXT_MAX - 50
                      ? "text-xs text-amber-600"
                      : "text-xs text-muted-foreground"
                  }
                >
                  {claimContextValue.length} / {CLAIM_CONTEXT_MAX}
                </span>
              </div>
              <FormMessage />
            </FormItem>
          )}
        />

        <Button
          type="submit"
          variant="brand"
          size="lg"
          className="w-full"
          disabled={isPending}
        >
          {isPending ? (
            <>
              <Loader2 className="mr-2 h-4 w-4 animate-spin" />
              Decoding…
            </>
          ) : (
            "Decode denial"
          )}
        </Button>
      </form>
    </Form>
  );
}
