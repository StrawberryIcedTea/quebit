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

The work is done by `ChunkRouter`, which makes one decision per `step()`. That
lets an experiment change the chunk size partway through a circuit, or copy the
router, try several sizes for the next stretch, and keep the best.
`route_chunked` is the plain version: one chunk size from start to finish.
"""

from quebit.circuit import Circuit, Gate
from quebit.compiler import Chip, Routed, _swap_occupants


class ChunkRouter:
    """Routes a circuit one decision at a time. Call `step` until it returns False."""

    def __init__(self, circuit: Circuit, chip: Chip, placement: list[int] | None = None, later_weight: float = 0.5):
        self.circuit = circuit
        self.chip = chip
        self.later_weight = later_weight
        self.distance = chip.distances()
        self.start = list(placement) if placement is not None else list(range(chip.num_qubits))
        self.where = list(self.start)  # where[program_qubit] = physical qubit, right now
        self.out: list[Gate] = []
        self.inserted: list[bool] = []
        self.serves: list[str] = []

        # Which gates must wait for which: a gate waits for the previous gate on each of its qubits.
        self.waiting = [0] * len(circuit)  # how many gates this one is still waiting for
        self.unlocks: list[list[int]] = [[] for _ in circuit]  # gates that wait for this one
        last_on: dict[int, int] = {}
        for i, gate in enumerate(circuit):
            before = {last_on[q] for q in gate.qubits if q in last_on}
            self.waiting[i] = len(before)
            for b in before:
                self.unlocks[b].append(i)
            for q in gate.qubits:
                last_on[q] = i
        self.ready = {i for i in range(len(circuit)) if self.waiting[i] == 0}  # nothing in front of these
        self.done = [False] * len(circuit)
        self.oldest = 0  # every gate before this index is done
        self.swaps_without_progress = 0
        self.previous_swap: tuple[int, int] | None = None
        self.two_qubit_gates_run = 0
        self.swaps = 0

    def copy(self) -> "ChunkRouter":
        """An independent router in the same state, to try something and throw it away."""
        twin = object.__new__(ChunkRouter)
        twin.__dict__.update(self.__dict__)  # the circuit, chip and dependency lists are shared, never changed
        twin.where, twin.out, twin.inserted, twin.serves = list(self.where), list(self.out), list(self.inserted), list(self.serves)
        twin.waiting, twin.ready, twin.done = list(self.waiting), set(self.ready), list(self.done)
        return twin

    def result(self) -> Routed:
        return Routed(self.out, self.where, self.inserted, self.start, list(self.circuit), self.serves)

    def _run(self, i: int) -> None:
        gate = self.circuit[i]
        self.out.append(Gate(gate.name, tuple(self.where[q] for q in gate.qubits)))
        self.inserted.append(False)
        self.serves.append(str(gate))
        self.done[i] = True
        self.ready.discard(i)
        for nxt in self.unlocks[i]:
            self.waiting[nxt] -= 1
            if self.waiting[nxt] == 0:
                self.ready.add(nxt)

    def _swap(self, a: int, b: int, why: str) -> None:
        self.out.append(Gate("swap", (a, b)))
        self.inserted.append(True)
        self.serves.append(why)
        self.swaps += 1
        _swap_occupants(self.where, a, b)

    def _runnable(self, i: int) -> bool:
        qubits = self.circuit[i].qubits
        return len(qubits) == 1 or self.chip.connected(self.where[qubits[0]], self.where[qubits[1]])

    def blocked(self) -> list[int]:
        """Run everything that can run, then say which gates are stuck. Empty means finished."""
        # Step 1. Running a gate can free more gates, so repeat until nothing moves.
        progressed = True
        while progressed:
            progressed = False
            for i in sorted(self.ready):
                if self._runnable(i):
                    self._run(i)
                    progressed = True
                    if len(self.circuit[i].qubits) == 2:
                        self.two_qubit_gates_run += 1
                        self.swaps_without_progress, self.previous_swap = 0, None
        return sorted(self.ready)

    def step(self, chunk_size: int, later: list[int] | None = None) -> bool:
        """Run what can run, then make one SWAP decision using this chunk size.

        An experiment can pass `later` to choose the chunk's later gates itself
        (as gate indexes); `chunk_size` is then ignored.
        """
        circuit, where, distance = self.circuit, self.where, self.distance
        blocked = self.blocked()
        if not blocked:
            return False

        # Step 2: the chunk. Blocked gates first, then the next two-qubit gates in circuit order.
        while self.oldest < len(circuit) and self.done[self.oldest]:
            self.oldest += 1
        if later is None:
            later = []
            i = self.oldest
            while i < len(circuit) and len(blocked) + len(later) < chunk_size:
                if not self.done[i] and i not in self.ready and len(circuit[i].qubits) == 2:
                    later.append(i)
                i += 1
        why = str(circuit[blocked[0]])
        if len(blocked) + len(later) > 1:
            why += f" and {len(blocked) + len(later) - 1} more in the chunk"

        # Safety net: the chunk scoring is going in circles, so do what the naive router does.
        if self.swaps_without_progress > self.chip.num_qubits:
            a, b = circuit[blocked[0]].qubits
            path = self.chip.shortest_path(where[a], where[b])
            for here, nxt in zip(path, path[1:-1]):
                self._swap(here, nxt, str(circuit[blocked[0]]))
            self.swaps_without_progress, self.previous_swap = 0, None
            return True

        # Step 3: score every SWAP that touches a qubit of a blocked gate.
        def cost_after(a: int, b: int) -> float:
            def apart(i: int) -> int:
                p, q = (b if where[x] == a else a if where[x] == b else where[x] for x in circuit[i].qubits)
                return distance[p][q]

            now = sum(apart(i) for i in blocked) / len(blocked)
            soon = sum(apart(i) for i in later) / len(later) if later else 0.0
            return now + self.later_weight * soon

        candidates = sorted(
            {
                (min(p, nb), max(p, nb))
                for i in blocked
                for p in (where[q] for q in circuit[i].qubits)
                for nb in self.chip.neighbours[p]
            }
            - {self.previous_swap}  # never undo the SWAP just made
        )
        best = min(candidates, key=lambda edge: (cost_after(*edge), edge))

        # Step 4: one SWAP, then look again.
        self._swap(*best, why)
        self.previous_swap = best
        self.swaps_without_progress += 1
        return True


def route_chunked(
    circuit: Circuit,
    chip: Chip,
    placement: list[int] | None = None,
    chunk_size: int = 20,
    later_weight: float = 0.5,
) -> Routed:
    router = ChunkRouter(circuit, chip, placement, later_weight)
    while router.step(chunk_size):
        pass
    return router.result()
