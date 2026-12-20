"""Experiment: bridge gates as extra tries. Results in experiments/results/bridge_tries.json.

    uv run python experiments/bridge_tries.py

`bridge.py` found that bridging never helps a single try on the suite total,
but does help some circuits. The mixed starts model keeps the best of many
tries, so a bridging try costs nothing on the circuits it is bad for. This
runs every try of that model three ways (no bridge, bridge -0.25, bridge 0)
and compares ways of mixing them.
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
WAYS = {"plain": None, "bridge -0.25": -0.25, "bridge 0": 0.0}
MIXES = {
    "plain": lambda i, row: row["plain"],
    "every try bridges at -0.25": lambda i, row: row["bridge -0.25"],
    "every try bridges at 0": lambda i, row: row["bridge 0"],
    "every 4th try bridges at -0.25": lambda i, row: row["bridge -0.25"] if i % 4 == 3 else row["plain"],
    "every 2nd try bridges at -0.25": lambda i, row: row["bridge -0.25"] if i % 2 else row["plain"],
    "each try both ways (twice the final passes)": lambda i, row: min(row["plain"], row["bridge -0.25"]),
}


def one_case(index: int) -> dict:
    name, group, circuit, chip = circuits()[index]
    tidy = cancel(circuit)
    tries = []
    for start, finals in mixed_plans(tidy, chip):
        for ties in finals:
            row = {}
            for way, setting in WAYS.items():
                routed = route_per_qubit(tidy, chip, start, **PER_QUBIT, merge_bonus=MERGE_BONUS, **COMMUTE, rng=copy.deepcopy(ties), bridge=setting)
                final = cancel(merge_swaps(routed.circuit))
                assert all(len(g.qubits) == 1 or chip.connected(*g.qubits) for g in final)
                row[way] = [two_qubit_count(final), depth(final, two_qubit_only=True)]
            tries.append(row)
    return {"id": name, "group": group, "tries": tries}


def main() -> None:
    started = time.time()
    with Pool() as pool:
        cases = pool.map(one_case, range(len(circuits())), chunksize=1)
    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / "bridge_tries.json").write_text(json.dumps({"ways": list(WAYS), "cases": cases}, indent=1) + "\n")
    groups = ["suite"] + list(dict.fromkeys(c["group"] for c in cases))
    print(f"{'':<46}", *(f"{g:>10}" for g in groups))
    for name, choose in MIXES.items():
        totals = [
            sum(min(choose(i, row) for i, row in enumerate(c["tries"]))[0] for c in cases if c["group"] == g or (g == "suite" and c["group"] != "held-out"))
            for g in groups
        ]
        print(f"{name:<46}", *(f"{t:>10}" for t in totals))
    print(f"two-qubit gates; {len(cases)} circuits in {time.time() - started:.0f} s")


if __name__ == "__main__":
    main()
