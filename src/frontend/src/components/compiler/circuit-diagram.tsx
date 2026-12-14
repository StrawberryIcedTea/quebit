import { fmt, gateText } from "@/lib/format";
import type { Gate } from "@/lib/types";

/** Longer circuits are cut off here: the drawing gets too wide to be useful. */
export const DIAGRAM_LIMIT = 600;

const COLUMN = 34;
const ROW = 34;
const LEFT = 40;
const TOP = 18;

/**
 * A circuit drawn the usual way: one horizontal wire per qubit, time running
 * left to right, each gate in the earliest column where its wires are free.
 * Gates the router added are drawn in the warning colour.
 */
export function CircuitDiagram({
  gates,
  wires,
  prefix,
  added,
}: {
  gates: Gate[];
  wires: number;
  /** "q" for program qubits, "p" for physical qubits. */
  prefix: string;
  /** Per gate: true if the router added it. */
  added?: boolean[] | null;
}) {
  const shown = gates.slice(0, DIAGRAM_LIMIT);
  const free = new Array<number>(wires).fill(0);
  const placed = shown.map((gate) => {
    const low = Math.min(...gate.qubits);
    const high = Math.max(...gate.qubits);
    let column = 0;
    for (let q = low; q <= high; q++) column = Math.max(column, free[q]);
    for (let q = low; q <= high; q++) free[q] = column + 1;
    return { ...gate, column };
  });
  const columns = Math.max(1, ...free);
  const width = LEFT + columns * COLUMN + 12;
  const height = TOP * 2 + (wires - 1) * ROW;
  const y = (q: number) => TOP + q * ROW;
  const x = (column: number) => LEFT + column * COLUMN + COLUMN / 2;

  return (
    <>
      <svg width={width} height={height} viewBox={`0 0 ${width} ${height}`} role="img" aria-label={`Circuit diagram with ${gates.length} gates`} className="block">
        {Array.from({ length: wires }, (_, q) => (
          <g key={q}>
            <text x={0} y={y(q) + 4} className="fill-muted-foreground font-mono text-[11px]">
              {prefix}
              {q}
            </text>
            <line x1={LEFT - 6} y1={y(q)} x2={width} y2={y(q)} className="stroke-border" />
          </g>
        ))}
        {placed.map((gate, i) => {
          const cx = x(gate.column);
          const isAdded = Boolean(added?.[i]);
          const [a, b] = gate.qubits;
          const cross = (q: number) => <path d={`M${cx - 5} ${y(q) - 5}l10 10M${cx + 5} ${y(q) - 5}l-10 10`} className="fill-none stroke-current stroke-2" />;
          return (
            <g key={i} className={isAdded ? "text-warning" : "text-foreground"}>
              <title>
                {gateText(gate)}
                {isAdded ? " (added by the router)" : ""}
              </title>
              {gate.qubits.length === 1 ? (
                <>
                  <rect x={cx - 11} y={y(a) - 11} width={22} height={22} rx={5} className="fill-card stroke-current stroke-[1.5]" />
                  <text x={cx} y={y(a)} textAnchor="middle" dominantBaseline="central" className="fill-current font-mono text-[11px] font-medium">
                    {gate.name.toUpperCase()}
                  </text>
                </>
              ) : (
                <>
                  <line x1={cx} y1={y(a)} x2={cx} y2={y(b)} className="stroke-current stroke-[1.5]" />
                  {gate.name === "cx" ? (
                    <>
                      <circle cx={cx} cy={y(a)} r={4} className="fill-current" />
                      <circle cx={cx} cy={y(b)} r={8} className="fill-card stroke-current stroke-[1.5]" />
                      <path d={`M${cx - 8} ${y(b)}h16M${cx} ${y(b) - 8}v16`} className="stroke-current stroke-[1.5]" />
                    </>
                  ) : gate.name === "cz" ? (
                    <>
                      <circle cx={cx} cy={y(a)} r={4} className="fill-current" />
                      <circle cx={cx} cy={y(b)} r={4} className="fill-current" />
                    </>
                  ) : (
                    <>
                      {cross(a)}
                      {cross(b)}
                    </>
                  )}
                </>
              )}
            </g>
          );
        })}
      </svg>
      {gates.length > DIAGRAM_LIMIT ? (
        <p className="mt-2 text-xs text-muted-foreground">
          Showing the first {DIAGRAM_LIMIT} of {fmt(gates.length)} gates.
        </p>
      ) : null}
    </>
  );
}
