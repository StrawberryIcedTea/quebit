"use client";

import * as React from "react";

import { ApiFailure, api } from "@/lib/api";
import { PRESETS, heavyHexFor, requestedQubits } from "@/lib/presets";
import type { ChipShape, ChipSpec, CompileResult, Model } from "@/lib/types";

/** The circuit, chip and model being compiled. Shared by the Pipeline and Routing pages. */
type Source = { text: string; chip: ChipSpec; preset: string; model: string };

type CompilerState = Source & {
  /** The registered models, once the server has listed them. */
  models: Model[] | null;
  result: CompileResult | null;
  error: string | null;
  busy: boolean;
  /** Which stage tab is open on the Pipeline page. */
  stage: number;
  /** Which routing step is shown on the Routing page (0 = the start). */
  step: number;
};

type CompilerActions = {
  compile: () => void;
  setText: (text: string) => void;
  setModel: (key: string) => void;
  setPreset: (key: string) => void;
  /** Replace the circuit and the chip in one go, and compile. */
  load: (text: string, chip: ChipSpec) => void;
  setShape: (shape: ChipShape) => void;
  setChipSize: (field: "n" | "rows" | "cols", value: number) => void;
  setStage: (index: number) => void;
  setStep: (step: number | ((current: number) => number)) => void;
};

const STORAGE_KEY = "quebit-source";
const FIRST: Source = { text: PRESETS[0].text, chip: PRESETS[0].chip, preset: PRESETS[0].key, model: "naive" };

const CompilerContext = React.createContext<(CompilerState & CompilerActions) | null>(null);

export function useCompiler() {
  const context = React.useContext(CompilerContext);
  if (!context) throw new Error("useCompiler must be used inside <CompilerProvider>");
  return context;
}

export function CompilerProvider({ children }: { children: React.ReactNode }) {
  const [source, setSource] = React.useState<Source>(FIRST);
  const [models, setModels] = React.useState<Model[] | null>(null);
  const [result, setResult] = React.useState<CompileResult | null>(null);
  const [error, setError] = React.useState<string | null>(null);
  const [busy, setBusy] = React.useState(false);
  const [stage, setStage] = React.useState(0);
  const [step, setStep] = React.useState(0);

  // The newest source, for callbacks that must not compile a stale circuit.
  const latest = React.useRef(source);
  const lastModel = React.useRef<string | null>(null);
  // How many qubits the chip on screen really has, once built (a heavy-hex
  // chip has more than rows x columns). Unknown while there is an error.
  const builtQubits = React.useRef<number | null>(null);
  // Only the most recent request may update the page.
  const ticket = React.useRef(0);

  const run = React.useCallback(async (next: Source) => {
    latest.current = next;
    setSource(next);
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(next));
    } catch {}
    const mine = ++ticket.current;
    setBusy(true);
    try {
      const compiled = await api.compile({ text: next.text, chip: next.chip, model: next.model });
      if (mine !== ticket.current) return;
      // Models have different passes, so a new model starts on its final stage.
      const sameModel = lastModel.current === compiled.model.key;
      lastModel.current = compiled.model.key;
      builtQubits.current = compiled.chip.n;
      setResult(compiled);
      setError(null);
      setStep(0);
      setStage((current) => (sameModel && current < compiled.stages.length ? current : compiled.stages.length - 1));
    } catch (failure) {
      if (mine !== ticket.current) return;
      builtQubits.current = null;
      setError(failure instanceof ApiFailure ? failure.message : String(failure));
    } finally {
      if (mine === ticket.current) setBusy(false);
    }
  }, []);

  // On first load: restore the last circuit, list the models, and compile.
  React.useEffect(() => {
    let start = FIRST;
    try {
      const saved = JSON.parse(localStorage.getItem(STORAGE_KEY) ?? "null") as Partial<Source> | null;
      if (saved && typeof saved.text === "string" && saved.chip) {
        start = { text: saved.text, chip: saved.chip, preset: saved.preset ?? "", model: saved.model ?? "naive" };
      }
    } catch {}
    let cancelled = false;
    (async () => {
      try {
        const listed = await api.models();
        if (cancelled) return;
        setModels(listed.models);
        // The saved model may have been removed from the code since.
        if (!listed.models.some((m) => m.key === start.model)) start = { ...start, model: listed.default };
      } catch {
        // The compile below reports the problem.
      }
      if (!cancelled) run(start);
    })();
    return () => {
      cancelled = true;
    };
  }, [run]);

  const actions = React.useMemo<CompilerActions>(
    () => ({
      compile: () => run(latest.current),
      setText: (text) => {
        latest.current = { ...latest.current, text, preset: "" };
        setSource(latest.current);
      },
      setModel: (model) => run({ ...latest.current, model }),
      setPreset: (key) => {
        const preset = PRESETS.find((p) => p.key === key);
        if (preset) run({ ...latest.current, preset: preset.key, text: preset.text, chip: preset.chip });
      },
      load: (text, chip) => run({ ...latest.current, preset: "", text, chip }),
      setShape: (shape) => {
        // Keep roughly the same number of qubits when the shape changes.
        const n = builtQubits.current ?? requestedQubits(latest.current.chip);
        const side = Math.max(1, Math.round(Math.sqrt(n)));
        let chip: ChipSpec;
        if (shape === "grid") {
          chip = n > 16 ? { shape, rows: side, cols: Math.ceil(n / side) } : { shape, rows: 2, cols: Math.max(1, Math.ceil(n / 2)) };
        } else if (shape === "heavyhex") {
          chip = heavyHexFor(n);
        } else {
          chip = { shape, n: Math.max(2, n) };
        }
        run({ ...latest.current, chip });
      },
      setChipSize: (field, value) => {
        if (!Number.isFinite(value) || value < 1) return;
        run({ ...latest.current, chip: { ...latest.current.chip, [field]: Math.round(value) } as ChipSpec });
      },
      setStage,
      setStep,
    }),
    [run],
  );

  const value = React.useMemo(
    () => ({ ...source, models, result, error, busy, stage, step, ...actions }),
    [source, models, result, error, busy, stage, step, actions],
  );
  return <CompilerContext.Provider value={value}>{children}</CompilerContext.Provider>;
}
