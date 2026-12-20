"""A deliberately tiny quantum compiler.

Pipeline (see `compile_circuit`):
  1. cancel   - delete pairs of gates that undo each other
  2. route    - insert SWAPs so every two-qubit gate sits on a chip connection
  3. expand   - rewrite each SWAP as the three CX gates it really costs
  4. cancel   - again, because the expanded SWAPs often cancel against neighbours

Everything here is the simplest version that works. The router in particular
is naive on purpose: it is the baseline that later, smarter routers must beat.
"""

from collections import deque
from dataclasses import dataclass, field

from quebit.circuit import Circuit, Gate

# --- the chip ---------------------------------------------------------------


class Chip:
    """Physical qubits 0..num_qubits-1 and the pairs that can interact."""

    def __init__(
        self,
        num_qubits: int,
        connections: list[tuple[int, int]],
        positions: list[tuple[float, float]] | None = None,
    ):
        self.num_qubits = num_qubits
        self.positions = positions  # where to draw each qubit, for shapes that need it
        self._distances: list[list[int]] | None = None
        self.neighbours: dict[int, list[int]] = {q: [] for q in range(num_qubits)}
        for a, b in connections:
            self.neighbours[a].append(b)
            self.neighbours[b].append(a)

    @classmethod
    def line(cls, n: int) -> "Chip":
        """n qubits in a row: 0 - 1 - 2 - ... - (n-1)."""
        return cls(n, [(i, i + 1) for i in range(n - 1)])

    @classmethod
    def ring(cls, n: int) -> "Chip":
        """A line whose two ends are also connected."""
        return cls(n, [(i, (i + 1) % n) for i in range(n)])

    @classmethod
    def grid(cls, rows: int, cols: int) -> "Chip":
        """rows x cols qubits, numbered left to right, top to bottom."""
        across = [(r * cols + c, r * cols + c + 1) for r in range(rows) for c in range(cols - 1)]
        down = [(r * cols + c, (r + 1) * cols + c) for r in range(rows - 1) for c in range(cols)]
        return cls(rows * cols, across + down)

    @classmethod
    def star(cls, n: int) -> "Chip":
        """Qubit 0 in the middle, connected to every other qubit."""
        return cls(n, [(0, i) for i in range(1, n)])

    @classmethod
    def full(cls, n: int) -> "Chip":
        """Every pair connected (trapped-ion style): nothing ever needs routing."""
        return cls(n, [(a, b) for a in range(n) for b in range(a + 1, n)])

    @classmethod
    def heavy_hex(cls, rows: int, width: int) -> "Chip":
        """The layout style of IBM's current chips: sparse, so errors spread less.

        `rows` long rows of `width` qubits each. Neighbouring rows are joined
        only through single "bridge" qubits, one every fourth column, with the
        bridges shifted by two columns on alternate gaps. No qubit has more
        than 3 neighbours. Qubits are numbered row, then the bridges below it,
        then the next row, the way IBM numbers them.

            0 - 1 - 2 - 3 - 4 - 5 - 6
            |               |
            7               8
            |               |
            9 - 10- 11- 12- 13- 14- 15
        """
        connections: list[tuple[int, int]] = []
        positions: list[tuple[float, float]] = []
        row_start: list[int] = []
        bridges: list[list[tuple[int, int]]] = []  # per gap: (column, qubit)
        count = 0
        for r in range(rows):
            row_start.append(count)
            connections += [(count + c, count + c + 1) for c in range(width - 1)]
            positions += [(c, 2 * r) for c in range(width)]
            count += width
            if r < rows - 1:
                columns = range(0 if r % 2 == 0 else 2, width, 4)
                bridges.append([(c, count + i) for i, c in enumerate(columns)])
                positions += [(c, 2 * r + 1) for c in columns]
                count += len(columns)
        for r, gap in enumerate(bridges):
            for column, qubit in gap:
                connections += [(row_start[r] + column, qubit), (qubit, row_start[r + 1] + column)]
        return cls(count, connections, positions)

    @property
    def connections(self) -> list[tuple[int, int]]:
        return [(a, b) for a in self.neighbours for b in self.neighbours[a] if a < b]

    def connected(self, a: int, b: int) -> bool:
        return b in self.neighbours[a]

    def distances(self) -> list[list[int]]:
        """distances()[a][b] = fewest connections to cross from a to b. Worked out once, then kept."""
        if self._distances is None:
            table = []
            for start in range(self.num_qubits):
                row = [self.num_qubits] * self.num_qubits  # stays this large if unreachable
                row[start] = 0
                queue = deque([start])
                while queue:
                    here = queue.popleft()
                    for nxt in self.neighbours[here]:
                        if row[nxt] > row[here] + 1:
                            row[nxt] = row[here] + 1
                            queue.append(nxt)
                table.append(row)
            self._distances = table
        return self._distances

    def shortest_path(self, start: int, end: int) -> list[int]:
        """Physical qubits from start to end inclusive (breadth-first search)."""
        came_from = {start: start}
        queue = deque([start])
        while queue:
            here = queue.popleft()
            if here == end:
                break
            for nxt in self.neighbours[here]:
                if nxt not in came_from:
                    came_from[nxt] = here
                    queue.append(nxt)
        if end not in came_from:
            raise ValueError(f"no path between physical qubits {start} and {end}")
        path = [end]
        while path[-1] != start:
            path.append(came_from[path[-1]])
        return path[::-1]


