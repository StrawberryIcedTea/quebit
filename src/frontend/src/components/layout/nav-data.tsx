import { BookOpen, ChartColumn, ChartLine, LayoutGrid, Route, Workflow } from "lucide-react";

export type NavItem = { href: string; label: string; icon: React.ReactNode };
export type NavGroup = { label: string; items: NavItem[] };

/** The pages, grouped the way the sidebar and the breadcrumbs show them. */
export const NAV_GROUPS: NavGroup[] = [
  {
    label: "Compiler",
    items: [
      { href: "/compiler", label: "Pipeline", icon: <Workflow /> },
      { href: "/routing", label: "Routing", icon: <Route /> },
    ],
  },
  {
    label: "Measure",
    items: [
      { href: "/suite", label: "Benchmark suite", icon: <LayoutGrid /> },
      { href: "/benchmarks", label: "Iterations", icon: <ChartLine /> },
      { href: "/industry", label: "Industry baselines", icon: <ChartColumn /> },
    ],
  },
  {
    label: "Learn",
    items: [{ href: "/docs", label: "Docs", icon: <BookOpen /> }],
  },
];

export function activePage(pathname: string): { group: NavGroup; item: NavItem } | null {
  for (const group of NAV_GROUPS) {
    const item = group.items.find((i) => pathname === i.href || pathname.startsWith(`${i.href}/`));
    if (item) return { group, item };
  }
  return null;
}
