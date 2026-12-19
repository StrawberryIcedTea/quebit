"""Experiment: merging SWAPs with the gate next to them. Results in experiments/results/swap_merge.json.

    uv run python experiments/swap_merge.py

A SWAP directly after a CX or CZ on the same two qubits can be written together
with it as two CX instead of four (`compiler.merge_swaps`). Two questions:

  pass    How much does the merge pass save on its own, with routing unchanged?
  bonus   How much more if the router prefers SWAPs that can merge? The router
          takes `merge_bonus` off the score of such a SWAP; which value is best?
  where   Should the bonus apply in every routing pass ("everywhere"), or only
          in the last one, after the placement has been found ("final")?

Everything uses the round-trip pipeline (exchange, two round trips, per-qubit
router). Measured on the 66 benchmark cases, and on 110 random circuits the
settings were never tuned on (seeds 1 to 10 of experiments/random_seeds.py).
"""

import json
import time
from multiprocessing import Pool
from pathlib import Path

from quebit.bench import CHIPS, random_circuit, suite
from quebit.circuit import depth, two_qubit_count
from quebit.compiler import cancel, expand_swaps, merge_swaps
from quebit.models import PER_QUBIT
from quebit.placement import improve_by_exchange, pair_weights, round_trips
from quebit.qubit_router import route_per_qubit

RESULTS = Path(__file__).parent / "results"
BONUSES = [0.0, 0.01, 0.1, 0.25, 0.5, 0.75, 1.0, 1.25, 1.5, 2.0, 3.0]
WHERE = ["final", "everywhere"]
HELD_OUT_SEEDS = range(1, 11)


def circuits() -> list[tuple[str, str, object, object]]:
    """(id, group, circuit, chip) for the suite and for the held-out random circuits."""
    out = [(case.id, case.family, case.circuit, case.chip) for case in suite()]
    for (n, shape), make_chip in CHIPS.items():
        out += [(f"random-{n}-{shape}-s{seed}", "held-out", random_circuit(n, seed=seed), make_chip()) for seed in HELD_OUT_SEEDS]
    return out


def one_case(index: int) -> dict:
    name, group, circuit, chip = circuits()[index]
    tidy = cancel(circuit)
    result = {"id": name, "group": group, "final": {}, "everywhere": {}}

    def router_with(bonus: float):
        return lambda gates, on, placement: route_per_qubit(gates, on, placement, **PER_QUBIT, merge_bonus=bonus)

    exchanged = improve_by_exchange(pair_weights(tidy), chip, list(range(chip.num_qubits)))
    for where in WHERE:
        for bonus in BONUSES:
            searching = router_with(bonus if where == "everywhere" else 0.0)
            routed = router_with(bonus)(tidy, chip, round_trips(searching, tidy, chip, exchanged, trips=2))
            merged = cancel(merge_swaps(routed.circuit))
            assert all(len(g.qubits) == 1 or chip.connected(*g.qubits) for g in merged)
            result[where][str(bonus)] = {
                "swaps": sum(routed.inserted),
                "gates": two_qubit_count(merged),
                "depth": depth(merged, two_qubit_only=True),
            }
            if bonus == 0 and where == "final":  # the old pipeline, for the "pass" question
                plain = cancel(expand_swaps(routed.circuit))
                result["unmerged"] = {"gates": two_qubit_count(plain), "depth": depth(plain, two_qubit_only=True)}
    return result


def main() -> None:
    started = time.time()
    with Pool() as pool:
        cases = pool.map(one_case, range(len(circuits())), chunksize=1)
    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / "swap_merge.json").write_text(json.dumps({"bonuses": BONUSES, "where": WHERE, "cases": cases}, indent=1) + "\n")
    for group in ("suite", "held-out"):
        mine = [c for c in cases if (c["group"] == "held-out") == (group == "held-out")]
        print(group, "unmerged", sum(c["unmerged"]["gates"] for c in mine))
        for bonus in BONUSES:
            print(f"  bonus {bonus:<5}", *(f"{where} {sum(c[where][str(bonus)]['gates'] for c in mine)}" for where in WHERE))
    print(f"{len(cases)} circuits in {time.time() - started:.0f} s")


if __name__ == "__main__":
    main()
