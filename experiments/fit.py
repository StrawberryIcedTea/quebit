"""Experiment: starting from a layout that fits the circuit. Results in experiments/results/fit.json.

    uv run python experiments/fit.py

The held-out suite showed a weakness: a GHZ chain with scrambled qubit numbers
can be laid along a line chip with no SWAPs at all, Qiskit and TKET both find
that layout, and our placement search does not (1,193 gates against 63 at 64
qubits). The search starts from "qubit i on physical qubit i" and improves it;
when the numbering is scrambled that start is too far from the answer.

This tries starting placements that are built from the circuit instead:

  exact fit       a layout where every interacting pair is already on a
                  connection, found by a search, when one exists
  greedy          busiest qubit in the middle of the chip, then each next qubit
                  as close as possible to the partners already placed
  greedy search   the greedy layout, improved by exchange and two round trips

Each is added to the mixed starts model's tries. To keep the held-out suite a
fair check, nothing here is measured on it. The development circuits are the
benchmark circuits scrambled with a DIFFERENT shuffle from the held-out one,
plus the benchmark suite itself.
"""

import json
import random
import time
from multiprocessing import Pool
from pathlib import Path

from quebit.bench import Case, suite
from quebit.circuit import Gate, depth, two_qubit_count
from quebit.compiler import cancel, merge_swaps
from quebit.models import COMMUTE, MERGE_BONUS, PER_QUBIT, mixed_plans
from quebit.placement import exact_fit, greedy, improve_by_exchange, pair_weights, round_trips
from quebit.qubit_router import route_per_qubit

RESULTS = Path(__file__).parent / "results"


def development_cases() -> list[tuple[str, Case]]:
    """(group, case): the suite, and the suite scrambled with a shuffle the held-out suite does not use."""
    out = [("suite", case) for case in suite()]
    for case in suite():
        labels = list(range(case.qubits))
        random.Random(f"development/{case.id}").shuffle(labels)
        circuit = [Gate(g.name, tuple(labels[q] for q in g.qubits)) for g in case.circuit]
        out.append(("scrambled", Case(f"{case.id}-dev", case.family, case.family_label, case.qubits, case.chip_name, circuit, case.chip)))
    return out


def final(tidy, chip, start, rng=None) -> list[int]:
    routed = route_per_qubit(tidy, chip, start, **PER_QUBIT, merge_bonus=MERGE_BONUS, **COMMUTE, rng=rng)
    out = cancel(merge_swaps(routed.circuit))
    assert all(len(g.qubits) == 1 or chip.connected(*g.qubits) for g in out)
    return [two_qubit_count(out), depth(out, two_qubit_only=True)]


def one_case(index: int) -> dict:
    group, case = development_cases()[index]
    tidy, chip = cancel(case.circuit), case.chip
    weights = pair_weights(tidy)
    result = {"id": case.id, "group": group, "family": case.family, "tries": {}}
    result["tries"]["mixed"] = [final(tidy, chip, start, ties) for start, finals in mixed_plans(tidy, chip) for ties in finals]

    started = time.perf_counter()
    fit = exact_fit(weights, chip)
    result["exact"] = {"found": fit is not None, "seconds": round(time.perf_counter() - started, 3)}
    result["tries"]["exact fit"] = [final(tidy, chip, fit)] if fit else []

    built = greedy(weights, chip)
    result["tries"]["greedy"] = [final(tidy, chip, built)]
    searched = round_trips(lambda g, on, p: route_per_qubit(g, on, p, **PER_QUBIT), tidy, chip, improve_by_exchange(weights, chip, built), trips=2)
    result["tries"]["greedy search"] = [final(tidy, chip, searched), final(tidy, chip, searched, random.Random(f"greedy/{case.id}"))]
    return result


def main() -> None:
    started = time.time()
    with Pool() as pool:
        cases = pool.map(one_case, range(len(development_cases())), chunksize=1)
    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / "fit.json").write_text(json.dumps({"cases": cases}, indent=1) + "\n")
    mixes = {
        "mixed starts": ["mixed"],
        "+ exact fit": ["mixed", "exact fit"],
        "+ greedy": ["mixed", "greedy"],
        "+ greedy search": ["mixed", "greedy search"],
        "+ exact fit + greedy": ["mixed", "exact fit", "greedy"],
        "+ all three": ["mixed", "exact fit", "greedy", "greedy search"],
    }
    families = list(dict.fromkeys(c["family"] for c in cases))
    for group in ("suite", "scrambled"):
        print(f"{group:<22}", *(f"{f:>10}" for f in families), f"{'total':>9}")
        for name, kinds in mixes.items():
            best = {c["id"]: min(t[0] for k in kinds for t in c["tries"][k]) for c in cases if c["group"] == group}
            per = [sum(best[c["id"]] for c in cases if c["group"] == group and c["family"] == f) for f in families]
            print(f"  {name:<20}", *(f"{v:>10}" for v in per), f"{sum(per):>9}")
    found = sum(c["exact"]["found"] for c in cases)
    print(f"exact fit found for {found} of {len(cases)}; slowest search {max(c['exact']['seconds'] for c in cases)} s; {time.time() - started:.0f} s in all")


if __name__ == "__main__":
    main()
