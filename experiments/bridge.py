"""Experiment: the bridge gate. Results in experiments/results/bridge.json.

    uv run python experiments/bridge.py

When a gate's two qubits are two connections apart, the router normally SWAPs
one of them closer (3 CX) and runs the gate (1 CX). A bridge runs the gate
through the qubit in between instead: also 4 CX, but nobody moves.

That is only better when moving would have been a bad idea. The router's
`bridge` setting says how bad: a bridge is used when the best SWAP on offer
scores worse than -1 + bridge. A score of -1 is a SWAP that brings the blocked
pair one step closer and does nothing else.

  off     never bridge
  -1      bridge almost whenever a gate is two apart
  0       bridge when the best SWAP does any harm to later gates
  0.5, 1  bridge only when the best SWAP is clearly harmful

Each row is one try of the commuting gates pipeline with that setting in the
final pass.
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
SETTINGS = [None, -1.0, -0.25, 0.0, 0.25, 0.5, 1.0]


def one_case(index: int) -> dict:
    name, group, circuit, chip = circuits()[index]
    tidy = cancel(circuit)
    exchanged = improve_by_exchange(pair_weights(tidy), chip, list(range(chip.num_qubits)))
    start = round_trips(lambda g, on, p: route_per_qubit(g, on, p, **PER_QUBIT), tidy, chip, exchanged, trips=2)
    result = {"id": name, "group": group, "bridge": {}}
    for setting in SETTINGS:
        routed = route_per_qubit(tidy, chip, start, **PER_QUBIT, merge_bonus=MERGE_BONUS, **COMMUTE, bridge=setting)
        final = cancel(merge_swaps(routed.circuit))
        assert all(len(g.qubits) == 1 or chip.connected(*g.qubits) for g in final)
        bridges = sum("bridged" in why for why in routed.serves) // 4
        result["bridge"]["off" if setting is None else str(setting)] = [two_qubit_count(final), depth(final, two_qubit_only=True), bridges]
    return result


def main() -> None:
    started = time.time()
    with Pool() as pool:
        cases = pool.map(one_case, range(len(circuits())), chunksize=1)
    RESULTS.mkdir(parents=True, exist_ok=True)
    labels = ["off" if s is None else str(s) for s in SETTINGS]
    (RESULTS / "bridge.json").write_text(json.dumps({"settings": labels, "cases": cases}, indent=1) + "\n")
    groups = ["suite"] + list(dict.fromkeys(c["group"] for c in cases))
    print(f"{'bridge':<7}", *(f"{g:>12}" for g in groups), f"{'bridges':>8}")
    for label in labels:
        cells = []
        for g in groups:
            mine = [c["bridge"][label] for c in cases if c["group"] == g or (g == "suite" and c["group"] != "held-out")]
            cells.append(str(sum(m[0] for m in mine)))
        print(f"{label:<7}", *(f"{cell:>12}" for cell in cells), f"{sum(c['bridge'][label][2] for c in cases):>8}")
    print(f"two-qubit gates; {len(cases)} circuits in {time.time() - started:.0f} s")


if __name__ == "__main__":
    main()
