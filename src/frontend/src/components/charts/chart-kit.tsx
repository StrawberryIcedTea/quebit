"use client";

import * as React from "react";

import { fmt } from "@/lib/format";
import type { Series } from "@/lib/bench";

/** The width of an element, kept up to date as the page is resized. */
export function useWidth<T extends HTMLElement>(): [React.RefObject<T | null>, number] {
  const ref = React.useRef<T>(null);
  const [width, setWidth] = React.useState(0);
  React.useEffect(() => {
    const element = ref.current;
    if (!element) return;
    const observer = new ResizeObserver(([entry]) => setWidth(Math.floor(entry.contentRect.width)));
    observer.observe(element);
    return () => observer.disconnect();
  }, []);
  return [ref, width];
}

type Tip = { x: number; y: number; content: React.ReactNode };

/** A tooltip that follows the pointer. Spread `bind(content)` on the hover target and render `layer`. */
export function useTip() {
  const [tip, setTip] = React.useState<Tip | null>(null);
  const bind = (content: React.ReactNode) => ({
    onMouseMove: (event: React.MouseEvent) => setTip({ x: event.clientX, y: event.clientY, content }),
    onMouseLeave: () => setTip(null),
  });
  const layer = tip ? (
    <div
      role="tooltip"
      className="pointer-events-none fixed z-50 min-w-36 -translate-y-full rounded-lg border bg-popover px-3 py-2 text-xs text-popover-foreground shadow-md"
      style={{ left: Math.min(tip.x + 14, (typeof window === "undefined" ? 9999 : window.innerWidth) - 200), top: tip.y - 12 }}
    >
      {tip.content}
    </div>
  ) : null;
  return { bind, layer };
}

export function Dot({ color }: { color: string }) {
  return <i className="inline-block size-2.5 shrink-0 rounded-full" style={{ background: color }} />;
}

/** One line of a tooltip: a series and its value. */
export function TipLine({ series, value }: { series: Series; value: number | null | undefined }) {
  return (
    <div className="mt-1 flex items-center justify-between gap-4">
      <span className="inline-flex items-center gap-1.5 text-muted-foreground">
        <Dot color={series.color} />
        {series.name}
      </span>
      <span className="font-medium tabular-nums">{value == null ? "–" : fmt(value)}</span>
    </div>
  );
}

export function Legend({ series }: { series: Series[] }) {
  return (
    <div className="flex flex-wrap gap-x-4 gap-y-1.5 text-xs text-muted-foreground">
      {series.map((s) => (
        <span key={s.key} className="inline-flex items-center gap-1.5">
          <Dot color={s.color} />
          {s.name}
        </span>
      ))}
    </div>
  );
}

/** Horizontal gridlines with their values on the left, shared by the two vertical charts. */
export function YGrid({ top, y, left, right }: { top: number; y: (value: number) => number; left: number; right: number }) {
  return (
    <>
      {[0, 1, 2, 3, 4].map((k) => {
        const value = (top * k) / 4;
        return (
          <g key={k}>
            <line x1={left} x2={right} y1={y(value)} y2={y(value)} className="stroke-border" />
            <text x={left - 8} y={y(value) + 4} textAnchor="end" className="fill-muted-foreground text-[11px] tabular-nums">
              {fmt(value)}
            </text>
          </g>
        );
      })}
    </>
  );
}
