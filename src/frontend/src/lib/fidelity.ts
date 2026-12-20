"use client";

import * as React from "react";

import { api } from "@/lib/api";
import type { Device } from "@/lib/types";

/**
 * A rough estimate of how often a compiled circuit would give the right
 * answer on a real chip. It is the same rule as quebit/fidelity.py, which
 * explains it in full: every two-qubit gate has a small chance of failing,
 * and every qubit that waits a layer has a smaller one.
 */
export function expectedErrors(gates: number, depth: number, qubits: number, device: Device) {
  const idleQubitLayers = Math.max(0, qubits * depth - 2 * gates);
  const fromGates = gates * device.two_qubit_error;
  const fromWaiting = idleQubitLayers * device.idle_error_per_layer;
  return { gates: fromGates, waiting: fromWaiting, total: fromGates + fromWaiting };
}

/** Estimated chance that a run has no error at all. */
export const successOf = (gates: number, depth: number, qubits: number, device: Device) => Math.exp(-expectedErrors(gates, depth, qubits, device).total);

/** A chance as a percentage: "62%", "4.1%", "0.3%", or "< 0.1%". */
export function chance(value: number): string {
  const percent = value * 100;
  if (percent >= 99.95) return "100%";
  if (percent >= 10) return `${percent.toFixed(0)}%`;
  if (percent >= 0.1) return `${percent.toFixed(1)}%`;
  return "< 0.1%";
}

/** The number of qubits in a benchmark circuit, read from its id (e.g. "qaoa-32-grid-scrambled"). */
export const qubitsOf = (caseId: string) => Number(caseId.match(/-(\d+)-(?:line|grid|heavyhex)/)?.[1] ?? 0);

const STORAGE = "quebit-device";
const CHANGED = "quebit-device-changed";

/**
 * The devices the API knows, and which one is chosen. The choice is kept in
 * the browser and shared by every page that shows an estimate.
 */
export function useDevice() {
  const [devices, setDevices] = React.useState<Device[] | null>(null);
  const [fallback, setFallback] = React.useState("");
  React.useEffect(() => {
    let current = true;
    api.devices().then(
      (loaded) => {
        if (!current) return;
        setDevices(loaded.devices);
        setFallback(loaded.default);
      },
      () => current && setDevices([]), // an API that predates the estimate: the pages simply leave it out
    );
    return () => {
      current = false;
    };
  }, []);

  const stored = React.useSyncExternalStore(
    (notify) => {
      window.addEventListener(CHANGED, notify);
      window.addEventListener("storage", notify);
      return () => {
        window.removeEventListener(CHANGED, notify);
        window.removeEventListener("storage", notify);
      };
    },
    () => window.localStorage.getItem(STORAGE),
    () => null,
  );
  const device = devices?.find((d) => d.key === stored) ?? devices?.find((d) => d.key === fallback) ?? devices?.[0] ?? null;
  const choose = React.useCallback((key: string) => {
    window.localStorage.setItem(STORAGE, key);
    window.dispatchEvent(new Event(CHANGED));
  }, []);
  return { devices: devices ?? [], device, choose };
}
