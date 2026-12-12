"""A router that decides in chunks instead of one gate at a time.

The naive router looks at a single gate, walks one of its qubits to the other,
and only then looks at the next gate. It never asks whether a SWAP that helps
this gate hurts the ones right behind it.

This router looks at a chunk: the next `chunk_size` two-qubit gates that have
not run yet. It then works downwards from the chunk to single SWAPs:

  1. Run every gate that can run right now (its qubits are already neighbours).
  2. Take the chunk. Some of its gates are "blocked now": nothing is in front
     of them, they are just too far apart. The rest come later.
  3. Try every SWAP that touches a qubit of a blocked gate. Score the SWAP by
     how far apart the chunk's qubit pairs would be afterwards: the blocked
     gates count fully, the later ones count `later_weight` as much.
  4. Do the single best SWAP, then go back to step 1.

If the chunk scoring goes round in circles without getting a gate to run, the
router falls back to the naive walk for the first blocked gate, so it always
finishes.

Gates on different qubits can come out in a different order than they went in.
That is safe: two gates that share no qubit give the same result either way.
"""

from quebit.circuit import Circuit, Gate
from quebit.compiler import Chip, Routed, _swap_occupants


def route_chunked(
    circuit: Circuit,
    chip: Chip,
    placement: list[int] | None = None,
    chunk_size: int = 20,
    later_weight: float = 0.5,
) -> Routed:
    start = list(placement) if placement is not None else list(range(chip.num_qubits))
    where = list(start)  # where[program_qubit] = physical qubit, right now
    distance = chip.distances()
    out: list[Gate] = []
    inserted: list[bool] = []
    serves: list[str] = []

    # Which gates must wait for which: a gate waits for the previous gate on each of its qubits.
    waiting = [0] * len(circuit)  # how many gates this one is still waiting for
    unlocks: list[list[int]] = [[] for _ in circuit]  # gates that wait for this one
    last_on: dict[int, int] = {}
    for i, gate in enumerate(circuit):
        before = {last_on[q] for q in gate.qubits if q in last_on}
        waiting[i] = len(before)
        for b in before:
            unlocks[b].append(i)
        for q in gate.qubits:
            last_on[q] = i
    ready = {i for i in range(len(circuit)) if waiting[i] == 0}  # nothing in front of these
    done = [False] * len(circuit)
    oldest = 0  # every gate before this index is done

    def run(i: int) -> None:
        out.append(Gate(circuit[i].name, tuple(where[q] for q in circuit[i].qubits)))
        inserted.append(False)
        serves.append(str(circuit[i]))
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
        _swap_occupants(where, a, b)

    def runnable(i: int) -> bool:
        qubits = circuit[i].qubits
        return len(qubits) == 1 or chip.connected(where[qubits[0]], where[qubits[1]])

    swaps_without_progress = 0
    previous_swap: tuple[int, int] | None = None
    while True:
        # Step 1: run everything that can run. Running a gate can free more gates.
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

        # Step 2: the chunk. Blocked gates first, then the next two-qubit gates in circuit order.
        blocked = sorted(ready)
        while oldest < len(circuit) and done[oldest]:
            oldest += 1
        later: list[int] = []
        i = oldest
        while i < len(circuit) and len(blocked) + len(later) < chunk_size:
            if not done[i] and i not in ready and len(circuit[i].qubits) == 2:
                later.append(i)
            i += 1
        why = str(circuit[blocked[0]])
        if len(blocked) + len(later) > 1:
            why += f" and {len(blocked) + len(later) - 1} more in the chunk"

        # Safety net: the chunk scoring is going in circles, so do what the naive router does.
        if swaps_without_progress > chip.num_qubits:
            a, b = circuit[blocked[0]].qubits
            path = chip.shortest_path(where[a], where[b])
            for here, nxt in zip(path, path[1:-1]):
                swap(here, nxt, str(circuit[blocked[0]]))
            swaps_without_progress, previous_swap = 0, None
            continue

        # Step 3: score every SWAP that touches a qubit of a blocked gate.
        def cost_after(a: int, b: int) -> float:
            def apart(i: int) -> int:
                p, q = (b if where[x] == a else a if where[x] == b else where[x] for x in circuit[i].qubits)
                return distance[p][q]

            now = sum(apart(i) for i in blocked) / len(blocked)
            soon = sum(apart(i) for i in later) / len(later) if later else 0.0
            return now + later_weight * soon

        candidates = sorted(
            {
                (min(p, nb), max(p, nb))
                for i in blocked
                for p in (where[q] for q in circuit[i].qubits)
                for nb in chip.neighbours[p]
            }
            - {previous_swap}  # never undo the SWAP just made
        )
        best = min(candidates, key=lambda edge: (cost_after(*edge), edge))

        # Step 4: one SWAP, then look again.
        swap(*best, why)
        previous_swap = best
        swaps_without_progress += 1

    return Routed(out, where, inserted, start, list(circuit), serves)
