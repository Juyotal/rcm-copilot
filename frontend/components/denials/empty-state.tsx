import { FileSearch } from "lucide-react";

export function EmptyState() {
  return (
    <div className="flex h-full flex-col items-center justify-center gap-3 py-16 text-center">
      <div className="rounded-full bg-muted p-4">
        <FileSearch className="h-8 w-8 text-muted-foreground" />
      </div>
      <h3 className="text-base font-medium">No denial decoded yet</h3>
      <p className="max-w-sm text-sm text-muted-foreground">
        Enter a CARC code on the left and we&apos;ll explain it in plain English
        and draft an appeal letter you can copy straight into your payer
        portal.
      </p>
    </div>
  );
}
