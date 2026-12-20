import type { Baselines, BenchmarksResponse, CaseResult, Metric, Model, Run, Tool } from "@/lib/types";

/** Anything drawn in a chart: a name and the colour that always goes with it. */
export type Series = { key: string; name: string; color: string };

/** A model as the benchmark pages list it. `missing` means it has runs but is no longer in the code. */
export type ModelInfo = Model & Series & { missing: boolean };

// Colours are fixed per series and never reused: our models take them in
// registration order, and Qiskit and TKET keep their own two. This order
// (models, then TKET, then Qiskit) was checked so that neighbouring colours
// stay distinct, including for colour-blind readers. The hues run out after
// four models: the fifth is drawn grey and the sixth in the text colour, which
// differ in lightness. Any after that are grey.
const MODEL_COLORS = [
  "var(--series-1)",
  "var(--series-4)",
  "var(--series-5)",
  "var(--series-6)",
  "var(--muted-foreground)",
  "var(--foreground)",
];
export const TOOL_SERIES: Series[] = [
  { key: "tket", name: "TKET", color: "var(--series-3)" },
  { key: "qiskit", name: "Qiskit", color: "var(--series-2)" },
];

export type Bench = {
  runs: Run[];
  baselines: Baselines | null;
  suiteVersion: number;
  /** Runs recorded on an older version of the suite, which are not shown. */
  older: number;
  /** Set when the baselines on disk were measured on a different suite version. */
  staleBaselines: number | null;
  models: ModelInfo[];
};

/**
 * Totals from different versions of the suite cannot be compared, so only
 * runs of the newest version are kept. Older ones stay in runs.json.
 */
export function prepare(response: BenchmarksResponse, registered: Model[]): Bench {
  const version = Math.max(0, ...response.runs.map((r) => r.suite_version ?? 1));
  const runs = response.runs.filter((r) => (r.suite_version ?? 1) === version);
  const stale = response.baselines && response.baselines.suite_version !== version ? response.baselines.suite_version : null;

  // Registered models first, then any that still have recorded runs but have
  // since been removed from the code. The order fixes each model's colour.
  const listed: (Model & { missing: boolean })[] = registered.map((m) => ({ ...m, missing: false }));
  for (const run of runs) {
    if (!listed.some((m) => m.key === run.model)) {
      listed.push({ key: run.model, name: run.model_name ?? run.model, description: "", missing: true });
    }
  }
  return {
    runs,
    baselines: stale === null ? response.baselines : null,
    suiteVersion: version,
    older: response.runs.length - runs.length,
    staleBaselines: stale,
    models: listed.map((m, i) => ({ ...m, color: MODEL_COLORS[i] ?? "var(--muted-foreground)" })),
  };
}

export const runsOf = (bench: Bench, key: string) => bench.runs.filter((r) => r.model === key);

/** The run with the fewest two-qubit gates; the later one on a tie. */
export const bestOf = (runs: Run[]) =>
  runs.reduce<Run | null>((best, run) => (!best || run.totals.two_qubit_out <= best.totals.two_qubit_out ? run : best), null);

export const toolOf = (bench: Bench, key: string): Tool | undefined => bench.baselines?.tools.find((t) => t.key === key);

/** One compiler on the Industry page: a model at its best recorded run, or an outside tool. */
export type Contender = Series & {
  totals: { two_qubit_out: number; depth_out: number; time_ms: number };
  /** The figure for one benchmark case, or null if this contender has no result for it. */
  value: (id: string, metric: Metric) => number | null;
  run?: Run;
  runCount?: number;
  cases?: Record<string, CaseResult>;
  tool?: Tool;
};

export function contenders(bench: Bench): { ours: Contender[]; tools: Contender[]; all: Contender[] } {
  const ours: Contender[] = [];
  for (const model of bench.models) {
    const runs = runsOf(bench, model.key);
    const run = bestOf(runs);
    if (!run) continue;
    const cases = Object.fromEntries(run.cases.map((c) => [c.id, c]));
    ours.push({
      key: model.key,
      name: model.name,
      color: model.color,
      totals: run.totals,
      value: (id, metric) => cases[id]?.[metric] ?? null,
      run,
      runCount: runs.length,
      cases,
    });
  }
  const tools: Contender[] = [];
  for (const series of TOOL_SERIES) {
    const tool = toolOf(bench, series.key);
    if (!tool) continue;
    tools.push({ ...series, totals: tool.totals, value: (id, metric) => tool.cases[id]?.[metric] ?? null, tool });
  }
  return { ours, tools, all: [...ours, ...tools] };
}

export const familyOf = (caseId: string) => caseId.replace(/-\d+-\w+$/, "");

const FAMILY_NAMES: Record<string, string> = {
  "ghz-chain": "GHZ chain",
  "ghz-fanout": "GHZ fan-out",
  bv: "Bernstein-Vazirani",
  "all-pairs": "All pairs",
  qaoa: "QAOA",
  random: "Random",
};

export type FamilyTotal = { label: string; values: Record<string, number | null> };

/** One row per circuit family: each contender's figure summed over the family's cases. */
export function familyTotals(all: Contender[], ids: string[], metric: Metric): FamilyTotal[] {
  const families = [...new Set(ids.map(familyOf))];
  return families.map((family) => {
    const mine = ids.filter((id) => familyOf(id) === family);
    const values: Record<string, number | null> = {};
    for (const contender of all) {
      const figures = mine.map((id) => contender.value(id, metric));
      values[contender.key] = figures.some((v) => v === null) ? null : figures.reduce<number>((a, b) => a + (b ?? 0), 0);
    }
    return { label: FAMILY_NAMES[family] ?? family, values };
  });
}
