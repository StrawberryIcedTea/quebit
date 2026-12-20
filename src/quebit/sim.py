"""State-vector simulator.

An n-qubit state is a 1-D complex numpy array of length 2**n. Entry `i` is the
amplitude of the basis state whose bits are the binary digits of `i`, with
qubit 0 as the LEAST significant bit (Qiskit's convention). Example with n=3:
index 5 = 0b101 means qubit 0 = 1, qubit 1 = 0, qubit 2 = 1.
"""

from collections import Counter
from collections.abc import Sequence

import numpy as np


def zero_state(n: int) -> np.ndarray:
    """The state |00...0> on n qubits."""
    state = np.zeros(2**n, dtype=complex)
    state[0] = 1
    return state


def apply_gate(state: np.ndarray, gate: np.ndarray, qubits: Sequence[int]) -> np.ndarray:
    """Apply a k-qubit gate to the given qubits and return the new state.

    `gate` is a 2**k x 2**k unitary. `qubits` lists the k distinct qubits it
    acts on; qubits[0] is the least significant bit of the gate's own index
    (see gates.py). Qubits not listed are left untouched, and `state` itself
    is not modified.

    How it works. A state of n qubits is 2**n numbers in a row, but it can
    also be seen as an n-dimensional block with 2 entries along each side,
    one side per qubit. A gate on k qubits then only mixes the entries along
    those k sides, and does the same thing for every setting of the others.
    numpy does that in one call, without ever building a 2**n x 2**n matrix.

    The one thing to watch: after `reshape`, side 0 is the MOST significant
    bit of the index, which is qubit n-1. So qubit q is side n-1-q.
    """
    n = int(np.log2(len(state)))
    k = len(qubits)
    block = state.reshape((2,) * n)
    # The gate as a block with 2k sides: k for what comes out, then k for what goes in.
    # Within each group side 0 is the gate's most significant bit, which is qubits[-1].
    gate_block = np.asarray(gate).reshape((2,) * (2 * k))
    sides = [n - 1 - q for q in reversed(qubits)]  # the state's side for qubits[-1], ..., qubits[0]
    # Multiply the gate's "in" sides against those sides of the state and add up.
    mixed = np.tensordot(gate_block, block, axes=(list(range(k, 2 * k)), sides))
    # tensordot puts the gate's "out" sides first. Move each back to where its qubit lives.
    return np.moveaxis(mixed, list(range(k)), sides).reshape(-1)


def probabilities(state: np.ndarray) -> np.ndarray:
    """Probability of each basis state on measuring every qubit (Born rule):
    the squared size of its amplitude."""
    return np.abs(state) ** 2


def sample(state: np.ndarray, shots: int, rng: np.random.Generator | None = None) -> Counter:
    """Measure all qubits `shots` times. Returns counts keyed by bitstring.

    Bitstrings are written with qubit 0 on the RIGHT, matching the index bits.
    """
    rng = rng or np.random.default_rng()
    n = int(np.log2(len(state)))
    outcomes = rng.choice(len(state), size=shots, p=probabilities(state))
    return Counter(format(int(i), f"0{n}b") for i in outcomes)
