"use client";

import { CheckCircle2 } from "lucide-react";

import {
  Tabs,
  TabsContent,
  TabsList,
  TabsTrigger,
} from "@/components/ui/tabs";
import { Badge } from "@/components/ui/badge";
import { ConfidenceBadge } from "@/components/denials/confidence-badge";
import { AppealLetterPanel } from "@/components/denials/appeal-letter-panel";
import type { DenialExplainResponse } from "@/lib/api/denials";

interface DenialResultsProps {
  data: DenialExplainResponse;
}

export function DenialResults({ data }: DenialResultsProps) {
  return (
    <Tabs defaultValue="explanation" className="w-full">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <TabsList className="flex-wrap">
          <TabsTrigger value="explanation">Explanation</TabsTrigger>
          <TabsTrigger value="root-cause">Root cause</TabsTrigger>
          <TabsTrigger value="next-steps">Next steps</TabsTrigger>
          <TabsTrigger value="appeal">Appeal letter</TabsTrigger>
        </TabsList>
        <ConfidenceBadge confidence={data.confidence} />
      </div>

      <TabsContent value="explanation">
        <div className="space-y-4">
          <p className="whitespace-pre-wrap text-sm leading-relaxed">
            {data.explanation}
          </p>
          {data.sources.length > 0 && (
            <div className="space-y-2 border-t pt-4">
              <p className="text-xs font-medium uppercase tracking-wide text-muted-foreground">
                Cited sources
              </p>
              <ul className="space-y-2">
                {data.sources.map((source) => (
                  <li
                    key={source.code}
                    className="rounded-md border bg-muted/30 p-3 text-sm"
                  >
                    <Badge variant="outline" className="mb-1.5 font-mono">
                      {source.code}
                    </Badge>
                    <p className="text-muted-foreground">{source.excerpt}</p>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      </TabsContent>

      <TabsContent value="root-cause">
        <p className="whitespace-pre-wrap text-sm leading-relaxed">
          {data.root_cause}
        </p>
      </TabsContent>

      <TabsContent value="next-steps">
        <ol className="space-y-3">
          {data.next_steps.map((step, idx) => (
            <li key={idx} className="flex gap-3 text-sm leading-relaxed">
              <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0 text-brand" />
              <span>{step}</span>
            </li>
          ))}
        </ol>
      </TabsContent>

      <TabsContent value="appeal">
        <AppealLetterPanel draft={data.appeal_letter_draft} />
      </TabsContent>
    </Tabs>
  );
}
