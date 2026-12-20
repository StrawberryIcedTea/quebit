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

With `commute=True` the router may also run gates in a different order when
they share a qubit, as long as they commute: applying them in either order
gives the same result. See `commuting_kind`. More gates are then ready at any
moment, so the router has more gates to choose from and to steer by.

One qubit can then have dozens of gates ready at once, and it can only do one
at a time. `focus` keeps the router on the nearest: the ready gates are taken
closest first, and a gate counts as blocked now only if neither of its qubits
already has `focus` gates. The other ready gates are treated like later gates.

Several SWAPs often have exactly the same score. By default the first one
wins, so the router always gives the same answer. Pass `rng` to pick among
them at random instead: each seed then gives a different, equally reasonable
routing, and a caller can try several and keep the best.

`depth_weight` makes the router care about time as well as distance. It keeps
a clock per physical qubit: the layer in which that qubit's last two-qubit
gate finishes. A SWAP can only start once both its qubits are free, so a SWAP
on two qubits that have been idle starts sooner and runs alongside the others.
Each layer a SWAP would start later than the earliest candidate adds
`depth_weight` to its score, up to `depth_cap` layers (None for no limit).
With a weight of 0 the router only counts SWAPs.

`bridge` (experimental) lets the router run a gate whose qubits are two
connections apart without moving anything: a CX through the qubit in between
costs four CX, the same as a SWAP plus the gate, but everyone stays where they
are. It is used when the best SWAP scores worse than -1 + `bridge`, that is,
when bringing the two qubits together would pull them away from their next
gates. See experiments/bridge.py for what it is worth.

