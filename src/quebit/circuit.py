"""A circuit is just a list of gates."""

import re
from dataclasses import dataclass

import numpy as np

from quebit import gates as g
from quebit.sim import apply_gate, zero_state


@dataclass(frozen=True)
class Gate:
    name: str  # "h", "x", "cx", "swap", ...
    qubits: tuple[int, ...]  # for "cx": (control, target)

    def __str__(self) -> str:
        return f"{self.name} {', '.join(map(str, self.qubits))}"


Circuit = list[Gate]

MATRICES = {
    "h": g.H, "x": g.X, "y": g.Y, "z": g.Z, "s": g.S, "t": g.T,
    "cx": g.CX, "cz": g.CZ, "swap": g.SWAP,
}  # fmt: skip


def two_qubit_count(circuit: Circuit) -> int:
    """The headline cost: how many two-qubit gates the circuit contains."""
    return sum(len(gate.qubits) == 2 for gate in circuit)


def depth(circuit: Circuit, two_qubit_only: bool = False) -> int:
    """Number of time steps when gates on different qubits run in parallel.

    With `two_qubit_only`, single-qubit gates take no time. That version is the
    one to compare between compilers, because they merge single-qubit gates
    differently.
    """
    busy_until: dict[int, int] = {}
    for gate in circuit:
        if two_qubit_only and len(gate.qubits) < 2:
            continue
        step = 1 + max((busy_until.get(q, 0) for q in gate.qubits), default=0)
        for q in gate.qubits:
            busy_until[q] = step
    return max(busy_until.values(), default=0)


def num_qubits(circuit: Circuit) -> int:
    """Smallest register that fits the circuit: highest qubit index plus one."""
    return 1 + max((q for gate in circuit for q in gate.qubits), default=-1)


def parse(text: str) -> Circuit:
    """Read a circuit from text, one gate per line, e.g. `cx 0, 1`.

    Blank lines and anything after `#` or `//` are ignored. OpenQASM-style
    `cx q[0], q[1];` is accepted too.
    """
    circuit: Circuit = []
    for line_number, raw in enumerate(text.splitlines(), start=1):
        line = re.split(r"#|//", raw)[0].strip().rstrip(";").strip()
        if not line:
            continue
        name, _, rest = line.partition(" ")
        name = name.lower()
        if name not in MATRICES:
            raise ValueError(f"line {line_number}: unknown gate '{name}'")
        try:
            qubits = tuple(int(re.sub(r"[^0-9]", "", part)) for part in rest.split(","))
        except ValueError:
            raise ValueError(f"line {line_number}: could not read the qubits in '{raw.strip()}'") from None
        expected = int(np.log2(len(MATRICES[name])))
        if len(qubits) != expected:
            raise ValueError(f"line {line_number}: '{name}' takes {expected} qubit(s), got {len(qubits)}")
        if len(set(qubits)) != len(qubits):
            raise ValueError(f"line {line_number}: '{name}' needs {expected} different qubits")
        circuit.append(Gate(name, qubits))
    return circuit


def simulate(circuit: Circuit, n: int, state: np.ndarray | None = None) -> np.ndarray:
    """Run the circuit on n qubits, starting from `state` (default |00...0>)."""
    state = zero_state(n) if state is None else state
    for gate in circuit:
        state = apply_gate(state, MATRICES[gate.name], gate.qubits)
    return state
