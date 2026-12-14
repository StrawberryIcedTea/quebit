import { range } from "@/lib/format";
import type { Chip, TraceStep } from "@/lib/types";
import { cn } from "@/lib/utils";

type Point = [number, number];

/** Where to draw each physical qubit, by chip shape. */
export function chipPositions(chip: Chip): { points: Point[]; width: number; height: number } {
  const n = chip.n;
  const spacing = n > 40 ? 60 : 76;
  let points: Point[];
  if (chip.positions) {
    points = chip.positions.map(([px, py]) => [px * spacing, py * spacing]);
  } else if (chip.shape === "grid") {
    const cols = chip.cols ?? n;
    points = range(n).map((i) => [(i % cols) * spacing, Math.floor(i / cols) * spacing]);
  } else if (chip.shape === "line") {
    const perRow = Math.min(n, 10); // long lines snake back and forth
    points = range(n).map((i) => {
      const row = Math.floor(i / perRow);
      const col = i % perRow;
      return [(row % 2 ? perRow - 1 - col : col) * spacing, row * spacing];
    });
  } else {
    const onCircle = chip.shape === "star" ? n - 1 : n;
    const radius = Math.max(70, (onCircle * spacing) / (2 * Math.PI));
    const around = (k: number): Point => [
      radius * Math.cos(-Math.PI / 2 + (2 * Math.PI * k) / onCircle),
      radius * Math.sin(-Math.PI / 2 + (2 * Math.PI * k) / onCircle),
    ];
    points = chip.shape === "star" ? range(n).map((i) => (i === 0 ? [0, 0] : around(i - 1))) : range(n).map(around);
  }
  const minX = Math.min(...points.map((p) => p[0]));
  const minY = Math.min(...points.map((p) => p[1]));
  const pad = 34;
  points = points.map(([px, py]) => [px - minX + pad, py - minY + pad]);
  return {
    points,
    width: Math.max(...points.map((p) => p[0])) + pad + 14,
    height: Math.max(...points.map((p) => p[1])) + pad + 8,
  };
}

/**
 * The chip as a graph: rings are physical qubits, lines are connections, and
 * the dark discs are program qubits sitting on them. Discs slide when the
 * placement changes, so a SWAP is seen as two discs trading places.
 */
export function ChipView({
  chip,
  placement,
  active,
  used,
}: {
  chip: Chip;
  /** placement[program_qubit] = physical qubit, right now. */
  placement: number[];
  /** The step being shown, whose qubits and connection are highlighted. */
  active: TraceStep | null;
  /** Program qubits the circuit actually uses; the rest are drawn faint. */
  used: Set<number>;
}) {
  const { points, width, height } = chipPositions(chip);
  const kind = active ? (active.inserted ? "swap" : "gate") : null;
  const lit = new Set(active?.qubits ?? []);
  const litEdge = active && active.qubits.length === 2 ? [...active.qubits].sort((a, b) => a - b).join("-") : null;
  const tone = kind === "swap" ? "stroke-warning" : "stroke-info";

  return (
    <svg width={width} height={height} viewBox={`0 0 ${width} ${height}`} role="img" aria-label="Chip layout with the current position of each program qubit" className="mx-auto block h-auto max-w-full">
      {chip.connections.map(([a, b]) => (
        <line
          key={`${a}-${b}`}
          x1={points[a][0]}
          y1={points[a][1]}
          x2={points[b][0]}
          y2={points[b][1]}
          strokeLinecap="round"
          className={cn("transition-[stroke] duration-200", litEdge === `${a}-${b}` ? `${tone} stroke-[5]` : "stroke-border stroke-[3]")}
        />
      ))}
      {points.map(([px, py], i) => (
        <g key={i}>
          <circle cx={px} cy={py} r={22} className={cn("fill-card transition-[stroke] duration-200", lit.has(i) ? `${tone} stroke-[3]` : "stroke-border stroke-2")} />
          <text x={px + 26} y={py + 27} textAnchor="middle" className="fill-muted-foreground font-mono text-[10px]">
            p{i}
          </text>
        </g>
      ))}
      {placement.map((physical, q) => (
        <g key={q} style={{ transform: `translate(${points[physical][0]}px, ${points[physical][1]}px)` }} className="transition-transform duration-[400ms] ease-in-out motion-reduce:transition-none">
          <circle r={14} className={used.has(q) ? "fill-primary" : "fill-muted"} />
          <text textAnchor="middle" dominantBaseline="central" className={cn("font-mono text-[11px] font-medium", used.has(q) ? "fill-primary-foreground" : "fill-muted-foreground")}>
            q{q}
          </text>
        </g>
      ))}
    </svg>
  );
}
