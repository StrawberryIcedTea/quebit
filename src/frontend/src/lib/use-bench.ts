"use client";

import * as React from "react";

import { ApiFailure, api } from "@/lib/api";
import { prepare, type Bench } from "@/lib/bench";
import type { HeldOut } from "@/lib/types";

type Loaded = { bench: Bench; heldOut: HeldOut | null } | { error: string };

async function load(): Promise<Loaded> {
  try {
    const [benchmarks, models] = await Promise.all([api.benchmarks(), api.models()]);
    return { bench: prepare(benchmarks, models.models), heldOut: benchmarks.held_out ?? null };
  } catch (failure) {
    return { error: failure instanceof ApiFailure ? failure.message : String(failure) };
  }
}

/**
 * The recorded runs, the baselines, the held-out results and the registered models. All are
 * read again on every visit: a model added to models.py, or a run recorded
 * from a terminal, appears without restarting anything.
 */
export function useBench() {
  const [bench, setBench] = React.useState<Bench | null>(null);
  const [heldOut, setHeldOut] = React.useState<HeldOut | null>(null);
  const [error, setError] = React.useState<string | null>(null);

  const apply = React.useCallback((loaded: Loaded) => {
    if ("bench" in loaded) {
      setBench(loaded.bench);
      setHeldOut(loaded.heldOut);
    }
    setError("error" in loaded ? loaded.error : null);
  }, []);

  React.useEffect(() => {
    let current = true;
    load().then((loaded) => {
      if (current) apply(loaded);
    });
    return () => {
      current = false;
    };
  }, [apply]);

  const reload = React.useCallback(() => load().then(apply), [apply]);
  return { bench, heldOut, error, reload };
}
