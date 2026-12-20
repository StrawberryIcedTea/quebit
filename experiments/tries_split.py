"""Experiment: where to spend the tries. Results in experiments/results/tries_split.json.

    uv run python experiments/tries_split.py

`tries.py` found that choosing equal-scoring SWAPs at random, several times
over, beats any other kind of retry. A full try is five routing passes: four
for the two round trips that search for a placement, and one final pass. So
there are two ways to try again:

  a new search    four more passes, then a final pass
  a new final     one more pass, from a placement already found

This records every combination of 4 searches (seeds 1 to 4) and 8 final passes
per search, so any split of a budget can be read off afterwards.
"""

import json
import random
import time
from multiprocessing import Pool
from pathlib import Path

from quebit.circuit import depth, two_qubit_count
from quebit.compiler import cancel, merge_swaps
from quebit.models import COMMUTE, MERGE_BONUS, PER_QUBIT
from quebit.placement import improve_by_exchange, pair_weights, round_trips
from quebit.qubit_router import route_per_qubit
from swap_merge import circuits

RESULTS = Path(__file__).parent / "results"
SEARCHES, FINALS = 4, 8


def one_case(index: int) -> dict:
    name, group, circuit, chip = circuits()[index]
    tidy = cancel(circuit)
    exchanged = improve_by_exchange(pair_weights(tidy), chip, list(range(chip.num_qubits)))
    grid = []
    for s in range(1, SEARCHES + 1):
        rng = random.Random(s)
        start = round_trips(lambda g, on, p: route_per_qubit(g, on, p, **PER_QUBIT, rng=rng), tidy, chip, exchanged, trips=2)
        row = []
        for f in range(1, FINALS + 1):
            routed = route_per_qubit(tidy, chip, start, **PER_QUBIT, merge_bonus=MERGE_BONUS, **COMMUTE, rng=random.Random(1000 * s + f))
            final = cancel(merge_swaps(routed.circuit))
            assert all(len(g.qubits) == 1 or chip.connected(*g.qubits) for g in final)
            row.append([two_qubit_count(final), depth(final, two_qubit_only=True)])
        grid.append(row)
    return {"id": name, "group": group, "grid": grid}  # grid[search][final] = [gates, depth]


def main() -> None:
    started = time.time()
    with Pool() as pool:
        cases = pool.map(one_case, range(len(circuits())), chunksize=1)
    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / "tries_split.json").write_text(json.dumps({"searches": SEARCHES, "finals": FINALS, "cases": cases}, indent=1) + "\n")
    print(f"{'searches x finals':<18} {'passes':>6} {'suite':>8} {'held-out':>9}")
    for s in (1, 2, 3, 4):
        for f in (1, 2, 4, 8):
            totals = [
                sum(min(c["grid"][i][j][0] for i in range(s) for j in range(f)) for c in cases if (c["group"] == "held-out") == held)
                for held in (False, True)
            ]
            print(f"{s} x {f:<14} {s * (4 + f):>6} {totals[0]:>8} {totals[1]:>9}")
    print(f"{len(cases)} circuits in {time.time() - started:.0f} s")


if __name__ == "__main__":
    main()
