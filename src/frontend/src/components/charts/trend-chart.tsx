"use client";

import { TipLine, YGrid, useTip, useWidth } from "@/components/charts/chart-kit";
import { TOOL_SERIES, runsOf, toolOf, type Bench, type Series } from "@/lib/bench";
import { fmt, niceMax } from "@/lib/format";

const HEIGHT = 250;
const LEFT = 46;
const TOP = 10;
const BOTTOM = 30;

/**
 * Total two-qubit gates for every recorded run, in the order they were
 * recorded: one line per model, with Qiskit and TKET as flat reference lines.
 */
export function TrendChart({ bench }: { bench: Bench }) {
  const [ref, width] = useWidth<HTMLDivElement>();
  const { bind, layer } = useTip();
  const runs = bench.runs;
  const models = bench.models.filter((m) => runsOf(bench, m.key).length);
  const colorOf = Object.fromEntries(models.map((m) => [m.key, m]));
  const refs = TOOL_SERIES.flatMap((series) => {
    const tool = toolOf(bench, series.key);
    return tool ? [{ series, value: tool.totals.two_qubit_out }] : [];
  });

  // Each line is named at its right-hand end, so leave room for the longest name.
  const ends: { series: Series; value: number }[] = [
    ...models.map((m) => ({ series: m, value: runsOf(bench, m.key).at(-1)!.totals.two_qubit_out })),
    ...refs,
  ];
  const longest = Math.max(...ends.map((e) => `${e.series.name} ${fmt(e.value)}`.length));
  const right = Math.min(width / 3, Math.max(92, 26 + 6.6 * longest));
  const plotRight = width - right;
  const top = niceMax(Math.max(...runs.map((r) => r.totals.two_qubit_out), ...refs.map((r) => r.value)));
  const y = (value: number) => TOP + (HEIGHT - TOP - BOTTOM) * (1 - value / top);
  const x = (i: number) => (runs.length === 1 ? (LEFT + plotRight) / 2 : LEFT + 16 + ((plotRight - LEFT - 32) * i) / (runs.length - 1));
  const band = runs.length === 1 ? plotRight - LEFT : (plotRight - LEFT - 32) / (runs.length - 1);
  const every = Math.ceil(runs.length / Math.max(1, Math.floor((plotRight - LEFT) / 90)));

  // Nudge the end labels apart if they would overlap.
  const labels = ends.map((e) => ({ ...e, at: y(e.value) })).sort((a, b) => a.at - b.at);
  for (let i = 1; i < labels.length; i++) labels[i].at = Math.max(labels[i].at, labels[i - 1].at + 14);
  const overflow = labels.length ? Math.max(0, labels[labels.length - 1].at - (HEIGHT - BOTTOM)) : 0;

  return (
    <div ref={ref} className="relative">
      {width > 0 ? (
        <svg
          width={width}
          height={HEIGHT}
          viewBox={`0 0 ${width} ${HEIGHT}`}
          role="img"
          aria-label="Line chart of total two-qubit gates for each recorded run, one line per model, with Qiskit and TKET totals as reference lines"
          className="block overflow-visible"
        >
          <YGrid top={top} y={y} left={LEFT} right={plotRight} />
          {runs.map((run, i) =>
            i % every === 0 || i === runs.length - 1 ? (
              <text key={run.id} x={x(i)} y={HEIGHT - 8} textAnchor="middle" className="fill-muted-foreground text-[11px]">
                {run.label.length > 16 ? run.label.slice(0, 15) + "…" : run.label}
              </text>
            ) : null,
          )}
          {refs.map((r) => (
            <line key={r.series.key} x1={LEFT} x2={plotRight} y1={y(r.value)} y2={y(r.value)} stroke={r.series.color} strokeWidth={2} />
          ))}
          {models.map((m) => (
            <polyline
              key={m.key}
              fill="none"
              stroke={m.color}
              strokeWidth={2}
              strokeLinejoin="round"
              points={runs.flatMap((run, i) => (run.model === m.key ? [`${x(i)},${y(run.totals.two_qubit_out)}`] : [])).join(" ")}
            />
          ))}
          {runs.map((run, i) => (
            <circle key={run.id} cx={x(i)} cy={y(run.totals.two_qubit_out)} r={5} fill={colorOf[run.model].color} strokeWidth={2} className="stroke-card" />
          ))}
          {labels.map((label) => (
            <g key={label.series.key}>
              <circle cx={plotRight + 10} cy={label.at - overflow} r={3.5} fill={label.series.color} />
              <text x={plotRight + 18} y={label.at - overflow + 4} className="fill-foreground text-[11px] font-medium">
                {label.series.name} {fmt(label.value)}
              </text>
            </g>
          ))}
          {runs.map((run, i) => (
            <rect
              key={run.id}
              x={x(i) - band / 2}
              y={TOP}
              width={band}
              height={HEIGHT - TOP - BOTTOM}
              fill="transparent"
              {...bind(
                <>
                  <b className="font-semibold">{run.label}</b>
                  <TipLine series={colorOf[run.model]} value={run.totals.two_qubit_out} />
                  {refs.map((r) => (
                    <TipLine key={r.series.key} series={r.series} value={r.value} />
                  ))}
                </>,
              )}
            />
          ))}
        </svg>
      ) : (
        <div style={{ height: HEIGHT }} />
      )}
      {layer}
    </div>
  );
}
