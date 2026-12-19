"""A router that scores each SWAP only against the gates it actually affects.

A SWAP moves exactly two program qubits. Every other qubit stays where it is,
so the only upcoming gates the SWAP can help or hurt are the ones on those two
qubits. The chunk router ignores this: it scores a SWAP against the next 20
gates of the whole circuit, most of which the SWAP does not touch.

Here, for each candidate SWAP, the "later" gates are picked per qubit:

  which gates   the upcoming two-qubit gates on the two qubits the SWAP moves
  how many      at most `gates_per_qubit` for each of the two qubits
  how soon      only gates within `layers` layers of the gates blocked now

Either limit can be switched off with None. A layer is a set of gates that can
run at the same moment, so `layers` measures time, where `gates_per_qubit`
just counts. The score of a SWAP is how much closer (or further) it brings
the qubit pairs:

    change for the gates blocked now  +  later_weight x change for the later gates

A SWAP that can be merged also gets `merge_bonus` taken off its score. A SWAP
directly after a CX or CZ on the same two qubits costs one extra two-qubit
gate instead of three once `compiler.merge_swaps` has run, so it is worth
choosing even when it is slightly worse for the distances.

The lowest score wins. Everything else (run what can run, one SWAP at a time,
fall back to the naive walk if stuck) is the same as the chunk router.
"""

from quebit.circuit import Circuit, Gate
from quebit.compiler import Chip, Routed, _swap_occupants


def two_qubit_layers(circuit: Circuit) -> dict[int, int]:
    """Layer of each two-qubit gate, by its index. Layer 0 can run first.

    A gate's layer is one more than the latest layer among earlier gates on
    its qubits. Single-qubit gates never need routing, so they are skipped.
    """
    free_from: dict[int, int] = {}  # qubit -> first layer in which it is free again
    layer: dict[int, int] = {}
    for i, gate in enumerate(circuit):
        if len(gate.qubits) == 2:
            layer[i] = max(free_from.get(q, 0) for q in gate.qubits)
            for q in gate.qubits:
                free_from[q] = layer[i] + 1
    return layer


