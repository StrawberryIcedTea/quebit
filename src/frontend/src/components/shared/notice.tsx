import { cn } from "@/lib/utils";

/** An error or warning line, tinted red. */
export function ErrorNotice({ children, className }: { children: React.ReactNode; className?: string }) {
  return (
    <div role="alert" className={cn("rounded-lg border border-danger/30 bg-danger/10 px-3 py-2 text-sm", className)}>
      {children}
    </div>
  );
}

/** The centred placeholder inside an otherwise empty card. */
export function Empty({ children }: { children: React.ReactNode }) {
  return <div className="px-4 py-10 text-center text-sm text-muted-foreground">{children}</div>;
}

/** Inline code in running text. */
export function Code({ children }: { children: React.ReactNode }) {
  return <code className="rounded bg-muted px-1 py-0.5 font-mono text-[0.9em]">{children}</code>;
}
