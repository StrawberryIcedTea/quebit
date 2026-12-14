"use client";

import { useTip, useWidth } from "@/components/charts/chart-kit";
import type { Contender } from "@/lib/bench";
import { fmt, seconds } from "@/lib/format";

const ROW = 30;
const TOP = 8;
const BOTTOM = 28;
const RIGHT = 72;

/**
 * Compile time for the whole suite: one dot per compiler on a logarithmic
 * axis. Dots, not bars: a bar's length only means something when the axis
 * starts at zero, and a log axis cannot.
 */
export function TimeChart({ contenders }: { contenders: Contender[] }) {
  const [ref, width] = useWidth<HTMLDivElement>();
  const { bind, layer } = useTip();
  const rows = contenders.map((c) => ({ ...c, seconds: c.totals.time_ms / 1000 })).filter((r) => r.seconds > 0);
  const height = TOP + rows.length * ROW + BOTTOM;
  if (!rows.length) return null;

  const left = Math.min(width / 2.5, 16 + Math.max(...rows.map((r) => r.name.length)) * 6.6);
  const low = Math.floor(Math.log10(Math.min(...rows.map((r) => r.seconds))));
  const high = Math.ceil(Math.log10(Math.max(...rows.map((r) => r.seconds))));
  const x = (value: number) => left + ((width - left - RIGHT) * (Math.log10(value) - low)) / Math.max(1, high - low);
  const ticks = Array.from({ length: high - low + 1 }, (_, i) => 10 ** (low + i));

  return (
    <div ref={ref} className="relative">
      {width > 0 ? (
        <svg
          width={width}
          height={height}
          viewBox={`0 0 ${width} ${height}`}
          role="img"
          aria-label="Dot plot of total compile time in seconds for each QueBit model, TKET and Qiskit, on a logarithmic axis"
          className="block overflow-visible"
        >
          {ticks.map((tick) => (
            <g key={tick}>
              <line x1={x(tick)} x2={x(tick)} y1={TOP} y2={height - BOTTOM} className="stroke-border" />
              <text x={x(tick)} y={height - 8} textAnchor="middle" className="fill-muted-foreground text-[11px] tabular-nums">
                {tick >= 1 ? fmt(tick) : tick} s
              </text>
            </g>
          ))}
          {rows.map((row, i) => {
            const cy = TOP + i * ROW + ROW / 2;
            return (
              <g key={row.key}>
                <text x={left - 12} y={cy + 4} textAnchor="end" className="fill-foreground text-[11px]">
                  {row.name}
                </text>
                <line x1={left} x2={x(row.seconds)} y1={cy} y2={cy} strokeWidth={2} className="stroke-border" />
                <circle cx={x(row.seconds)} cy={cy} r={6} fill={row.color} strokeWidth={2} className="stroke-card" />
                <text x={x(row.seconds) + 12} y={cy + 4} className="fill-foreground text-[11px] font-medium tabular-nums">
                  {seconds(row.seconds)}
                </text>
                <rect
                  x={0}
                  y={cy - ROW / 2}
                  width={width}
                  height={ROW}
                  fill="transparent"
                  {...bind(
                    <>
                      <b className="font-semibold">{row.name}</b>
                      <div className="mt-1 flex justify-between gap-4">
                        <span className="text-muted-foreground">Whole suite</span>
                        <span className="font-medium tabular-nums">{seconds(row.seconds)}</span>
                      </div>
                      <div className="mt-1 flex justify-between gap-4">
                        <span className="text-muted-foreground">Two-qubit gates</span>
                        <span className="font-medium tabular-nums">{fmt(row.totals.two_qubit_out)}</span>
                      </div>
                    </>,
                  )}
                />
              </g>
            );
          })}
        </svg>
      ) : (
        <div style={{ height }} />
      )}
      {layer}
    </div>
  );
}