def route_per_qubit(
    circuit: Circuit,
    chip: Chip,
    placement: list[int] | None = None,
    gates_per_qubit: int | None = 2,
    layers: int | None = None,
    later_weight: float = 0.5,
    merge_bonus: float = 0.0,
) -> Routed:
    start = list(placement) if placement is not None else list(range(chip.num_qubits))
    where = list(start)  # where[program_qubit] = physical qubit, right now
    distance = chip.distances()
    out: list[Gate] = []
    inserted: list[bool] = []
    serves: list[str] = []

    # Which gates must wait for which: a gate waits for the previous gate on each of its qubits.
    waiting = [0] * len(circuit)
    unlocks: list[list[int]] = [[] for _ in circuit]
    last_on: dict[int, int] = {}
    for i, gate in enumerate(circuit):
        before = {last_on[q] for q in gate.qubits if q in last_on}
        waiting[i] = len(before)
        for b in before:
            unlocks[b].append(i)
        for q in gate.qubits:
            last_on[q] = i
    ready = {i for i in range(len(circuit)) if waiting[i] == 0}
    done = [False] * len(circuit)

    layer = two_qubit_layers(circuit)
    # For each program qubit, its two-qubit gates in order, and how many of them are finished.
    gates_on: dict[int, list[int]] = {q: [] for q in range(chip.num_qubits)}
    for i in layer:
        for q in circuit[i].qubits:
            gates_on[q].append(i)
    finished = {q: 0 for q in gates_on}
    # Per physical qubit, the last two-qubit gate or SWAP on it: (its place in `out`, is it a SWAP).
    # A SWAP on a and b can merge when both saw the same gate last and that gate is not a SWAP.
    last_two: dict[int, tuple[int, bool]] = {}

    def run(i: int) -> None:
        out.append(Gate(circuit[i].name, tuple(where[q] for q in circuit[i].qubits)))
        inserted.append(False)
        serves.append(str(circuit[i]))
        if len(circuit[i].qubits) == 2:
            for q in circuit[i].qubits:
                last_two[where[q]] = (len(out) - 1, False)
        done[i] = True
        ready.discard(i)
        for nxt in unlocks[i]:
            waiting[nxt] -= 1
            if waiting[nxt] == 0:
                ready.add(nxt)

    def swap(a: int, b: int, why: str) -> None:
        out.append(Gate("swap", (a, b)))
        inserted.append(True)
        serves.append(why)
        last_two[a] = last_two[b] = (len(out) - 1, True)
        _swap_occupants(where, a, b)

    def runnable(i: int) -> bool:
        qubits = circuit[i].qubits
        return len(qubits) == 1 or chip.connected(where[qubits[0]], where[qubits[1]])

    swaps_without_progress = 0
    previous_swap: tuple[int, int] | None = None
    while True:
        # Run everything that can run. Running a gate can free more gates.
        progressed = True
        while progressed:
            progressed = False
            for i in sorted(ready):
                if runnable(i):
                    run(i)
                    progressed = True
                    if len(circuit[i].qubits) == 2:
                        swaps_without_progress, previous_swap = 0, None
        if not ready:
            break
        blocked = sorted(ready)

        # Safety net: the scoring is going in circles, so do what the naive router does.
        if swaps_without_progress > chip.num_qubits:
            a, b = circuit[blocked[0]].qubits
            path = chip.shortest_path(where[a], where[b])
            for here, nxt in zip(path, path[1:-1]):
                swap(here, nxt, str(circuit[blocked[0]]))
            swaps_without_progress, previous_swap = 0, None
            continue

        occupant = {phys: program for program, phys in enumerate(where)}
        latest_layer = None if layers is None else min(layer[i] for i in blocked) + layers

        def upcoming(program_qubit: int) -> list[int]:
            """The later gates on one qubit that a SWAP moving it should care about."""
            mine = gates_on[program_qubit]
            while finished[program_qubit] < len(mine) and done[mine[finished[program_qubit]]]:
                finished[program_qubit] += 1
            picked = []
            for i in mine[finished[program_qubit] :]:
                if gates_per_qubit is not None and len(picked) == gates_per_qubit:
                    break
                if latest_layer is not None and layer[i] > latest_layer:
                    break
                if i not in ready:  # blocked gates are counted separately, at full weight
                    picked.append(i)
            return picked

        def change(a: int, b: int, gates) -> int:
            """How much further apart (+) or closer (-) these gates' qubits get if a and b swap."""
            total = 0
            for i in gates:
                p, q = (where[x] for x in circuit[i].qubits)
                p2, q2 = (b if x == a else a if x == b else x for x in (p, q))
                total += distance[p2][q2] - distance[p][q]
            return total

        def score(edge: tuple[int, int]) -> float:
            a, b = edge
            later = set(upcoming(occupant[a])) | set(upcoming(occupant[b]))
            mergeable = a in last_two and last_two[a] == last_two.get(b) and not last_two[a][1]
            return change(a, b, blocked) + later_weight * change(a, b, later) - (merge_bonus if mergeable else 0.0)

        candidates = sorted(
            {
                (min(p, nb), max(p, nb))
                for i in blocked
                for p in (where[q] for q in circuit[i].qubits)
                for nb in chip.neighbours[p]
            }
            - {previous_swap}  # never undo the SWAP just made
        )
        best = min(candidates, key=lambda edge: (score(edge), edge))
        moved = [f"q{occupant[p]}" for p in best]
        swap(*best, f"{circuit[blocked[0]]}, weighing the next gates of {moved[0]} and {moved[1]}")
        previous_swap = best
        swaps_without_progress += 1

    return Routed(out, where, inserted, start, list(circuit), serves)
