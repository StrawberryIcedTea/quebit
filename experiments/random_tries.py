"""Second stage of random_seeds.py: results vary with how the qubits are numbered,
so give TKET and our model five tries each. Results in experiments/results/random_tries.json.

    uv run --group baselines python experiments/random_tries.py

Try 0 is the circuit as written (taken from random_seeds.json, so run that
first). Tries 1 to 4 are the same circuit with its qubits renumbered at random;
both compilers get the same four renumberings. For seeds 1 to 5, TKET also
reruns try 0 unchanged, to see whether it gives the same answer twice.
"""

import json
import random
import time
from multiprocessing import Pool

from quebit import models
from quebit.baselines import run_tket
from quebit.bench import CHIPS, Case, random_circuit
from quebit.circuit import Gate, two_qubit_count
from random_seeds import MODEL, RESULTS

RENUMBERINGS = 4
RERUN_SEEDS = range(1, 6)


def one_case(first: dict) -> dict:
    n, shape, seed = first["qubits"], first["chip"], first["seed"]
    chip = CHIPS[n, shape]()
    written = random_circuit(n, seed=seed)

    def case(circuit) -> Case:
        return Case(first["id"], "random", "Random", n, shape, circuit, chip)

    quebit, tket = [first["quebit"]["two_qubit_out"]], [first["tket"]["two_qubit_out"]]
    for attempt in range(1, RENUMBERINGS + 1):
        names = list(range(n))
        random.Random(f"{first['id']}/{attempt}").shuffle(names)
        circuit = [Gate(g.name, tuple(names[q] for q in g.qubits)) for g in written]
        compiled = models.get(MODEL).compile(circuit, chip).circuit
        assert all(len(g.qubits) == 1 or chip.connected(*g.qubits) for g in compiled)
        quebit.append(two_qubit_count(compiled))
        tket.append(run_tket(case(circuit))["two_qubit_out"])
    rerun = run_tket(case(written))["two_qubit_out"] if seed in RERUN_SEEDS else None
    return {"id": first["id"], "qubits": n, "chip": shape, "seed": seed, "quebit": quebit, "tket": tket, "tket_rerun": rerun}


def main() -> None:
    started = time.time()
    first = json.loads((RESULTS / "random_seeds.json").read_text())["cases"]
    jobs = sorted(first, key=lambda c: -c["qubits"])
    with Pool() as pool:
        cases = []
        for case in pool.imap_unordered(one_case, jobs, chunksize=1):
            cases.append(case)
            cases.sort(key=lambda c: (c["qubits"], c["chip"], c["seed"]))
            (RESULTS / "random_tries.json").write_text(json.dumps({"cases": cases}, indent=1) + "\n")
            print(f"{len(cases)}/{len(jobs)} {case['id']}", flush=True)
    print(f"{len(cases)} cases in {time.time() - started:.0f} s")


if __name__ == "__main__":
    main()
