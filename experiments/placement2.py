"""Second placement experiment. Results are saved in experiments/results/placement2.json.

    uv run --group baselines python experiments/placement2.py

Compares ways of choosing the starting placement, each on two versions of the
66 benchmark cases:

  standard   the circuits as the suite builds them, where qubit i mostly
             interacts with qubit i+1, which happens to suit the default layout
  shuffled   the same circuits with the qubit numbers scrambled, so the default
             layout has no accidental advantage

All routing uses the per-qubit router (1 gate per qubit, weight 0.25).
Qiskit and TKET are run on both versions too, for reference.
"""

import json
import random
import sys
import time
from dataclasses import replace
from multiprocessing import Pool
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from placement import cost, gates_after, greedy, improve_by_exchange, pair_weights, round_trips, run  # noqa: E402

from quebit.bench import suite  # noqa: E402
from quebit.circuit import Gate  # noqa: E402
from quebit.compiler import cancel  # noqa: E402
from quebit.verify import legal  # noqa: E402

RESULTS = Path(__file__).parent / "results"


def shuffled(case, seed: int):
    """The same circuit with its qubit numbers scrambled."""
    labels = list(range(case.qubits))
    random.Random(seed).shuffle(labels)
    circuit = [Gate(g.name, tuple(labels[q] for q in g.qubits)) for g in case.circuit]
    return replace(case, circuit=circuit)


def between(chip, weights, first: list[int], second: list[int]) -> list[int]:
    """The 'mean' of two placements. Each qubit goes to a physical qubit halfway along a
    shortest path between its two positions. When two qubits want the same spot, the
    busier one gets it and the other takes the nearest free spot that is still in between."""
    distance = chip.distances()
    free = set(range(chip.num_qubits))
    busy = lambda q: -sum(weights.get(q, {}).values())
    result = [0] * chip.num_qubits
    for q in sorted(range(chip.num_qubits), key=lambda q: (busy(q), q)):
        a, b = first[q], second[q]
        # Smallest detour first, then the most even split between the two positions.
        spot = min(free, key=lambda p: (distance[p][a] + distance[p][b], abs(distance[p][a] - distance[p][b]), p))
        result[q] = spot
        free.discard(spot)
    return result


def methods(case) -> dict:
    chip, tidy = case.chip, cancel(case.circuit)
    backwards = tidy[::-1]
    default = list(range(chip.num_qubits))
    mirrored = default[::-1]  # the other end of the chip: qubit i on the last physical qubit, and so on
    weights = pair_weights(tidy, early=False)
    passes = {}
    out = {}

    def record(name: str, placement: list[int], routing_passes: int) -> None:
        routed = run(tidy, chip, placement)
        assert legal(routed.circuit, chip) and sorted(placement) == default
        out[name] = gates_after(routed)
        passes[name] = routing_passes + 1

    record("default", default, 0)
    record("mirrored", mirrored, 0)
    one_default, one_mirrored = round_trips(tidy, chip, default, 1), round_trips(tidy, chip, mirrored, 1)
    record("default + 1 trip", one_default, 2)
    record("mirrored + 1 trip", one_mirrored, 2)
    record("default + 2 trips", round_trips(tidy, chip, one_default, 1), 4)
    record("default + 3 trips", round_trips(tidy, chip, one_default, 2), 6)

    # Two ends of the CIRCUIT: where the qubits end up after running it forwards, and
    # where they end up after running it backwards (which is where its start wants them).
    end_forward = run(tidy, chip, default).placement
    end_backward = run(backwards, chip, default).placement
    record("ends of circuit: backward end", end_backward, 1)
    record("ends of circuit: mean", between(chip, weights, end_forward, end_backward), 2)

    # Two ends of the CHIP: one round trip from the default layout, one from the mirrored
    # layout, then the mean of the two results, then one more round trip from there. 3 trips.
    mean = between(chip, weights, one_default, one_mirrored)
    record("ends of chip: mean of the two trips", mean, 4)
    record("ends of chip: mean + 1 trip (3 trips)", round_trips(tidy, chip, mean, 1), 6)
    out["ends of chip: better of the two trips"] = min(out["default + 1 trip"], out["mirrored + 1 trip"])
    passes["ends of chip: better of the two trips"] = 6

    # A calculated start, then round trips.
    calculated = improve_by_exchange(weights, chip, greedy(weights, chip))
    record("calculated", calculated, 0)
    record("calculated + 2 trips", round_trips(tidy, chip, calculated, 2), 4)
    exchanged = improve_by_exchange(weights, chip, default)
    record("default + exchange + 2 trips", round_trips(tidy, chip, exchanged, 2), 4)
    out["better of default / calculated, 2 trips each"] = min(out["default + 2 trips"], out["calculated + 2 trips"])
    passes["better of default / calculated, 2 trips each"] = 10
    return {"gates": out, "passes": passes}


def tools(case) -> dict:
    try:
        from quebit.baselines import run_qiskit, run_tket
    except ImportError:
        return {}
    try:
        return {"qiskit": run_qiskit(case)["two_qubit_out"], "tket": run_tket(case)["two_qubit_out"]}
    except ImportError:
        return {}


def one_case(index: int) -> dict:
    case = suite()[index]
    scrambled = shuffled(case, seed=1000 + index)
    return {
        "id": case.id,
        "family": case.family,
        "qubits": case.qubits,
        "chip": case.chip_name,
        "standard": methods(case),
        "shuffled": {**methods(scrambled), "tools": tools(scrambled)},
    }


def main() -> None:
    started = time.time()
    with Pool() as pool:
        cases = pool.map(one_case, range(len(suite())), chunksize=1)
    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / "placement2.json").write_text(json.dumps({"cases": cases}, indent=1) + "\n")
    print(f"{len(cases)} cases in {time.time() - started:.0f} s, saved to {RESULTS / 'placement2.json'}")


if __name__ == "__main__":
    main()
