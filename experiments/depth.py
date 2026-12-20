"""Experiment: making the router care about depth. Results in experiments/results/depth.json.

    uv run python experiments/depth.py

Our circuits have fewer gates than Qiskit's but are deeper, and the whole gap
is in the all-pairs family on grid and heavy-hex chips. With `depth_weight`
the router prefers a SWAP whose two qubits have been idle, so SWAPs happen
side by side instead of one after another.

Each row is the commuting gates pipeline (one try, ties broken the fixed way)
with a different `depth_weight` and `depth_cap` in the final pass. Gate count and depth are
both recorded: the question is how much depth each weight buys, and what it
costs in gates.
"""

import json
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
# (depth_weight, depth_cap). The cap is how many layers of lateness count; None means no limit.
SETTINGS = [(0.0, None)] + [(weight, cap) for cap in (3, 6, 12, 30, None) for weight in (0.01, 0.03, 0.1)]


def one_case(index: int) -> dict:
    name, group, circuit, chip = circuits()[index]
    tidy = cancel(circuit)
    exchanged = improve_by_exchange(pair_weights(tidy), chip, list(range(chip.num_qubits)))
    start = round_trips(lambda g, on, p: route_per_qubit(g, on, p, **PER_QUBIT), tidy, chip, exchanged, trips=2)
    result = {"id": name, "group": group, "weight": {}}
    for weight, cap in SETTINGS:
        routed = route_per_qubit(tidy, chip, start, **PER_QUBIT, merge_bonus=MERGE_BONUS, **COMMUTE, depth_weight=weight, depth_cap=cap)
        final = cancel(merge_swaps(routed.circuit))
        assert all(len(g.qubits) == 1 or chip.connected(*g.qubits) for g in final)
        result["weight"][f"{weight}, cap {cap}"] = [two_qubit_count(final), depth(final, two_qubit_only=True)]
    return result


def main() -> None:
    started = time.time()
    with Pool() as pool:
        cases = pool.map(one_case, range(len(circuits())), chunksize=1)
    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / "depth.json").write_text(json.dumps({"settings": [f"{w}, cap {c}" for w, c in SETTINGS], "cases": cases}, indent=1) + "\n")
    groups = list(dict.fromkeys(c["group"] for c in cases))
    print(f"{'weight, cap':<15}", *(f"{g:>14}" for g in ["suite"] + groups))
    for weight in [f"{w}, cap {c}" for w, c in SETTINGS]:
        cells = []
        for g in ["suite"] + groups:
            mine = [c["weight"][str(weight)] for c in cases if c["group"] == g or (g == "suite" and c["group"] != "held-out")]
            cells.append(f"{sum(m[0] for m in mine)}/{sum(m[1] for m in mine)}")
        print(f"{weight:<15}", *(f"{cell:>14}" for cell in cells))
    print(f"gates/depth; {len(cases)} circuits in {time.time() - started:.0f} s")


if __name__ == "__main__":
    main()
