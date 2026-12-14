import type { Chip, ChipShape, Gate } from "@/lib/types";

export const fmt = (n: number) => n.toLocaleString("en-GB");

/** a ÷ b as "1.63×". */
export const ratio = (a: number, b: number | undefined | null) => (b ? (a / b).toFixed(2) + "×" : "–");

export const gateText = (g: Gate) => `${g.name} ${g.qubits.join(", ")}`;

export const when = (iso: string) =>
  new Date(iso).toLocaleString("en-GB", { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" });

export const range = (n: number) => Array.from({ length: n }, (_, i) => i);

export const SHAPES: Record<ChipShape, string> = {
  line: "Line",
  ring: "Ring",
  grid: "Grid",
  heavyhex: "Heavy-hex (IBM style)",
  star: "Star",
  full: "Fully connected",
};

export function chipLabel(chip: Chip): string {
  if (chip.shape === "grid") return `Grid ${chip.rows} × ${chip.cols}`;
  if (chip.shape === "heavyhex") return `Heavy-hex, ${chip.rows} rows of ${chip.cols}, ${chip.n} qubits`;
  return `${SHAPES[chip.shape]}, ${chip.n} qubits`;
}

/** Chip names as the benchmark suite stores them. */
export const chipName = (name: string) => ({ line: "Line", grid: "Grid", heavyhex: "Heavy-hex" })[name] ?? name;

/** The next "round" number at or above a value, for the top of a chart axis. */
export function niceMax(value: number): number {
  const power = 10 ** Math.floor(Math.log10(Math.max(value, 1)));
  return [1, 2, 2.5, 5, 10].map((m) => m * power).find((v) => v >= value) ?? value;
}

export const seconds = (v: number) => (v >= 100 ? fmt(Math.round(v)) : v >= 10 ? v.toFixed(1) : v.toFixed(2)) + " s";
