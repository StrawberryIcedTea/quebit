"use client";

import { TipLine, YGrid, useTip, useWidth } from "@/components/charts/chart-kit";
import { familyTotals, type Contender } from "@/lib/bench";
import { niceMax } from "@/lib/format";
import type { Metric } from "@/lib/types";

const HEIGHT = 260;
const LEFT = 46;
const RIGHT = 8;
const TOP = 10;
const BOTTOM = 30;

/** Grouped bars: one group per circuit family, one bar per compiler. */
export function FamilyChart({ contenders, caseIds, metric, what }: { contenders: Contender[]; caseIds: string[]; metric: Metric; what: string }) {
  const [ref, width] = useWidth<HTMLDivElement>();
  const { bind, layer } = useTip();
  const data = familyTotals(contenders, caseIds, metric);
  const series = contenders.filter((s) => data.some((d) => d.values[s.key] != null));
  const top = niceMax(Math.max(1, ...data.flatMap((d) => series.map((s) => d.values[s.key] ?? 0))));
  const y = (value: number) => TOP + (HEIGHT - TOP - BOTTOM) * (1 - value / top);
  const group = (width - LEFT - RIGHT) / Math.max(1, data.length);
  const bar = Math.max(4, Math.min(26, (group - 16) / Math.max(1, series.length) - 2));
  const base = y(0);

  return (
    <div ref={ref} className="relative">
      {width > 0 ? (
        <svg
          width={width}
          height={HEIGHT}
          viewBox={`0 0 ${width} ${HEIGHT}`}
          role="img"
          aria-label={`Grouped bar chart of ${what} by circuit family for each QueBit model, TKET and Qiskit`}
          className="block overflow-visible"
        >
          <YGrid top={top} y={y} left={LEFT} right={width - RIGHT} />
          {data.map((d, i) => {
            const centre = LEFT + group * i + group / 2;
            const start = centre - (series.length * (bar + 2) - 2) / 2;
            const label = group < 84 ? d.label.replace("Bernstein-Vazirani", "BV").replace("GHZ ", "") : d.label;
            return (
              <g key={d.label}>
                <text x={centre} y={HEIGHT - 8} textAnchor="middle" className="fill-muted-foreground text-[11px]">
                  {label}
                </text>
                {series.map((s, k) => {
                  const value = d.values[s.key];
                  if (value == null) return null;
                  const bx = start + k * (bar + 2);
                  const by = y(value);
                  const r = Math.min(4, bar / 2, base - by);
                  // Rounded at the data end only, square on the baseline.
                  return <path key={s.key} fill={s.color} d={`M${bx},${base}V${by + r}Q${bx},${by} ${bx + r},${by}H${bx + bar - r}Q${bx + bar},${by} ${bx + bar},${by + r}V${base}Z`} />;
                })}
                <rect
                  x={LEFT + group * i}
                  y={TOP}
                  width={group}
                  height={HEIGHT - TOP - BOTTOM}
                  fill="transparent"
                  {...bind(
                    <>
                      <b className="font-semibold">{d.label}</b>
                      {series.map((s) => (
                        <TipLine key={s.key} series={s} value={d.values[s.key]} />
                      ))}
                    </>,
                  )}
                />
              </g>
            );
          })}
        </svg>
      ) : (
        <div style={{ height: HEIGHT }} />
      )}
      {layer}
    </div>
  );
}