The lowest score wins. Everything else (run what can run, one SWAP at a time,
fall back to the naive walk if stuck) is the same as the chunk router.
"""

import random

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


def commuting_kind(gate: Gate, qubit: int) -> str | None:
    """How a gate acts on one of its qubits, for deciding which gates commute.

      "z"   the gate only looks at whether the qubit is 0 or 1, or adjusts its phase:
            z, s, t, both qubits of a cz, and the control of a cx
      "x"   the gate flips the qubit, or flips it depending on another: x, and the target of a cx
      None  anything else (h, y, swap)

    Two gates commute if, on every qubit they share, they have the same kind and it is not None.
    """
    if gate.name in ("z", "s", "t", "cz"):
        return "z"
    if gate.name == "x":
        return "x"
    if gate.name == "cx":
        return "z" if qubit == gate.qubits[0] else "x"
    return None


def route_per_qubit(
    circuit: Circuit,
    chip: Chip,
    placement: list[int] | None = None,
    gates_per_qubit: int | None = 2,
    layers: int | None = None,
    later_weight: float = 0.5,
    merge_bonus: float = 0.0,
    commute: bool = False,
    focus: int | None = None,
    rng: random.Random | None = None,
    depth_weight: float = 0.0,
    depth_cap: int | None = 3,
    bridge: float | None = None,
) -> Routed:
    start = list(placement) if placement is not None else list(range(chip.num_qubits))
    where = list(start)  # where[program_qubit] = physical qubit, right now
    distance = chip.distances()
    out: list[Gate] = []
    inserted: list[bool] = []
    serves: list[str] = []

    # Which gates must wait for which. On each qubit the gates are split into groups, in order:
    # a gate must wait for every earlier group on each of its qubits, but not for the gates in
    # its own group. Without `commute` every gate is a group of its own, which is plain circuit
    # order. With it, neighbouring gates of the same commuting kind share a group.
    groups: dict[int, list[list[int]]] = {}  # per qubit: its groups, each a list of gate indexes
    group_of: list[dict[int, int]] = [{} for _ in circuit]  # per gate, per qubit: which group it is in
    last_kind: dict[int, str | None] = {}
    for i, gate in enumerate(circuit):
        for q in gate.qubits:
            kind = commuting_kind(gate, q) if commute else None
            mine = groups.setdefault(q, [])
            if not mine or kind is None or kind != last_kind[q]:
                mine.append([])
            mine[-1].append(i)
            group_of[i][q] = len(mine) - 1
            last_kind[q] = kind
    current = {q: 0 for q in groups}  # per qubit: the group whose gates may run now
    left = {q: len(groups[q][0]) for q in groups}  # per qubit: gates of that group still to run

    def is_ready(i: int) -> bool:
        return all(group_of[i][q] == current[q] for q in circuit[i].qubits)

    ready = {i for i in range(len(circuit)) if is_ready(i)}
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
    busy_until = [0] * chip.num_qubits  # per physical qubit: the layer its last two-qubit gate finishes in

    def run(i: int) -> None:
        out.append(Gate(circuit[i].name, tuple(where[q] for q in circuit[i].qubits)))
        inserted.append(False)
        serves.append(str(circuit[i]))
        if len(circuit[i].qubits) == 2:
            a, b = (where[q] for q in circuit[i].qubits)
            last_two[a] = last_two[b] = (len(out) - 1, False)
            busy_until[a] = busy_until[b] = max(busy_until[a], busy_until[b]) + 1
        done[i] = True
        ready.discard(i)
        for q in circuit[i].qubits:
            left[q] -= 1
            if left[q] == 0 and current[q] + 1 < len(groups[q]):  # this qubit moves on to its next group
                current[q] += 1
                left[q] = len(groups[q][current[q]])
                ready.update(j for j in groups[q][current[q]] if is_ready(j))

    def swap(a: int, b: int, why: str) -> None:
        out.append(Gate("swap", (a, b)))
        inserted.append(True)
        serves.append(why)
        # Three layers for a SWAP on its own, one extra if it merges with the gate before it.
        merges = a in last_two and last_two[a] == last_two.get(b) and not last_two[a][1]
        busy_until[a] = busy_until[b] = max(busy_until[a], busy_until[b]) + (1 if merges else 3)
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
        blocked_on: dict[int, list[int]] = {}  # per program qubit: the blocked gates it is part of
        for i in blocked:
            for q in circuit[i].qubits:
                blocked_on.setdefault(q, []).append(i)
        if focus is not None:  # nearest gates first; a gate is kept only if both its qubits have room for it

            def apart(i: int) -> int:
                return distance[where[circuit[i].qubits[0]]][where[circuit[i].qubits[1]]]

            front, kept = set(), dict.fromkeys(blocked_on, 0)
            for i in sorted(blocked, key=lambda i: (apart(i), i)):
                if all(kept[q] < focus for q in circuit[i].qubits):
                    front.add(i)
                    for q in circuit[i].qubits:
                        kept[q] += 1
            blocked = sorted(front)
            blocked_on = {q: [i for i in mine if i in front] for q, mine in blocked_on.items()}
        else:
            front = ready
        latest_layer = None if layers is None else min(layer[i] for i in blocked) + layers

        def upcoming(program_qubit: int) -> list[int]:
            """The later gates on one qubit that a SWAP moving it should care about."""
            mine = gates_on[program_qubit]
            while finished[program_qubit] < len(mine) and done[mine[finished[program_qubit]]]:
                finished[program_qubit] += 1
            picked = []
            for i in mine[finished[program_qubit] :]:
                if done[i]:  # with `commute`, a qubit's gates do not finish in order
                    continue
                if gates_per_qubit is not None and len(picked) == gates_per_qubit:
                    break
                if latest_layer is not None and layer[i] > latest_layer:
                    break
                if i not in front:  # blocked gates are counted separately, at full weight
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
            # A SWAP only changes the distance of gates on the two qubits it moves.
            moved_now = set(blocked_on.get(occupant[a], ())) | set(blocked_on.get(occupant[b], ()))
            return change(a, b, moved_now) + later_weight * change(a, b, later) - (merge_bonus if mergeable else 0.0)

        candidates = sorted(
            {
                (min(p, nb), max(p, nb))
                for i in blocked
                for p in (where[q] for q in circuit[i].qubits)
                for nb in chip.neighbours[p]
            }
            - {previous_swap}  # never undo the SWAP just made
        )
        # Equal scores: the lowest-numbered connection wins, or a random one if `rng` is given.
        if depth_weight:
            starts = {edge: max(busy_until[edge[0]], busy_until[edge[1]]) for edge in candidates}
            earliest = min(starts.values())
            late = (lambda edge: starts[edge] - earliest) if depth_cap is None else (lambda edge: min(starts[edge] - earliest, depth_cap))
            timed = lambda edge: score(edge) + depth_weight * late(edge)  # noqa: E731
        else:
            timed = score
        best = min(candidates, key=lambda edge: (timed(edge), rng.random() if rng else 0, edge))
        if bridge is not None and score(best) > -1 + bridge:
            two_apart = [i for i in blocked if circuit[i].name in ("cx", "cz") and distance[where[circuit[i].qubits[0]]][where[circuit[i].qubits[1]]] == 2]
            if two_apart:
                i = two_apart[0]
                a, c = (where[q] for q in circuit[i].qubits)
                middle = next(p for p in chip.neighbours[a] if c in chip.neighbours[p])
                # cx a,c  =  cx a,m ; cx m,c ; cx a,m ; cx m,c.   cz is the same with an h on c either side.
                steps = [Gate("cx", (a, middle)), Gate("cx", (middle, c)), Gate("cx", (a, middle)), Gate("cx", (middle, c))]
                if circuit[i].name == "cz":
                    steps = [Gate("h", (c,)), *steps, Gate("h", (c,))]
                original = len(out)
                for n, step in enumerate(steps):
                    out.append(step)
                    inserted.append(n > 0)  # the first stands for the original gate, the rest are extra
                    serves.append(f"{circuit[i]}, bridged through physical qubit {middle}")
                finish = max(busy_until[a], busy_until[middle], busy_until[c]) + 4
                for p in (a, middle, c):
                    busy_until[p] = finish
                    last_two[p] = (original, True)  # nothing merges with a bridge
                done[i] = True
                ready.discard(i)
                for q in circuit[i].qubits:
                    left[q] -= 1
                    if left[q] == 0 and current[q] + 1 < len(groups[q]):
                        current[q] += 1
                        left[q] = len(groups[q][current[q]])
                        ready.update(j for j in groups[q][current[q]] if is_ready(j))
                swaps_without_progress, previous_swap = 0, None
                continue
        moved = [f"q{occupant[p]}" for p in best]
        swap(*best, f"{circuit[blocked[0]]}, weighing the next gates of {moved[0]} and {moved[1]}")
        previous_swap = best
        swaps_without_progress += 1

    return Routed(out, where, inserted, start, list(circuit), serves)
