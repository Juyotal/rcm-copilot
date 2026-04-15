"use client";

import * as React from "react";
import { Check, Copy, Pencil, RotateCcw } from "lucide-react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";

interface AppealLetterPanelProps {
  draft: string;
}

export function AppealLetterPanel({ draft }: AppealLetterPanelProps) {
  const [editing, setEditing] = React.useState(false);
  const [value, setValue] = React.useState(draft);
  const [copied, setCopied] = React.useState(false);

  // If the backend returns a new draft (new submission), reset local state.
  React.useEffect(() => {
    setValue(draft);
    setEditing(false);
  }, [draft]);

  async function handleCopy() {
    try {
      await navigator.clipboard.writeText(value);
      setCopied(true);
      toast.success("Appeal letter copied to clipboard");
      setTimeout(() => setCopied(false), 2000);
    } catch {
      toast.error("Couldn't access clipboard. Select and copy manually.");
    }
  }

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-end gap-2">
        {editing ? (
          <Button
            type="button"
            size="sm"
            variant="ghost"
            onClick={() => {
              setValue(draft);
              setEditing(false);
            }}
          >
            <RotateCcw className="mr-1 h-4 w-4" />
            Reset
          </Button>
        ) : (
          <Button
            type="button"
            size="sm"
            variant="ghost"
            onClick={() => setEditing(true)}
          >
            <Pencil className="mr-1 h-4 w-4" />
            Edit
          </Button>
        )}
        <Button type="button" size="sm" variant="outline" onClick={handleCopy}>
          {copied ? (
            <>
              <Check className="mr-1 h-4 w-4" />
              Copied
            </>
          ) : (
            <>
              <Copy className="mr-1 h-4 w-4" />
              Copy
            </>
          )}
        </Button>
      </div>
      {editing ? (
        <Textarea
          value={value}
          onChange={(e) => setValue(e.target.value)}
          className="min-h-[320px] font-mono text-sm leading-relaxed"
          aria-label="Appeal letter draft"
        />
      ) : (
        <pre className="whitespace-pre-wrap rounded-md border bg-muted/30 p-4 font-mono text-sm leading-relaxed text-foreground">
          {value}
        </pre>
      )}
    </div>
  );
}
