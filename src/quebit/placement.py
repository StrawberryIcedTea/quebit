"""Choosing where each program qubit starts on the chip.

A placement is a list: placement[program_qubit] = physical qubit. Every router
takes one. The default, qubit i on physical qubit i, ignores the circuit
completely, and the router then spends SWAPs undoing it.

Two tools here, both deterministic:

  improve_by_exchange   lower a placement's "cost" by exchanging pairs of qubits
  round_trips           route forwards, then backwards, and use where that ends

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
