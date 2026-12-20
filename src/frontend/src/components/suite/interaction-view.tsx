"use client";

import * as React from "react";

import { chipPositions } from "@/components/compiler/chip-view";
import { fmt } from "@/lib/format";
import type { SuiteCaseDetail } from "@/lib/types";
import { cn } from "@/lib/utils";

/** How many interacting pairs start as neighbours, and the average distance, for one circuit. */
export function pairStats(detail: SuiteCaseDetail) {
  const pairs = detail.pairs.length;
  const neighbours = detail.pairs.filter((p) => p.distance === 1).length;
  const gates = detail.pairs.reduce((sum, p) => sum + p.gates, 0);
  const distance = gates ? detail.pairs.reduce((sum, p) => sum + p.gates * p.distance, 0) / gates : 0;
  return { pairs, neighbours, apart: pairs - neighbours, distance };
}

/**
 * The chip with program qubit i sitting on physical qubit i, and a line for
 * every pair of qubits the circuit makes interact. A pair that is already on
 * a connection is a straight green line along it: its gates need no SWAP. A
 * pair that is apart is a curved amber line: those are what routing has to
 * fix. Point at a qubit to see only its pairs.
 */
export function InteractionView({ detail, className }: { detail: SuiteCaseDetail; className?: string }) {
  const [hovered, setHovered] = React.useState<number | null>(null);
  const { points, width, height } = chipPositions(detail.chip_spec);
  const used = new Set(detail.pairs.flatMap((p) => [p.a, p.b]));
  const apartCount = detail.pairs.filter((p) => p.distance > 1).length;
  // Dense circuits (all pairs has 2,016 lines at 64 qubits) would be a solid block at full strength.
  const faint = Math.min(0.75, Math.max(0.07, 45 / Math.max(apartCount, 1)));
  const partners = hovered === null ? [] : detail.pairs.filter((p) => p.a === hovered || p.b === hovered);

  return (
    <figure className={cn("flex flex-col gap-2", className)}>
      <svg
        viewBox={`0 0 ${width} ${height}`}
        role="img"
        aria-label={`Chip with ${detail.pairs.length} interacting pairs of qubits drawn on it`}
        className="mx-auto block h-auto w-full"
        style={{ maxWidth: width }}
        onMouseLeave={() => setHovered(null)}
      >
        {detail.chip_spec.connections.map(([a, b]) => (
          <line key={`c${a}-${b}`} x1={points[a][0]} y1={points[a][1]} x2={points[b][0]} y2={points[b][1]} className="stroke-border" strokeWidth={2} />
        ))}
        {detail.pairs.map((pair) => {
          const [x1, y1] = points[pair.a];
          const [x2, y2] = points[pair.b];
          const mine = hovered !== null && (pair.a === hovered || pair.b === hovered);
          const dimmed = hovered !== null && !mine;
          if (pair.distance === 1) {
            return (
              <line
                key={`p${pair.a}-${pair.b}`}
                x1={x1}
                y1={y1}
                x2={x2}
                y2={y2}
                strokeLinecap="round"
                strokeWidth={5}
                className="stroke-success"
                opacity={dimmed ? 0.12 : 0.9}
              />
            );
          }
          // Bow the line sideways so pairs along the same row do not hide each other.
          const bow = 0.22;
          const cx = (x1 + x2) / 2 - (y2 - y1) * bow;
          const cy = (y1 + y2) / 2 + (x2 - x1) * bow;
          return (
            <path
              key={`p${pair.a}-${pair.b}`}
              d={`M ${x1} ${y1} Q ${cx} ${cy} ${x2} ${y2}`}
              fill="none"
              strokeWidth={mine ? 2.5 : 1.5}
              className="stroke-warning"
              opacity={mine ? 0.95 : dimmed ? 0.02 : faint}
            />
          );
        })}
        {points.map(([px, py], q) => (
          <g key={q} onMouseEnter={() => setHovered(used.has(q) ? q : null)} className={used.has(q) ? "cursor-default" : undefined}>
            <circle cx={px} cy={py} r={18} fill="transparent" />
            <circle
              cx={px}
              cy={py}
              r={12}
              strokeWidth={2}
              className={cn(
                "stroke-background",
                hovered === q ? "fill-foreground" : q < detail.qubits && used.has(q) ? "fill-primary" : "fill-muted",
              )}
            />
            <text
              x={px}
              y={py}
              textAnchor="middle"
              dominantBaseline="central"
              className={cn("pointer-events-none font-mono text-[9px] font-medium", used.has(q) ? "fill-primary-foreground" : "fill-muted-foreground")}
            >
              {q}
            </text>
          </g>
        ))}
      </svg>
      <figcaption className="min-h-10 text-center text-xs text-muted-foreground">
        {hovered === null ? (
          "Point at a qubit to see only the pairs it is in."
        ) : (
          <>
            <span className="font-medium text-foreground">q{hovered}</span> shares gates with {fmt(partners.length)} {partners.length === 1 ? "qubit" : "qubits"},{" "}
            {fmt(partners.filter((p) => p.distance === 1).length)} of them a neighbour here
            {partners.length ? `; the furthest is ${Math.max(...partners.map((p) => p.distance))} connections away.` : "."}
          </>
        )}
      </figcaption>
    </figure>
  );
}

/** What the two kinds of line mean. Identity is carried by shape as well as colour. */
export function InteractionLegend() {
  return (
    <ul className="flex flex-wrap items-center gap-x-5 gap-y-1 text-xs text-muted-foreground">
      <li className="flex items-center gap-2">
        <svg width="28" height="10" aria-hidden="true">
          <line x1="2" y1="5" x2="26" y2="5" strokeWidth="5" strokeLinecap="round" className="stroke-success" />
        </svg>
        Pair already on a connection: no SWAP needed
      </li>
      <li className="flex items-center gap-2">
        <svg width="28" height="12" aria-hidden="true">
          <path d="M 2 10 Q 14 -4 26 10" fill="none" strokeWidth="1.5" className="stroke-warning" />
        </svg>
        Pair apart: routing has to bring them together
      </li>
    </ul>
  );
}
