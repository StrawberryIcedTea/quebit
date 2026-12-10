"""Run the industry compilers on our benchmark suite and save their results.

    uv run --group baselines quebit-baselines

Writes benchmarks/baselines.json. These are real measurements on this machine,
on exactly the circuits and chips in bench.suite(), so they are directly
comparable with our own runs. Re-run after changing the suite or upgrading
Qiskit / TKET.
"""

import argparse
import json
import time
from datetime import datetime, timezone
from pathlib import Path
from statistics import mean

from quebit.bench import DEFAULT_DATA_DIR, SUITE_VERSION, Case, suite, totals

QISKIT_SEEDS = range(5)

# --- Qiskit -----------------------------------------------------------------


def run_qiskit(case: Case) -> dict:
    from qiskit import QuantumCircuit, transpile
    from qiskit.transpiler import CouplingMap

    circuit = QuantumCircuit(case.chip.num_qubits)
    for gate in case.circuit:
        getattr(circuit, gate.name)(*gate.qubits)
    coupling = CouplingMap([list(pair) for pair in case.chip.connections])
    coupling.make_symmetric()

    def two_qubit(instruction) -> bool:
        return instruction.operation.num_qubits == 2

    counts, depths, times = [], [], []
    for seed in QISKIT_SEEDS:  # routing is randomised, so try several seeds
        started = time.perf_counter()
        out = transpile(
            circuit,
            coupling_map=coupling,
            basis_gates=["u", "cx"],
            optimization_level=3,
            seed_transpiler=seed,
        )
        times.append(time.perf_counter() - started)
        counts.append(sum(two_qubit(i) for i in out.data))
        depths.append(out.depth(two_qubit))
    best = min(range(len(counts)), key=lambda i: (counts[i], depths[i]))
    return {
        "two_qubit_out": counts[best],
        "two_qubit_mean": round(mean(counts), 1),
        "depth_out": depths[best],
        "time_ms": round(mean(times) * 1000, 2),
    }


def qiskit_info() -> dict:
    import qiskit

    return {
        "key": "qiskit",
        "name": "Qiskit",
        "vendor": "IBM",
        "version": qiskit.__version__,
        "settings": f"transpile, optimization_level=3, basis u + cx, best of {len(QISKIT_SEEDS)} seeds",
    }


# --- TKET -------------------------------------------------------------------


def run_tket(case: Case) -> dict:
    from pytket import Circuit as TketCircuit
    from pytket.architecture import Architecture
    from pytket.passes import (
        CXMappingPass,
        FullPeepholeOptimise,
        RemoveRedundancies,
        SequencePass,
        SynthesiseTket,
    )
    from pytket.placement import GraphPlacement

    names = {"h": "H", "x": "X", "y": "Y", "z": "Z", "s": "S", "t": "T", "cx": "CX", "cz": "CZ", "swap": "SWAP"}
    circuit = TketCircuit(case.chip.num_qubits)
    for gate in case.circuit:
        getattr(circuit, names[gate.name])(*gate.qubits)
    architecture = Architecture(case.chip.connections)

    started = time.perf_counter()
    SequencePass(
        [
            FullPeepholeOptimise(),
            CXMappingPass(architecture, GraphPlacement(architecture)),
            SynthesiseTket(),
            RemoveRedundancies(),
        ]
    ).apply(circuit)
    elapsed = time.perf_counter() - started
    return {
        "two_qubit_out": circuit.n_2qb_gates(),
        "depth_out": circuit.depth_2q(),
        "time_ms": round(elapsed * 1000, 2),
    }


def tket_info() -> dict:
    import pytket

    return {
        "key": "tket",
        "name": "TKET",
        "vendor": "Quantinuum",
        "version": pytket.__version__,
        "settings": "FullPeepholeOptimise, CXMappingPass with GraphPlacement, SynthesiseTket, RemoveRedundancies",
    }


# --- driver -----------------------------------------------------------------

TOOLS = [(qiskit_info, run_qiskit), (tket_info, run_tket)]


def measure() -> dict:
    cases = suite()
    tools = []
    for info, run in TOOLS:
        tool = info()
        print(f"{tool['name']} {tool['version']}")
        results = {}
        for case in cases:
            results[case.id] = run(case)
            print(f"  {case.id:<22} {results[case.id]['two_qubit_out']:>5} two-qubit gates")
        tool["cases"] = results
        tool["totals"] = totals([{"two_qubit_in": 0, **r} for r in results.values()])
        del tool["totals"]["two_qubit_in"], tool["totals"]["swaps_added"]
        tools.append(tool)
    return {
        "measured_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "suite_version": SUITE_VERSION,
        "tools": tools,
    }


def load(data_dir: Path = DEFAULT_DATA_DIR) -> dict | None:
    path = data_dir / "baselines.json"
    return json.loads(path.read_text()) if path.exists() else None


def main() -> None:
    parser = argparse.ArgumentParser(description="Measure Qiskit and TKET on the benchmark suite.")
    parser.add_argument("--data-dir", type=Path, default=DEFAULT_DATA_DIR)
    args = parser.parse_args()
    result = measure()
    args.data_dir.mkdir(parents=True, exist_ok=True)
    (args.data_dir / "baselines.json").write_text(json.dumps(result, indent=1) + "\n")
    print(f"saved to {args.data_dir / 'baselines.json'}")


if __name__ == "__main__":
    main()
