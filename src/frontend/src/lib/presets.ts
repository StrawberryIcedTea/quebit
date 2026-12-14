import { range } from "@/lib/format";
import type { ChipSpec } from "@/lib/types";

export type Preset = { key: string; label: string; chip: ChipSpec; text: string };

const lines = (...parts: string[][]) => parts.flat().join("\n");
const h = (n: number) => range(n).map((q) => `h ${q}`);

/** Example circuits, from small enough to follow by eye up to 64 qubits. */
export const PRESETS: Preset[] = [
  {
    key: "blocked",
    label: "Blocked gate (3 qubits, line)",
    chip: { shape: "line", n: 3 },
    text: "# Two H gates that cancel, then a gate\n# between qubits that are not connected.\nh 0\nh 0\ncx 0, 1\ncx 1, 2\ncx 0, 2",
  },
  {
    key: "far",
    label: "Far apart (8 qubits, line)",
    chip: { shape: "line", n: 8 },
    text: "h 0\ncx 0, 7\ncx 3, 4\ncx 7, 2",
  },
  {
    key: "fanout",
    label: "GHZ fan-out (6 qubits, line)",
    chip: { shape: "line", n: 6 },
    text: lines(["h 0"], range(5).map((i) => `cx 0, ${i + 1}`)),
  },
  {
    key: "bv",
    label: "Bernstein-Vazirani (6 qubits, 2 x 3 grid)",
    chip: { shape: "grid", rows: 2, cols: 3 },
    text: lines(["x 5"], h(6), range(5).map((q) => `cx ${q}, 5`), h(6)),
  },
  {
    key: "pairs",
    label: "All pairs (5 qubits, ring)",
    chip: { shape: "ring", n: 5 },
    text: range(5).flatMap((a) => [`h ${a}`, ...range(5).filter((b) => b > a).map((b) => `cz ${a}, ${b}`)]).join("\n"),
  },
  {
    key: "qaoa",
    label: "QAOA pattern (8 qubits, 2 x 4 grid)",
    chip: { shape: "grid", rows: 2, cols: 4 },
    text: lines(h(8), range(8).map((i) => `cz ${i}, ${(i + 1) % 8}`), range(4).map((i) => `cz ${i}, ${i + 4}`)),
  },
  {
    key: "fanout32",
    label: "GHZ fan-out (32 qubits, heavy-hex)",
    chip: { shape: "heavyhex", rows: 3, cols: 9 },
    text: lines(["h 0"], range(31).map((i) => `cx 0, ${i + 1}`)),
  },
  {
    key: "qaoa32",
    label: "QAOA pattern (32 qubits, 4 x 8 grid)",
    chip: { shape: "grid", rows: 4, cols: 8 },
    text: lines(h(32), range(32).map((i) => `cz ${i}, ${(i + 1) % 32}`), range(16).map((i) => `cz ${i}, ${i + 16}`)),
  },
  {
    key: "bv64",
    label: "Bernstein-Vazirani (64 qubits, 8 x 8 grid)",
    chip: { shape: "grid", rows: 8, cols: 8 },
    text: lines(["x 63"], h(64), range(63).map((q) => `cx ${q}, 63`), h(64)),
  },
  {
    key: "qaoa64",
    label: "QAOA pattern (64 qubits, 67-qubit heavy-hex)",
    chip: { shape: "heavyhex", rows: 5, cols: 11 },
    text: lines(h(64), range(64).map((i) => `cz ${i}, ${(i + 1) % 64}`), range(32).map((i) => `cz ${i}, ${i + 32}`)),
  },
];

/** Smallest heavy-hex chip, of a few standard proportions, with at least n qubits. */
export function heavyHexFor(n: number): ChipSpec {
  const size = (rows: number, cols: number) =>
    rows * cols + range(rows - 1).reduce((sum, r) => sum + Math.ceil((cols - (r % 2 ? 2 : 0)) / 4), 0);
  const options: [number, number][] = [[2, 7], [3, 9], [4, 11], [5, 11], [6, 13], [7, 15]];
  const [rows, cols] = options.find(([r, c]) => size(r, c) >= n) ?? options[options.length - 1];
  return { shape: "heavyhex", rows, cols };
}

/** How many qubits a chip request asks for (heavy-hex is only known once built). */
export const requestedQubits = (chip: ChipSpec) => ("n" in chip ? chip.n : chip.rows * chip.cols);
