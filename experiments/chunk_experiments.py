"""Experiments on chunk size. Results are saved as JSON in experiments/results/.

    uv run python experiments/chunk_experiments.py

Three questions, each answered for all 66 benchmark cases:

  sweep      Which fixed chunk size is best, out of 38 sizes from 1 to 160?
  varying    Does changing the chunk size during a circuit beat the best fixed size?
  perqubit   For the per-qubit router: how many gates per qubit, and what weight?

Every number is two-qubit gates after the full pipeline (cancel, route, expand
SWAPs, cancel), the same figure the benchmark records.
"""

import json
import random
import time
from multiprocessing import Pool
from pathlib import Path

from quebit.bench import suite
from quebit.chunk_router import ChunkRouter
from quebit.circuit import two_qubit_count
from quebit.compiler import cancel, expand_swaps, route
from quebit.qubit_router import route_per_qubit, two_qubit_layers

RESULTS = Path(__file__).parent / "results"

SWEEP_SIZES = [*range(1, 21), *range(22, 41, 2), 45, 50, 60, 70, 80, 100, 120, 160]  # 38 sizes
SEGMENT_SIZES = [2, 5, 10, 20, 40, 80]  # the sizes tried when varying within a circuit
SEGMENT_LENGTHS = [10, 25, 50]  # re-choose the size after this many two-qubit gates have run
FRONT_MULTIPLIERS = [2, 5, 10, 20]  # chunk = multiplier x gates blocked right now
PER_QUBIT_GATES = [1, 2, 3, 4, 5, 6]
PER_QUBIT_WEIGHTS = [0.25, 0.5, 1.0]


def final_count(routed) -> int:
    return two_qubit_count(cancel(expand_swaps(routed.circuit)))


def fixed(tidy, chip, size: int) -> int:
    router = ChunkRouter(tidy, chip)
    while router.step(size):
        pass
    return final_count(router.result())


def greedy_segments(tidy, chip, length: int) -> tuple[int, list[int]]:
    """Every `length` two-qubit gates, try each size for the next stretch and keep the one
    that needed the fewest SWAPs (ties: the smaller size). Greedy: it never looks past the stretch."""
    router = ChunkRouter(tidy, chip)
    chosen = []
    while router.blocked():
        target = router.two_qubit_gates_run + length
        best = None
        for size in SEGMENT_SIZES:
            trial = router.copy()
            while trial.two_qubit_gates_run < target and trial.step(size):
                pass
            if best is None or trial.swaps < best[0].swaps:
                best = (trial, size)
        router, size = best
        chosen.append(size)
    return final_count(router.result()), chosen


def by_front(tidy, chip, multiplier: int) -> int:
    """Chunk size = multiplier x the number of gates blocked at this moment."""
    router = ChunkRouter(tidy, chip)
    while True:
        blocked = router.blocked()
        if not blocked or not router.step(multiplier * len(blocked)):
            break
    return final_count(router.result())


def random_sizes(tidy, chip, seed: int) -> int:
    """Control: a random size from SEGMENT_SIZES at every decision. Varying with no reason behind it."""
    rng = random.Random(seed)
    router = ChunkRouter(tidy, chip)
    while router.step(rng.choice(SEGMENT_SIZES)):
        pass
    return final_count(router.result())


def one_case(index: int) -> dict:
    case = suite()[index]
    tidy = cancel(case.circuit)
    layers = two_qubit_layers(tidy)
    two_qubit = len(layers)
    depth = max(layers.values()) + 1
    out = {
        "id": case.id,
        "family": case.family,
        "qubits": case.qubits,
        "chip": case.chip_name,
        "two_qubit_in": two_qubit,
        "layers": depth,
        "gates_per_layer": round(two_qubit / depth, 2),
        "naive": final_count(route(tidy, case.chip)),
        "sweep": {str(size): fixed(tidy, case.chip, size) for size in SWEEP_SIZES},
        "greedy": {},
        "front": {str(m): by_front(tidy, case.chip, m) for m in FRONT_MULTIPLIERS},
        "random": [random_sizes(tidy, case.chip, seed) for seed in range(3)],
        "perqubit": {
            f"{k}@{w}": final_count(route_per_qubit(tidy, case.chip, gates_per_qubit=k, later_weight=w))
            for k in PER_QUBIT_GATES
            for w in PER_QUBIT_WEIGHTS
        },
    }
    for length in SEGMENT_LENGTHS:
        count, chosen = greedy_segments(tidy, case.chip, length)
        out["greedy"][str(length)] = {"count": count, "sizes": chosen}
    return out


def main() -> None:
    started = time.time()
    with Pool() as pool:
        cases = pool.map(one_case, range(len(suite())), chunksize=1)
    RESULTS.mkdir(parents=True, exist_ok=True)
    settings = {
        "sweep_sizes": SWEEP_SIZES,
        "segment_sizes": SEGMENT_SIZES,
        "segment_lengths": SEGMENT_LENGTHS,
        "front_multipliers": FRONT_MULTIPLIERS,
        "per_qubit_gates": PER_QUBIT_GATES,
        "per_qubit_weights": PER_QUBIT_WEIGHTS,
    }
    (RESULTS / "chunk_experiments.json").write_text(json.dumps({"settings": settings, "cases": cases}, indent=1) + "\n")
    print(f"{len(cases)} cases in {time.time() - started:.0f} s, saved to {RESULTS / 'chunk_experiments.json'}")


if __name__ == "__main__":
    main()
