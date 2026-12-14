"use client";

import * as React from "react";

import { ApiFailure, api } from "@/lib/api";
import { prepare, type Bench } from "@/lib/bench";

type Loaded = { bench: Bench } | { error: string };

async function load(): Promise<Loaded> {
  try {
    const [benchmarks, models] = await Promise.all([api.benchmarks(), api.models()]);
    return { bench: prepare(benchmarks, models.models) };
  } catch (failure) {
    return { error: failure instanceof ApiFailure ? failure.message : String(failure) };
  }
}

/**
 * The recorded runs, the baselines and the registered models. All three are
 * read again on every visit: a model added to models.py, or a run recorded
 * from a terminal, appears without restarting anything.
 */
export function useBench() {
  const [bench, setBench] = React.useState<Bench | null>(null);
  const [error, setError] = React.useState<string | null>(null);

  const apply = React.useCallback((loaded: Loaded) => {
    if ("bench" in loaded) setBench(loaded.bench);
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
  return { bench, error, reload };
}
