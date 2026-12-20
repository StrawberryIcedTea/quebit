"""Checks that a compiled circuit is still correct."""

import numpy as np

from quebit.circuit import Circuit, simulate
from quebit.compiler import Chip, Compiled

# A state of n qubits is 2**n numbers. 16 qubits is 65,536, which numpy handles in
# milliseconds per gate; every extra qubit doubles the time and the memory.
MAX_SIMULATED_QUBITS = 16


def legal(circuit: Circuit, chip: Chip) -> bool:
    """Every two-qubit gate sits on a connection of the chip."""
    return all(chip.connected(*gate.qubits) for gate in circuit if len(gate.qubits) == 2)


def _physical_indexes(size: int, placement: list[int]) -> np.ndarray:
    """For every program-order index, the index of the same basis state on the chip:
    bit q of the program index becomes bit placement[q]."""
    program = np.arange(size)
    physical = np.zeros(size, dtype=np.int64)
    for q, phys in enumerate(placement):
        physical |= ((program >> q) & 1) << phys
    return physical


def to_program_order(state: np.ndarray, placement: list[int]) -> np.ndarray:
    """Re-index a state on physical qubits so bit q is program qubit q again."""
    return state[_physical_indexes(len(state), placement)]


def to_physical_order(state: np.ndarray, placement: list[int]) -> np.ndarray:
    """The reverse of `to_program_order`: lay a program-order state out on the chip."""
    out = np.empty_like(state)
    out[_physical_indexes(len(state), placement)] = state
    return out


def equivalent(original: Circuit, compiled: Compiled, chip: Chip, seed: int = 0) -> bool | None:
    """Simulate both circuits on a random input and compare the results.

    Returns None when the check cannot run: the chip is too big to simulate.
    """
    n = chip.num_qubits
    if n > MAX_SIMULATED_QUBITS:
        return None
    rng = np.random.default_rng(seed)
    start = rng.normal(size=2**n) + 1j * rng.normal(size=2**n)
    start /= np.linalg.norm(start)
    expected = simulate(original, n, start)
    # A model may start program qubits anywhere on the chip, so lay the
    # input out the way the compiler did before running its circuit.
    placed = to_physical_order(start, compiled.routed.start)
    actual = to_program_order(simulate(compiled.circuit, n, placed), compiled.placement)
    return bool(np.allclose(actual, expected, atol=1e-9))
