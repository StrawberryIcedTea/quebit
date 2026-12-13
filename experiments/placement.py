"""Experiments on the starting placement. Results are saved in experiments/results/placement.json.

    uv run python experiments/placement.py

Three tests, each on all 66 benchmark cases, all routed with the per-qubit
router (1 gate per qubit, weight 0.25, the best setting found so far):

  1. cost     Does a placement's cost (how far apart its gates' qubits start)
              predict how many gates the routed circuit ends up with?
  2. methods  Calculated placements (greedy build, improve by exchange), with
              and without round trips, against the default and random starts.
  3. exact    Can the circuit be laid onto the chip so that no SWAP is needed?

A placement is a list: placement[program_qubit] = physical qubit.
"""

import json
import random
import time
from multiprocessing import Pool
from pathlib import Path

import quebit.placement
from quebit.bench import suite
from quebit.circuit import two_qubit_count
from quebit.compiler import Compiled, cancel, expand_swaps
from quebit.qubit_router import route_per_qubit, two_qubit_layers
from quebit.verify import equivalent, legal

RESULTS = Path(__file__).parent / "results"
ROUTER = {"gates_per_qubit": 1, "later_weight": 0.25}
RANDOM_STARTS = 12
EXACT_BUDGET = 300_000  # give up on an exact fit after trying this many positions


def run(tidy, chip, placement):
    return route_per_qubit(tidy, chip, placement, **ROUTER)


def gates_after(routed) -> int:
    return two_qubit_count(cancel(expand_swaps(routed.circuit)))


# --- the cost of a placement ------------------------------------------------


def pair_weights(tidy, early: bool) -> dict[int, dict[int, float]]:
    """weights[a][b] = how much qubits a and b interact. With `early`, a gate in
    layer L counts 1 / (1 + L): qubits move during routing, so the start matters most."""
    layer = two_qubit_layers(tidy)
    weights: dict[int, dict[int, float]] = {}
    for i, gate in enumerate(tidy):
        if len(gate.qubits) == 2:
            a, b = gate.qubits
            w = 1 / (1 + layer[i]) if early else 1.0
            weights.setdefault(a, {}).setdefault(b, 0.0)
            weights.setdefault(b, {}).setdefault(a, 0.0)
            weights[a][b] += w
            weights[b][a] += w
    return weights


def cost(weights, distance, placement) -> float:
    """Sum over interacting pairs of (how much they interact) x (how far apart they start)."""
    return sum(w * distance[placement[a]][placement[b]] for a in weights for b, w in weights[a].items() if a < b)


# --- ways to build a placement ----------------------------------------------


def greedy(weights, chip) -> list[int]:
    """Busiest qubit on the best-connected, most central physical qubit; then, one at a time,
    the qubit that interacts most with those already placed, as close to them as possible."""
    distance = chip.distances()
    central = lambda p: (-len(chip.neighbours[p]), sum(distance[p]), p)
    free = set(range(chip.num_qubits))
    placed: dict[int, int] = {}
    busy = lambda q: sum(weights[q].values())
    waiting = set(weights)
    while waiting:
        if placed and any(set(weights[q]) & set(placed) for q in waiting):
            q = max(waiting, key=lambda q: (sum(w for p, w in weights[q].items() if p in placed), busy(q), -q))
            spot = min(free, key=lambda p: (sum(w * distance[p][placed[x]] for x, w in weights[q].items() if x in placed), central(p)))
        else:  # the first qubit, or the start of a part of the circuit not connected to the rest
            q = max(waiting, key=lambda q: (busy(q), -q))
            spot = min(free, key=central)
        placed[q] = spot
        free.discard(spot)
        waiting.discard(q)
    idle = sorted(free)  # qubits the circuit never uses in a two-qubit gate go wherever is left
    return [placed[q] if q in placed else idle.pop(0) for q in range(chip.num_qubits)]


def improve_by_exchange(weights, chip, placement) -> list[int]:
    """Exchange two qubits whenever that lowers the cost; stop when no exchange helps."""
    return quebit.placement.improve_by_exchange(weights, chip, placement)


def round_trips(tidy, chip, placement, trips: int) -> list[int]:
    """Route forwards, then the reversed circuit from where that ended. Where the
    backward pass ends is a placement that suits the start of the circuit."""
    return quebit.placement.round_trips(run, tidy, chip, placement, trips)


def exact_fit(weights, chip) -> tuple[str, list[int] | None]:
    """Search for a placement in which every interacting pair is already adjacent."""
    order: list[int] = []
    seen: set[int] = set()
    for root in sorted(weights, key=lambda q: -len(weights[q])):  # each connected part, busiest first
        if root in seen:
            continue
        queue = [root]
        seen.add(root)
        while queue:
            q = queue.pop(0)
            order.append(q)
            for nxt in sorted(weights[q], key=lambda x: -len(weights[x])):
                if nxt not in seen:
                    seen.add(nxt)
                    queue.append(nxt)
    if any(len(weights[q]) > max(len(n) for n in chip.neighbours.values()) for q in order):
        return "impossible: a qubit has more partners than any physical qubit has neighbours", None
    placed: dict[int, int] = {}
    used: set[int] = set()
    tried = 0

    def open_neighbours(p: int) -> int:
        return sum(1 for n in chip.neighbours[p] if n not in used)

    def place(index: int) -> bool:
        nonlocal tried
        if index == len(order):
            return True
        q = order[index]
        partners = [placed[x] for x in weights[q] if x in placed]
        if partners:
            options = set(chip.neighbours[partners[0]]) - used
            for p in partners[1:]:
                options &= set(chip.neighbours[p])
        else:
            options = set(range(chip.num_qubits)) - used
        still_to_place = sum(1 for x in weights[q] if x not in placed)
        # Tightest spots first: it leaves the roomy ones for later.
        for spot in sorted(options, key=lambda p: (open_neighbours(p), p)):
            if open_neighbours(spot) < still_to_place:
                continue
            tried += 1
            if tried > EXACT_BUDGET:
                return False
            placed[q] = spot
            used.add(spot)
            if place(index + 1):
                return True
            del placed[q]
            used.discard(spot)
        return False

    if not place(0):
        return ("gave up" if tried > EXACT_BUDGET else "no exact fit exists"), None
    idle = sorted(set(range(chip.num_qubits)) - used)
    return "found", [placed[q] if q in placed else idle.pop(0) for q in range(chip.num_qubits)]


