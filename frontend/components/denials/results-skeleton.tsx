import { Skeleton } from "@/components/ui/skeleton";

/**
 * Placeholder shown while the explain mutation is in flight.
 *
 * Mirrors the rough shape of DenialResults — a tab bar, a paragraph
 * block, and a footer strip — so the page doesn't jump when real
 * content lands.
 */
export function ResultsSkeleton() {
  return (
    <div className="space-y-6" aria-busy="true" aria-live="polite">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex gap-2">
          <Skeleton className="h-10 w-28" />
          <Skeleton className="h-10 w-28" />
          <Skeleton className="h-10 w-28" />
          <Skeleton className="h-10 w-28" />
        </div>
        <Skeleton className="h-6 w-32 rounded-full" />
      </div>
      <div className="space-y-2">
        <Skeleton className="h-4 w-full" />
        <Skeleton className="h-4 w-[92%]" />
        <Skeleton className="h-4 w-[88%]" />
        <Skeleton className="h-4 w-[60%]" />
      </div>
      <div className="space-y-2 border-t pt-4">
        <Skeleton className="h-3 w-24" />
        <Skeleton className="h-20 w-full" />
        <Skeleton className="h-20 w-full" />
      </div>
    </div>
  );
}
