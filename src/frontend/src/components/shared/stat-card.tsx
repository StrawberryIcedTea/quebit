import type { ReactNode } from "react";

import { Card, CardAction, CardDescription, CardFooter, CardHeader, CardTitle } from "@/components/ui/card";
import { cn } from "@/lib/utils";

/**
 * The app-wide stat card: a metric name, the value, an optional badge in the
 * top-right corner and an optional muted line beneath. Cards stretch to equal
 * height inside a grid.
 */
export function StatCard({
  label,
  value,
  badge,
  hint,
  className,
}: {
  label: string;
  value: ReactNode;
  /** Usually the change since the previous run. */
  badge?: ReactNode;
  hint?: ReactNode;
  className?: string;
}) {
  return (
    <Card className={cn("@container/card h-full gap-2 bg-card", className)}>
      <CardHeader variant="plain" className="gap-1.5">
        <CardDescription className="row-start-1 text-xs font-medium tracking-wide text-muted-foreground uppercase">{label}</CardDescription>
        <CardTitle className="row-start-2 text-3xl font-semibold tracking-tight tabular-nums @[250px]/card:text-[2rem]">{value}</CardTitle>
        {badge ? <CardAction>{badge}</CardAction> : null}
      </CardHeader>
      {hint ? (
        <CardFooter className="flex-col items-start gap-0.5 border-t-0 bg-transparent pt-0 text-xs">
          <div className="text-muted-foreground">{hint}</div>
        </CardFooter>
      ) : null}
    </Card>
  );
}

/** Standard responsive grid for a row of {@link StatCard}s. */
export function StatCardGrid({ children, className }: { children: ReactNode; className?: string }) {
  return <div className={cn("grid grid-cols-2 gap-4 lg:grid-cols-4", className)}>{children}</div>;
}