# --- pass 1: cancellation ---------------------------------------------------

# Gates that are their own inverse: applying one twice does nothing.
SELF_INVERSE = {"h", "x", "y", "z", "cx", "cz", "swap"}


def cancel(circuit: Circuit) -> Circuit:
    """Remove pairs of identical self-inverse gates with nothing in between.

    "Nothing in between" means no other gate touches any of the pair's qubits,
    so `cx 0,1 ; h 2 ; cx 0,1` still cancels. Removing a pair can expose
    another pair around it, and those are caught too.
    """
    out: list[Gate] = []
    for gate in circuit:
        previous = _last_gate_on_all(out, gate.qubits)
        if previous is not None and gate.name in SELF_INVERSE and out[previous] == gate:
            del out[previous]
        else:
            out.append(gate)
    return out


def _last_gate_on_all(circuit: Circuit, qubits: tuple[int, ...]) -> int | None:
    """Index of the most recent gate touching any of `qubits`, or None."""
    for i in range(len(circuit) - 1, -1, -1):
        if set(circuit[i].qubits) & set(qubits):
            return i
    return None


# --- pass 2: routing --------------------------------------------------------


@dataclass
class Routed:
    circuit: Circuit  # gates on PHYSICAL qubits
    placement: list[int]  # placement[program_qubit] = physical qubit, at the END
    inserted: list[bool] = field(default_factory=list)  # per gate: True if the router added it
    start: list[int] = field(default_factory=list)  # placement[program_qubit] at the START
    source: Circuit = field(default_factory=list)  # the circuit the router was given
    # Per gate, in words: the original gate it is, or for a SWAP what it was added for.
    # Routers that keep the gates in order can leave this empty.
    serves: list[str] = field(default_factory=list)


def route(circuit: Circuit, chip: Chip, placement: list[int] | None = None) -> Routed:
    """Make every two-qubit gate act on connected physical qubits.

    Naive method: take the gates in order. If a gate's two qubits are not
    neighbours, walk the first one along the shortest path towards the second,
    one SWAP per step, until they touch.

    `placement` says where each program qubit starts; the default puts program
    qubit i on physical qubit i.
    """
    start = list(placement) if placement is not None else list(range(chip.num_qubits))
    where = list(start)
    out: list[Gate] = []
    inserted: list[bool] = []

    for gate in circuit:
        if len(gate.qubits) == 2:
            a, b = gate.qubits
            path = chip.shortest_path(where[a], where[b])
            # path = [where[a], step, step, ..., where[b]]; stop one short of b.
            for here, nxt in zip(path, path[1:-1]):
                out.append(Gate("swap", (here, nxt)))
                inserted.append(True)
                _swap_occupants(where, here, nxt)
        out.append(Gate(gate.name, tuple(where[q] for q in gate.qubits)))
        inserted.append(False)

    return Routed(out, where, inserted, start, list(circuit))


def _swap_occupants(where: list[int], phys_a: int, phys_b: int) -> None:
    """Record that the program qubits living on phys_a and phys_b traded places."""
    for program_qubit, phys in enumerate(where):
        if phys == phys_a:
            where[program_qubit] = phys_b
        elif phys == phys_b:
            where[program_qubit] = phys_a


# --- pass 3: expand SWAPs ---------------------------------------------------


def expand_swaps(circuit: Circuit) -> Circuit:
    """Replace each SWAP with the three CX gates most chips build it from."""
    out: list[Gate] = []
    for gate in circuit:
        if gate.name == "swap":
            a, b = gate.qubits
            out += [Gate("cx", (a, b)), Gate("cx", (b, a)), Gate("cx", (a, b))]
        else:
            out.append(gate)
    return out


# --- pass 3, improved: merge each SWAP with the gate next to it --------------

# A SWAP next to a CX or CZ on the same two qubits does not need three CX of
# its own. The pair can be written together with two CX in total:
#
#     cx a,b  then  swap a,b   =   cx b,a ; cx a,b
#     swap a,b  then  cx a,b   =   cx a,b ; cx b,a
#     cz a,b  and  swap a,b    =   h a ; cx a,b ; cx b,a ; h b     (either order)
#
# So gate + SWAP costs 2 two-qubit gates instead of 4.


def _gate_then_swap(gate: Gate) -> list[Gate]:
    a, b = gate.qubits
    if gate.name == "cx":
        return [Gate("cx", (b, a)), Gate("cx", (a, b))]
    return [Gate("h", (a,)), Gate("cx", (a, b)), Gate("cx", (b, a)), Gate("h", (b,))]


