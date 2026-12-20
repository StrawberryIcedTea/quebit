"""Experiment: depth-aware tries, and how to choose between tries. Results in experiments/results/depth_tries.json.

    uv run python experiments/depth_tries.py

`depth.py` showed that a depth-aware final pass (`depth_weight`) makes a
circuit shallower, sometimes for a few more gates and sometimes for fewer.
The mixed starts model already makes many tries and keeps one, so this runs
every one of its tries three ways:

  plain    as the model does now
  light    depth_weight 0.01, counting at most 12 layers of lateness
  strong   depth_weight 0.01, counting at most 30 layers

and records gates and depth for each. `depth_tries_report.py` is not needed:
the summary printed here tries the selection rules directly. A rule picks one
try per circuit, by the lowest value of  gates + weight x depth.
"""

import copy
import json
import time
from multiprocessing import Pool
from pathlib import Path

from quebit.circuit import depth, two_qubit_count
from quebit.compiler import cancel, merge_swaps
from quebit.models import COMMUTE, MERGE_BONUS, PER_QUBIT, mixed_plans
from quebit.qubit_router import route_per_qubit
from swap_merge import circuits

RESULTS = Path(__file__).parent / "results"
WAYS = {"plain": {}, "light": {"depth_weight": 0.01, "depth_cap": 12}, "strong": {"depth_weight": 0.01, "depth_cap": 30}}


def one_case(index: int) -> dict:
    name, group, circuit, chip = circuits()[index]
    tidy = cancel(circuit)
    tries = []
    for start, finals in mixed_plans(tidy, chip):
        for ties in finals:
            row = {}
            for way, settings in WAYS.items():
                rng = copy.deepcopy(ties)  # every way gets the same random choices to start from
                routed = route_per_qubit(tidy, chip, start, **PER_QUBIT, merge_bonus=MERGE_BONUS, **COMMUTE, rng=rng, **settings)
                final = cancel(merge_swaps(routed.circuit))
                assert all(len(g.qubits) == 1 or chip.connected(*g.qubits) for g in final)
                row[way] = [two_qubit_count(final), depth(final, two_qubit_only=True)]
            tries.append(row)
    return {"id": name, "group": group, "tries": tries}


def pick(case: dict, ways: list[str], weight: float) -> list[int]:
    """The try a rule keeps: lowest gates + weight x depth, then fewest gates."""
    return min((row[way] for row in case["tries"] for way in ways), key=lambda r: (r[0] + weight * r[1], r[0]))


def main() -> None:
    started = time.time()
    with Pool() as pool:
        cases = pool.map(one_case, range(len(circuits())), chunksize=1)
    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / "depth_tries.json").write_text(json.dumps({"ways": WAYS, "cases": cases}, indent=1) + "\n")
    print(f"{'tries used':<24} {'weight':>6} {'suite':>14} {'held-out':>15}")
    for ways in (["plain"], ["light"], ["strong"], ["plain", "light"], ["plain", "strong"], ["plain", "light", "strong"]):
        for weight in (0.0, 0.25, 0.5, 1.0):
            cells = []
            for held in (False, True):
                kept = [pick(c, ways, weight) for c in cases if (c["group"] == "held-out") == held]
                cells.append(f"{sum(k[0] for k in kept)}/{sum(k[1] for k in kept)}")
            print(f"{' + '.join(ways):<24} {weight:>6} {cells[0]:>14} {cells[1]:>15}")
    print(f"gates/depth; {len(cases)} circuits in {time.time() - started:.0f} s")


if __name__ == "__main__":
    main()
