"""Do we really beat TKET on random circuits? Results in experiments/results/random_seeds.json.

    uv run --group baselines python experiments/random_seeds.py

The benchmark suite has one random circuit per size (seed 0), and our settings
were tuned on it. This runs 20 new circuits per size and chip (seeds 1 to 20)
through the round-trip model, TKET and Qiskit, with the same tool settings as
the recorded baselines.

Circuits of up to 16 qubits are also simulated with Qiskit, from a random
product state, to check our output computes the same thing as the input.
"""

import json
import math
import random
import time
from multiprocessing import Pool
from pathlib import Path

from quebit import models
from quebit.baselines import qiskit_info, run_qiskit, run_tket, tket_info
from quebit.bench import CHIPS, Case, random_circuit
from quebit.circuit import depth, two_qubit_count

RESULTS = Path(__file__).parent / "results"
SEEDS = range(1, 21)
MODEL = "roundtrip"
MAX_SIMULATED = 16


def same_result(case: Case, compiled) -> bool:
    """Start both circuits in the same random product state and compare where they end."""
    from qiskit import QuantumCircuit
    from qiskit.quantum_info import Statevector

    size, start, end = case.chip.num_qubits, compiled.routed.start, compiled.placement
    rng = random.Random(case.id)
    angles = [[rng.uniform(0, 2 * math.pi) for _ in range(3)] for _ in range(size)]

    def final_state(circuit, begins, ends):
        """`begins` and `ends`: which wire holds each program qubit before and after."""
        qc = QuantumCircuit(size)
        for q in range(size):
            qc.u(*angles[q], begins[q])
        for gate in circuit:
            getattr(qc, gate.name)(*gate.qubits)
        back = QuantumCircuit(size)  # relabel wires so that program qubit q is on wire q
        back.compose(qc, qubits=[ends.index(wire) for wire in range(size)], inplace=True)
        return Statevector(back)

    same = list(range(size))
    before = final_state(case.circuit, same, same)
    after = final_state(compiled.circuit, start, end)
    return bool(abs(abs(before.inner(after)) - 1) < 1e-8)


def one_case(job: tuple) -> dict:
    (n, shape), seed = job
    chip = CHIPS[n, shape]()
    case = Case(f"random-{n}-{shape}-s{seed}", "random", "Random", n, shape, random_circuit(n, seed=seed), chip)
    started = time.perf_counter()
    compiled = models.get(MODEL).compile(case.circuit, chip)
    elapsed = time.perf_counter() - started
    assert all(len(g.qubits) == 1 or chip.connected(*g.qubits) for g in compiled.circuit), case.id
    return {
        "id": case.id,
        "qubits": n,
        "chip": shape,
        "seed": seed,
        "two_qubit_in": two_qubit_count(case.circuit),
        "correct": same_result(case, compiled) if n <= MAX_SIMULATED else None,
        "quebit": {
            "two_qubit_out": two_qubit_count(compiled.circuit),
            "depth_out": depth(compiled.circuit, two_qubit_only=True),
            "time_ms": round(elapsed * 1000, 2),
        },
        "tket": run_tket(case),
        "qiskit": run_qiskit(case),
    }


def main() -> None:
    started = time.time()
    # Largest first, so the slow cases do not all land at the end.
    jobs = sorted(((key, seed) for key in CHIPS for seed in SEEDS), key=lambda job: -job[0][0])
    settings = {"seeds": list(SEEDS), "model": MODEL, "tools": [tket_info(), qiskit_info()]}
    RESULTS.mkdir(parents=True, exist_ok=True)
    with Pool() as pool:
        cases = []
        for case in pool.imap_unordered(one_case, jobs, chunksize=1):
            cases.append(case)
            cases.sort(key=lambda c: (c["qubits"], c["chip"], c["seed"]))
            # Saved after every case, so a crash never loses the run.
            (RESULTS / "random_seeds.json").write_text(json.dumps({"settings": settings, "cases": cases}, indent=1) + "\n")
            print(f"{len(cases)}/{len(jobs)} {case['id']}", flush=True)
    print(f"{len(cases)} cases in {time.time() - started:.0f} s")


if __name__ == "__main__":
    main()
