import { Badge } from "@/components/ui/badge";
import type { Confidence } from "@/lib/api/denials";

const COPY: Record<Confidence, { label: string; variant: "success" | "warning" | "destructive" }> = {
  high: { label: "High confidence", variant: "success" },
  medium: { label: "Medium confidence", variant: "warning" },
  low: { label: "Low confidence", variant: "destructive" },
};

export function ConfidenceBadge({ confidence }: { confidence: Confidence }) {
  const { label, variant } = COPY[confidence];
  return <Badge variant={variant}>{label}</Badge>;
}
