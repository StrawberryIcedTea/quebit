import { cn } from "@/lib/utils";

/**
 * The standard page content frame (shadcn dashboard-01 convention): a
 * container-query scope with the universal vertical rhythm and gutters —
 * `gap-4 py-4 md:gap-6 md:py-6` + `px-4 lg:px-6`. It sits directly inside
 * the AppShell's inset content area; every routed page renders inside this
 * unless it is deliberately full-bleed (globe, canvas editor) or chrome-less
 * (login, share links).
 *
 * Keep page-level margins/padding here and only here — pages must not add
 * their own outer `p-*` / `mx-auto` wrappers. Full-bleed children inside a
 * page can escape the gutters with `-mx-4 lg:-mx-6`.
 */
export function PageContainer({
  className,
  children,
}: {
  className?: string;
  children: React.ReactNode;
}) {
  return (
    <div
      className={cn(
        "@container/main flex flex-1 flex-col gap-4 px-4 py-4 md:gap-6 md:py-6 lg:px-6",
        className,
      )}
    >
      {children}
    </div>
  );
}
