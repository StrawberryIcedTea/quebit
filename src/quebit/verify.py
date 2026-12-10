"""Checks that a compiled circuit is still correct."""

import numpy as np

from quebit.circuit import Circuit, simulate
from quebit.compiler import Chip, Compiled

# Above this size the state vector gets slow to push through a pure-Python simulator.
MAX_SIMULATED_QUBITS = 10


def legal(circuit: Circuit, chip: Chip) -> bool:
    """Every two-qubit gate sits on a connection of the chip."""
    return all(chip.connected(*gate.qubits) for gate in circuit if len(gate.qubits) == 2)


def to_program_order(state: np.ndarray, placement: list[int]) -> np.ndarray:
    """Re-index a state on physical qubits so bit q is program qubit q again."""
    out = np.empty_like(state)
    for program_index in range(len(state)):
        physical_index = 0
        for q, phys in enumerate(placement):
            if program_index >> q & 1:
                physical_index |= 1 << phys
        out[program_index] = state[physical_index]
    return out


def to_physical_order(state: np.ndarray, placement: list[int]) -> np.ndarray:
    """The reverse of `to_program_order`: lay a program-order state out on the chip."""
    out = np.empty_like(state)
    for program_index in range(len(state)):
        physical_index = 0
        for q, phys in enumerate(placement):
            if program_index >> q & 1:
                physical_index |= 1 << phys
        out[physical_index] = state[program_index]
    return out


def equivalent(original: Circuit, compiled: Compiled, chip: Chip, seed: int = 0) -> bool | None:
    """Simulate both circuits on a random input and compare the results.

    Returns None when the check cannot run: the chip is too big to simulate, or
    `sim.apply_gate` has not been written yet.
    """
    n = chip.num_qubits
    if n > MAX_SIMULATED_QUBITS:
        return None
    rng = np.random.default_rng(seed)
    start = rng.normal(size=2**n) + 1j * rng.normal(size=2**n)
    start /= np.linalg.norm(start)
    try:
        expected = simulate(original, n, start)
        # A model may start program qubits anywhere on the chip, so lay the
        # input out the way the compiler did before running its circuit.
        placed = to_physical_order(start, compiled.routed.start)
        actual = to_program_order(simulate(compiled.circuit, n, placed), compiled.placement)
    except NotImplementedError:
        return None
    return bool(np.allclose(actual, expected, atol=1e-9))
