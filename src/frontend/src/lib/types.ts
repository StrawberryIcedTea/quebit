/** The shapes of everything the Python API (uv run quebit-web) sends and receives. */

export type Gate = { name: string; qubits: number[] };

export type ChipShape = "line" | "ring" | "grid" | "heavyhex" | "star" | "full";

/** What the interface asks for: a count, or rows and columns for the two-dimensional shapes. */
export type ChipSpec =
  | { shape: "line" | "ring" | "star" | "full"; n: number }
  | { shape: "grid" | "heavyhex"; rows: number; cols: number };

/** What the compiler built: the same, plus the connections (and positions, for heavy-hex). */
export type Chip = {
  shape: ChipShape;
  n: number;
  rows?: number;
  cols?: number;
  connections: [number, number][];
  positions?: [number, number][];
};

export type Stage = {
  name: string;
  note: string;
  /** Whether the wires are program qubits (q) or physical qubits (p). */
  space: "program" | "physical";
  gates: Gate[];
  two_qubit: number;
  depth: number;
};

export type TraceStep = Gate & {
  /** True if the router added this gate (a SWAP). */
  inserted: boolean;
  /** The original gate this is, or what a SWAP was added for. */
  serves: string;
  /** placement[program_qubit] = physical qubit, after this step. */
  placement: number[];
};

export type CompileSummary = {
  two_qubit_in: number;
  two_qubit_out: number;
  swaps_added: number;
  depth_in: number;
  depth_out: number;
  legal: boolean;
  verified: boolean | null;
  verified_reason: string;
  placement: number[];
};

export type CompileResult = {
  model: { key: string; name: string };
  chip: Chip;
  stages: Stage[];
  /** Index of the stage that shows the router's own output, if any. */
  routed_stage: number | null;
  trace: { start: number[]; steps: TraceStep[] };
  summary: CompileSummary;
};

export type CompileRequest = { text: string; chip: ChipSpec; model: string };

export type ApiError = { error: string; traceback?: string };

export type Model = { key: string; name: string; description: string };

export type ModelsResponse = { models: Model[]; default: string };

export type CaseResult = {
  id: string;
  family: string;
  family_label: string;
  qubits: number;
  chip: string;
  two_qubit_in: number;
  two_qubit_out: number;
  swaps_added: number;
  depth_in: number;
  depth_out: number;
  time_ms: number;
  legal: boolean;
  verified: boolean | null;
};

export type Totals = {
  two_qubit_in: number;
  two_qubit_out: number;
  swaps_added: number;
  depth_out: number;
  time_ms: number;
};

export type Run = {
  id: string;
  model: string;
  model_name?: string;
  label: string;
  notes: string;
  recorded_at: string;
  suite_version?: number;
  code_hash: string;
  git?: { commit: string | null; uncommitted: boolean | null };
  all_legal: boolean;
  verified: { passed: number; failed: number; not_checked: number };
  totals: Totals;
  cases: CaseResult[];
};

export type ToolCase = { two_qubit_out: number; depth_out: number; time_ms: number; two_qubit_mean?: number };

export type Tool = {
  key: string;
  name: string;
  vendor: string;
  version: string;
  settings: string;
  cases: Record<string, ToolCase>;
  totals: { two_qubit_out: number; depth_out: number; time_ms: number };
};

export type Baselines = { measured_at: string; suite_version: number; tools: Tool[] };

/** Gates and depth summed over one part of the held-out suite. */
export type HeldOutTotal = { two_qubit_out: number; depth_out: number };
export type HeldOutPart = "scrambled" | "new_random" | "all";

/** One compiler's result on the held-out circuits: a model of ours, or an outside tool. */
export type HeldOutResult = {
  totals: Record<HeldOutPart, HeldOutTotal>;
  recorded_at?: string;
  measured_at?: string;
  code_hash?: string;
  all_legal?: boolean;
  cases?: Record<string, HeldOutTotal>;
};

/** benchmarks/held_out.json: circuits no setting was ever tuned on. One result per model and per tool. */
export type HeldOut = {
  version: number;
  two_qubit_in?: Record<HeldOutPart, number>;
  models: Record<string, HeldOutResult>;
  tools: Record<string, HeldOutResult>;
};

export type BenchmarksResponse = { runs: Run[]; baselines: Baselines | null; held_out?: HeldOut | null };

/** A real chip's error figures, for estimating how often a compiled circuit would run correctly. */
export type Device = {
  key: string;
  name: string;
  /** Chance that one two-qubit gate fails. */
  two_qubit_error: number;
  t1_us: number;
  t2_us: number;
  layer_ns: number;
  /** Chance that one idle qubit is disturbed during one layer. */
  idle_error_per_layer: number;
  source: string;
};

export type DevicesResponse = { devices: Device[]; default: string };

/** Which of the three sets a benchmark circuit belongs to. */
export type SuitePart = "suite" | "scrambled" | "new_random";

/** One benchmark circuit as the Suite page lists it, without its gates. */
export type SuiteCase = {
  id: string;
  part: SuitePart;
  family: string;
  family_label: string;
  qubits: number;
  /** The chip's name in the suite: line, grid or heavyhex. */
  chip: string;
  chip_qubits: number;
  gates: number;
  two_qubit_in: number;
  depth_in: number;
};

export type SuiteFamily = { key: string; label: string; description: string };

export type SuiteListing = { suite_version: number; held_out_version: number; families: SuiteFamily[]; cases: SuiteCase[] };

/** Two program qubits that share gates, and how far apart they start if qubit i sits on physical qubit i. */
export type InteractingPair = { a: number; b: number; gates: number; distance: number };

/** One benchmark circuit in full. */
export type SuiteCaseDetail = SuiteCase & { chip_spec: Chip; gate_list: Gate[]; text: string; pairs: InteractingPair[] };

/** Which per-case figure a chart or table is showing. */
export type Metric = "two_qubit_out" | "depth_out";