def _swap_then_gate(gate: Gate) -> list[Gate]:
    a, b = gate.qubits
    if gate.name == "cx":
        return [Gate("cx", (a, b)), Gate("cx", (b, a))]
    return _gate_then_swap(gate)  # CZ and SWAP give the same result in either order


def merge_swaps(circuit: Circuit) -> Circuit:
    """Like `expand_swaps`, but a SWAP beside a CX or CZ on the same pair is merged with it.

    "Beside" means no other two-qubit gate touches either qubit in between.
    Single-qubit gates in between do not get in the way: a single-qubit gate
    before a SWAP is the same as that gate on the other qubit after the SWAP,
    so they are moved to the far side of the SWAP. A gate merges with at most
    one SWAP, and a SWAP with at most one gate. SWAPs with nothing to merge
    with are written as three CX, as before.
    """
    blocks: list[list[Gate] | None] = []  # the output, as blocks of gates; None = moved elsewhere
    kind: list[str] = []  # per block: "single", "gate" (a CX or CZ), "swap", or "merged"
    on_wire: dict[int, list[int]] = {}  # per qubit: the blocks that touch it, oldest first

    def add(block: list[Gate], what: str, qubits: tuple[int, ...]) -> None:
        blocks.append(block)
        kind.append(what)
        for q in qubits:
            on_wire.setdefault(q, []).append(len(blocks) - 1)

    def partner(a: int, b: int, wanted: str) -> int | None:
        """The block both qubits last met, single-qubit gates aside, if it is a `wanted` on this pair."""
        found = []
        for q in (a, b):
            behind = [i for i in on_wire.get(q, []) if kind[i] != "single"]
            found.append(behind[-1] if behind else None)
        i = found[0]
        if i is None or i != found[1] or kind[i] != wanted or set(blocks[i][0].qubits) != {a, b}:
            return None
        return i

    def take_singles_after(i: int, a: int, b: int) -> list[Gate]:
        """Remove the single-qubit gates on a and b that come after block i; return them on the other qubit."""
        other = {a: b, b: a}
        moved = []
        for q in (a, b):
            while on_wire[q][-1] != i:
                j = on_wire[q].pop()
                moved.append(Gate(blocks[j][0].name, (other[q],)))
                blocks[j] = None
        return moved[::-1]  # gates on one qubit keep their order; the two qubits do not affect each other

    for gate in circuit:
        if len(gate.qubits) != 2:
            add([gate], "single", gate.qubits)
            continue
        a, b = gate.qubits
        if gate.name == "swap":
            i = partner(a, b, "gate")
            if i is not None:  # gate, [singles], SWAP  ->  merged pair, [singles on the other qubit]
                singles = take_singles_after(i, a, b)
                blocks[i], kind[i] = _gate_then_swap(blocks[i][0]) + singles, "merged"
            else:
                add([gate], "swap", gate.qubits)
        elif gate.name in ("cx", "cz"):
            i = partner(a, b, "swap")
            if i is not None:  # SWAP, [singles], gate  ->  [singles on the other qubit], merged pair
                singles = take_singles_after(i, a, b)
                blocks[i], kind[i] = singles + _swap_then_gate(gate), "merged"
            else:
                add([gate], "gate", gate.qubits)
        else:
            add([gate], "other", gate.qubits)

    out: list[Gate] = []
    for block, what in zip(blocks, kind):
        if block is not None:
            out += expand_swaps(block) if what == "swap" else block
    return out


# --- the whole pipeline -----------------------------------------------------


@dataclass
class Stage:
    """The circuit after one pass, kept so the interface can show every step."""

    name: str
    circuit: Circuit
    note: str = ""  # one sentence on what this pass did
    physical: bool = False  # False: wires are program qubits. True: physical qubits.


@dataclass
class Compiled:
    circuit: Circuit  # the final circuit, on PHYSICAL qubits
    placement: list[int]  # placement[program_qubit] = physical qubit, at the END
    stages: list[Stage]  # the circuit after each pass, in order
    routed: Routed  # the router's own output, before SWAPs were expanded


def compile_circuit(circuit: Circuit, chip: Chip, placement: list[int] | None = None) -> Compiled:
    """The naive pipeline. Registered as the model "naive" in quebit.models."""
    tidy = cancel(circuit)
    routed = route(tidy, chip, placement)
    expanded = expand_swaps(routed.circuit)
    final = cancel(expanded)
    stages = [
        Stage("Original", circuit, "The circuit as written."),
        Stage("Cancelled", tidy, "Pairs of gates that undo each other have been removed."),
        Stage(
            "Routed",
            routed.circuit,
            "SWAPs (highlighted) have been inserted so every two-qubit gate sits on a chip connection.",
            physical=True,
        ),
        Stage(
            "SWAPs expanded",
            expanded,
            "Each SWAP is written out as the three CX gates it costs on real hardware.",
            physical=True,
        ),
        Stage("Final", final, "One more cancellation pass. This is what would run on the chip.", physical=True),
    ]
    return Compiled(final, routed.placement, stages, routed)
