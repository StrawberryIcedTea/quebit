"""Experiment: letting gates that commute run in any order. Results in experiments/results/commute.json.

    uv run python experiments/commute.py

Two gates that share a qubit normally have to stay in the order they were
written. Many do not need to: CZ gates commute with each other, as do CX gates
that share a control, or share a target (`qubit_router.commuting_kind`). With
`commute=True` the router treats such gates as ready at the same time.

Each variant is the SWAP merging pipeline (exchange, two round trips, per-qubit
router, merge bonus in the final pass, merge pass) with commuting switched on:

  off           nowhere: the SWAP merging model as it is
  final         only in the final routing pass
  everywhere    in every pass, including the round trips that look for a placement

and with different values of `focus`: how many of a qubit's nearest ready
gates count as blocked now ("all ready gates" means no limit).

Measured on the 66 benchmark cases and on 110 held-out random circuits.
"""

import json
import time
from multiprocessing import Pool
from pathlib import Path

from quebit.circuit import depth, two_qubit_count
from quebit.compiler import cancel, merge_swaps
from quebit.models import MERGE_BONUS, PER_QUBIT
from quebit.placement import improve_by_exchange, pair_weights, round_trips
from quebit.qubit_router import route_per_qubit
from swap_merge import circuits

RESULTS = Path(__file__).parent / "results"
# variant -> (commute in the placement search, commute in the final pass, focus)
VARIANTS = {"off": (False, False, None)}
for _focus in (None, 1, 2, 3):
    _name = "all ready gates" if _focus is None else f"focus {_focus}"
    VARIANTS[f"final, {_name}"] = (False, True, _focus)
    VARIANTS[f"everywhere, {_name}"] = (True, True, _focus)


def one_case(index: int) -> dict:
    name, group, circuit, chip = circuits()[index]
    tidy = cancel(circuit)
    exchanged = improve_by_exchange(pair_weights(tidy), chip, list(range(chip.num_qubits)))
    result = {"id": name, "group": group}
    for variant, (in_search, in_final, focus) in VARIANTS.items():

        def searching(gates, on, placement):
            return route_per_qubit(gates, on, placement, **PER_QUBIT, commute=in_search, focus=focus)

        started = time.perf_counter()
        start = round_trips(searching, tidy, chip, exchanged, trips=2)
        routed = route_per_qubit(tidy, chip, start, **PER_QUBIT, merge_bonus=MERGE_BONUS, commute=in_final, focus=focus)
        final = cancel(merge_swaps(routed.circuit))
        elapsed = time.perf_counter() - started
        assert all(len(g.qubits) == 1 or chip.connected(*g.qubits) for g in final)
        result[variant] = {
            "swaps": sum(routed.inserted),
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
    (RESULTS / "commute.json").write_text(json.dumps({"variants": list(VARIANTS), "cases": cases}, indent=1) + "\n")
    groups = list(dict.fromkeys(c["group"] for c in cases))
    print(f"{'':<28}", *(f"{g:>10}" for g in groups + ["suite"]))
    for v in VARIANTS:
        totals = [sum(c[v]["gates"] for c in cases if c["group"] == g or (g == "suite" and c["group"] != "held-out")) for g in groups + ["suite"]]
        print(f"{v:<28}", *(f"{t:>10}" for t in totals))
    print(f"{len(cases)} circuits in {time.time() - started:.0f} s")


if __name__ == "__main__":
    main()
