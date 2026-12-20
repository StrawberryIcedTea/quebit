"""Choosing where each program qubit starts on the chip.

A placement is a list: placement[program_qubit] = physical qubit. Every router
takes one. The default, qubit i on physical qubit i, ignores the circuit
completely, and the router then spends SWAPs undoing it.

Four tools here, all deterministic:

  improve_by_exchange   lower a placement's "cost" by exchanging pairs of qubits
  round_trips           route forwards, then backwards, and use where that ends
  greedy                build a placement from the circuit, one qubit at a time
  exact_fit             find a placement that needs no SWAPs at all, if there is one

The cost of a placement is, summed over every pair of qubits that share gates,
(how many gates they share) x (how far apart they start). It is only a rough
guide to how well the circuit will route: experiments/placement.py measured a
rank correlation of about 0.5 on the benchmark suite, good for chain-like
circuits and poor for circuits where one qubit talks to all the others.
"""

from collections.abc import Callable

from quebit.circuit import Circuit
from quebit.compiler import Chip, Routed

Weights = dict[int, dict[int, float]]


def pair_weights(circuit: Circuit) -> Weights:
    """weights[a][b] = number of two-qubit gates between program qubits a and b."""
    weights: Weights = {}
    for gate in circuit:
        if len(gate.qubits) == 2:
            a, b = gate.qubits
            weights.setdefault(a, {}).setdefault(b, 0.0)
            weights.setdefault(b, {}).setdefault(a, 0.0)
            weights[a][b] += 1
            weights[b][a] += 1
    return weights


def cost(weights: Weights, chip: Chip, placement: list[int]) -> float:
    distance = chip.distances()
    return sum(w * distance[placement[a]][placement[b]] for a in weights for b, w in weights[a].items() if a < b)


def improve_by_exchange(weights: Weights, chip: Chip, placement: list[int]) -> list[int]:
    """Exchange two qubits whenever that lowers the cost; stop when no exchange helps."""
    distance = chip.distances()
    place = list(placement)

    def share(q: int) -> float:
        """The part of the cost that involves qubit q."""
        return sum(w * distance[place[q]][place[x]] for x, w in weights.get(q, {}).items())

    improved = True
    while improved:
        improved = False
        for a in range(len(place)):
            for b in range(a + 1, len(place)):
                if a not in weights and b not in weights:
                    continue  # neither is used by a two-qubit gate, so exchanging them changes nothing
                before = share(a) + share(b)
                place[a], place[b] = place[b], place[a]
                if share(a) + share(b) < before - 1e-9:
                    improved = True
                else:
                    place[a], place[b] = place[b], place[a]
    return place


def greedy(weights: Weights, chip: Chip) -> list[int]:
    """A placement built from the circuit, one qubit at a time.

    The busiest qubit goes on the best-connected, most central physical qubit.
    Then, repeatedly, the qubit that interacts most with those already placed
    goes as close to its placed partners as it can. Qubits the circuit never
    uses in a two-qubit gate take whatever is left.
    """
    distance = chip.distances()

    def central(p: int) -> tuple:
        return (-len(chip.neighbours[p]), sum(distance[p]), p)

    def busy(q: int) -> float:
        return sum(weights[q].values())

    free = set(range(chip.num_qubits))
    placed: dict[int, int] = {}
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
    idle = sorted(free)
    return [placed[q] if q in placed else idle.pop(0) for q in range(chip.num_qubits)]


def exact_fit(weights: Weights, chip: Chip, budget: int = 50_000) -> list[int] | None:
    """A placement in which every interacting pair already sits on a connection, or None.

    With such a placement the circuit needs no SWAPs at all. A chain of qubits
    fits along a line this way; most circuits do not fit, and that is usually
    quick to see: a qubit with more partners than any physical qubit has
    neighbours can never fit.

    The search places qubits one at a time, each next to its partners already
    placed, and backs up when it gets stuck. It stops after `budget` attempts,
    so None can also mean "did not find one in time".
    """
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
    most_neighbours = max(len(n) for n in chip.neighbours.values())
    if any(len(weights[q]) > most_neighbours for q in order):
        return None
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
        for spot in sorted(options, key=lambda p: (open_neighbours(p), p)):  # tightest spots first
            if open_neighbours(spot) < still_to_place:
                continue
            tried += 1
            if tried > budget:
                return False
            placed[q] = spot
            used.add(spot)
            if place(index + 1):
                return True
            del placed[q]
            used.discard(spot)
        return False

    if not place(0):
        return None
    idle = sorted(set(range(chip.num_qubits)) - used)
    return [placed[q] if q in placed else idle.pop(0) for q in range(chip.num_qubits)]


def round_trips(
    route: Callable[[Circuit, Chip, list[int]], Routed],
    circuit: Circuit,
    chip: Chip,
    placement: list[int],
    trips: int,
) -> list[int]:
    """Improve a placement by routing the circuit there and back.

    Routing forwards drags interacting qubits together, so where it ends suits
    the END of the circuit. Routing the reversed circuit from there ends on a
    placement that suits the START. That is one trip. `route` is any router,
    called as route(circuit, chip, placement).
    """
    backwards = circuit[::-1]
    for _ in range(trips):
        forward = route(circuit, chip, placement)
        placement = route(backwards, chip, forward.placement).placement
    return placement
