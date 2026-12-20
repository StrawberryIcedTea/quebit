"""Experiment: several tries per circuit, keep the best. Results in experiments/results/tries.json.

    uv run python experiments/tries.py

The commuting gates model makes one attempt. Small changes to an attempt give
a different result, sometimes better, so a model could make several and keep
the best. This measures each kind of change on its own; `tries_report.py`
then works out which combinations are worth their compile time.

Every try is the commuting gates pipeline with one thing changed:

  base           nothing changed: the model as it is
  everywhere     commuting also used in the round trips that search for a placement
  greedy start   the search starts from a calculated placement, not the default one
  mirrored start the search starts from the default placement back to front
  ties N         equal-scoring SWAPs are chosen at random (seed N) in every routing pass
  start N        the search starts from a random placement (seed N)
  both N         random start and random ties

Measured on the 66 benchmark cases and on 110 held-out random circuits.
"""

import json
import random
import time
from multiprocessing import Pool
from pathlib import Path

from placement import greedy
from quebit.circuit import depth, two_qubit_count
from quebit.compiler import cancel, merge_swaps
from quebit.models import COMMUTE, MERGE_BONUS, PER_QUBIT
from quebit.placement import improve_by_exchange, pair_weights, round_trips
from quebit.qubit_router import route_per_qubit
from swap_merge import circuits

RESULTS = Path(__file__).parent / "results"
SEEDS = range(1, 9)
TRIES = ["base", "everywhere", "greedy start", "mirrored start"] + [f"{kind} {n}" for kind in ("ties", "start", "both") for n in SEEDS]


def attempt(tidy, chip, start: list[int], commute_in_search: bool = False, seed: int | None = None):
    """One full run: exchange, two round trips, final pass, merge. Returns the final circuit."""
    rng = random.Random(seed) if seed is not None else None
    search = COMMUTE if commute_in_search else {}

    def searching(gates, on, placement):
        return route_per_qubit(gates, on, placement, **PER_QUBIT, **search, rng=rng)

    start = improve_by_exchange(pair_weights(tidy), chip, start)
    start = round_trips(searching, tidy, chip, start, trips=2)
    routed = route_per_qubit(tidy, chip, start, **PER_QUBIT, merge_bonus=MERGE_BONUS, **COMMUTE, rng=rng)
    return cancel(merge_swaps(routed.circuit))


def one_case(index: int) -> dict:
    name, group, circuit, chip = circuits()[index]
    tidy = cancel(circuit)
    default = list(range(chip.num_qubits))
    weights = pair_weights(tidy)

    def shuffled(seed: int) -> list[int]:
        placement = list(default)
        random.Random(f"{name}/{seed}").shuffle(placement)
        return placement

    plans = {
        "base": dict(start=default),
        "everywhere": dict(start=default, commute_in_search=True),
        "greedy start": dict(start=greedy(weights, chip)),
        "mirrored start": dict(start=default[::-1]),
    }
    for n in SEEDS:
        plans[f"ties {n}"] = dict(start=default, seed=n)
        plans[f"start {n}"] = dict(start=shuffled(n))
        plans[f"both {n}"] = dict(start=shuffled(n), seed=n)

    result = {"id": name, "group": group, "tries": {}}
    for label in TRIES:
        started = time.perf_counter()
        final = attempt(tidy, chip, **plans[label])
        elapsed = time.perf_counter() - started
        assert all(len(g.qubits) == 1 or chip.connected(*g.qubits) for g in final)
        result["tries"][label] = {
            "gates": two_qubit_count(final),
            "depth": depth(final, two_qubit_only=True),
            "time_ms": round(elapsed * 1000, 1),
        }
    return result


def main() -> None:
    started = time.time()
    with Pool() as pool:
        cases = pool.map(one_case, range(len(circuits())), chunksize=1)
    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / "tries.json").write_text(json.dumps({"tries": TRIES, "cases": cases}, indent=1) + "\n")
    for label in TRIES:
        suite, held = (sum(c["tries"][label]["gates"] for c in cases if (c["group"] == "held-out") == flag) for flag in (False, True))
        print(f"{label:<16} suite {suite:>7}  held-out {held:>7}")
    print(f"{len(cases)} circuits in {time.time() - started:.0f} s")


if __name__ == "__main__":
    main()
