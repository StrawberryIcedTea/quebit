"""Experiment: which starting placements are worth trying. Results in experiments/results/portfolio.json.

    uv run python experiments/portfolio.py

The best-of-tries model looks for its starting placement one way: improve the
default by exchange, then two round trips routed in written order. That search
does not know the final pass merges SWAPs and reorders commuting gates, and for
some circuits it picks a placement the final pass does badly from. Bernstein-
Vazirani on a line is the clearest case: 22 gates from the searched placement,
13 from the default one.

A final pass costs one routing pass, so trying more kinds of placement is
cheap. This runs 8 final passes from each of these placements, for every
circuit (the first final pass breaks ties the fixed way, the rest at random):

  default             qubit i on physical qubit i                          0 passes to find
  exchanged           the default, improved by exchange                    0
  trips               exchanged, then two round trips (the current way)    4
  trips, seed N       the same with random ties in the round trips         4 each
  commuting trips     round trips that reorder commuting gates             4
  commuting, seed N   the same with random ties                            4 each
  plain trips         two round trips from the default, no exchange        4
  mirrored trips      two round trips from the default back to front       4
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
FINALS = 8
SEARCH_PASSES = {
    "default": 0, "exchanged": 0, "trips": 4, "trips, seed 1": 4, "trips, seed 2": 4, "trips, seed 3": 4,
    "commuting trips": 4, "commuting, seed 1": 4, "commuting, seed 2": 4, "plain trips": 4, "mirrored trips": 4,
}  # fmt: skip


def placements(tidy, chip) -> dict[str, list[int]]:
    default = list(range(chip.num_qubits))
    exchanged = improve_by_exchange(pair_weights(tidy), chip, default)

    def trips(start: list[int], seed: int | None = None, **settings) -> list[int]:
        rng = random.Random(seed) if seed is not None else None
        return round_trips(lambda g, on, p: route_per_qubit(g, on, p, **PER_QUBIT, **settings, rng=rng), tidy, chip, start, trips=2)

    found = {"default": default, "exchanged": exchanged, "trips": trips(exchanged)}
    for seed in (1, 2, 3):
        found[f"trips, seed {seed}"] = trips(exchanged, seed)
    found["commuting trips"] = trips(exchanged, **COMMUTE)
    for seed in (1, 2):
        found[f"commuting, seed {seed}"] = trips(exchanged, seed, **COMMUTE)
    found["plain trips"] = trips(default)
    found["mirrored trips"] = trips(default[::-1])
    return found


def one_case(index: int) -> dict:
    name, group, circuit, chip = circuits()[index]
    tidy = cancel(circuit)
    result = {"id": name, "group": group, "qubits": chip.num_qubits, "from": {}}
    for label, start in placements(tidy, chip).items():
        row = []
        for attempt in range(FINALS):
            rng = random.Random(f"{label}/{attempt}") if attempt else None
            routed = route_per_qubit(tidy, chip, start, **PER_QUBIT, merge_bonus=MERGE_BONUS, **COMMUTE, rng=rng)
            final = cancel(merge_swaps(routed.circuit))
            assert all(len(g.qubits) == 1 or chip.connected(*g.qubits) for g in final)
            row.append([two_qubit_count(final), depth(final, two_qubit_only=True)])
        result["from"][label] = row  # [final pass] = [gates, depth]
    return result


def main() -> None:
    started = time.time()
    with Pool() as pool:
        cases = pool.map(one_case, range(len(circuits())), chunksize=1)
    RESULTS.mkdir(parents=True, exist_ok=True)
    out = {"finals": FINALS, "search_passes": SEARCH_PASSES, "cases": cases}
    (RESULTS / "portfolio.json").write_text(json.dumps(out, indent=1) + "\n")
    print(f"{'placement':<20} {'suite, 1 final':>14} {'4 finals':>9} {'held-out, 1':>12} {'4 finals':>9}")
    for label in SEARCH_PASSES:
        cells = [
            sum(min(g for g, _ in c["from"][label][:finals]) for c in cases if (c["group"] == "held-out") == held)
            for held in (False, True)
            for finals in (1, 4)
        ]
        print(f"{label:<20} {cells[0]:>14} {cells[1]:>9} {cells[2]:>12} {cells[3]:>9}")
    print(f"{len(cases)} circuits in {time.time() - started:.0f} s")


if __name__ == "__main__":
    main()