# --- the tests --------------------------------------------------------------


def rank_correlation(xs: list[float], ys: list[float]) -> float | None:
    """Spearman: +1 when a lower cost always means fewer gates, 0 when unrelated."""

    def ranks(values):
        order = sorted(range(len(values)), key=lambda i: values[i])
        out = [0.0] * len(values)
        i = 0
        while i < len(order):
            j = i
            while j + 1 < len(order) and values[order[j + 1]] == values[order[i]]:
                j += 1
            for k in range(i, j + 1):
                out[order[k]] = (i + j) / 2
            i = j + 1
        return out

    rx, ry = ranks(xs), ranks(ys)
    mx, my = sum(rx) / len(rx), sum(ry) / len(ry)
    top = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    bottom = (sum((a - mx) ** 2 for a in rx) * sum((b - my) ** 2 for b in ry)) ** 0.5
    return round(top / bottom, 3) if bottom else None


def one_case(index: int) -> dict:
    case = suite()[index]
    chip, tidy = case.chip, cancel(case.circuit)
    distance = chip.distances()
    plain, early = pair_weights(tidy, early=False), pair_weights(tidy, early=True)
    default = list(range(chip.num_qubits))
    checks = {"legal": True, "wrong": 0, "simulated": 0}

    def measure(kind: str, placement: list[int]) -> dict:
        routed = run(tidy, chip, placement)
        final = cancel(expand_swaps(routed.circuit))
        checks["legal"] &= legal(final, chip) and sorted(placement) == default
        same = equivalent(case.circuit, Compiled(final, routed.placement, [], routed), chip)
        if same is not None:
            checks["simulated"] += 1
            checks["wrong"] += same is False
        return {
            "kind": kind,
            "cost": round(cost(plain, distance, placement), 2),
            "cost_early": round(cost(early, distance, placement), 2),
            "gates": two_qubit_count(final),
            "placement": placement,
        }

    rng = random.Random(index)
    randoms = [rng.sample(default, len(default)) for _ in range(RANDOM_STARTS)]
    built = greedy(plain, chip)
    exchanged = improve_by_exchange(plain, chip, built)
    exchanged_early = improve_by_exchange(early, chip, greedy(early, chip))
    exchanged_default = improve_by_exchange(plain, chip, default)

    placements = [
        measure("default", default),
        measure("default + 1 trip", round_trips(tidy, chip, default, 1)),
        measure("default + 2 trips", round_trips(tidy, chip, default, 2)),
        measure("greedy", built),
        measure("greedy + exchange", exchanged),
        measure("greedy + exchange, early gates weighted", exchanged_early),
        measure("default + exchange", exchanged_default),
        measure("greedy + exchange + 1 trip", round_trips(tidy, chip, exchanged, 1)),
        measure("greedy + exchange + 2 trips", round_trips(tidy, chip, exchanged, 2)),
        measure("early weighted + 1 trip", round_trips(tidy, chip, exchanged_early, 1)),
    ]
    placements += [measure("random", p) for p in randoms]
    placements += [measure("random + 1 trip", round_trips(tidy, chip, p, 1)) for p in randoms]

    status, fit = exact_fit(plain, chip)
    exact = {"status": status}
    if fit is not None:
        exact.update(measure("exact fit", fit))
        exact["swaps"] = sum(run(tidy, chip, fit).inserted)

    # Test 1 uses placements nobody tuned with the router: the calculated ones and the random ones.
    untuned = [p for p in placements if "trip" not in p["kind"]]
    gates = [p["gates"] for p in untuned]
    return {
        "id": case.id,
        "family": case.family,
        "qubits": case.qubits,
        "chip": case.chip_name,
        "two_qubit_in": two_qubit_count(tidy),
        "correlation": rank_correlation([p["cost"] for p in untuned], gates),
        "correlation_early": rank_correlation([p["cost_early"] for p in untuned], gates),
        "placements": placements,
        "exact": exact,
        "checks": checks,
    }


def main() -> None:
    started = time.time()
    with Pool() as pool:
        cases = pool.map(one_case, range(len(suite())), chunksize=1)
    RESULTS.mkdir(parents=True, exist_ok=True)
    settings = {"router": ROUTER, "random_starts": RANDOM_STARTS, "exact_budget": EXACT_BUDGET}
    (RESULTS / "placement.json").write_text(json.dumps({"settings": settings, "cases": cases}) + "\n")
    print(f"{len(cases)} cases in {time.time() - started:.0f} s, saved to {RESULTS / 'placement.json'}")


if __name__ == "__main__":
    main()
