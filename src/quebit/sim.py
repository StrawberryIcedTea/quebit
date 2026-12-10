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
    (see gates.py). Qubits not listed must be left untouched.

    Must not modify `state` in place.

    TODO(you): implement. Two standard approaches, pick either:
      1. Index arithmetic: for every assignment of the untouched qubits, gather
         the 2**k amplitudes that differ only on `qubits`, multiply that small
         vector by `gate`, and scatter the result back.
      2. Tensor view: reshape the state to shape (2,)*n, contract `gate`
         (reshaped to (2,)*2k) against the right axes with np.tensordot or
         np.einsum, then restore the axis order. Watch out: after reshape,
         axis 0 is the MOST significant qubit.
    Do not build the full 2**n x 2**n matrix with np.kron; it works, but it is
    exponentially wasteful and hides how the gate actually acts.
    """
    raise NotImplementedError


def probabilities(state: np.ndarray) -> np.ndarray:
    """Probability of each basis state on measuring every qubit (Born rule).

    TODO(you): implement. One line.
    """
    raise NotImplementedError


def sample(state: np.ndarray, shots: int, rng: np.random.Generator | None = None) -> Counter:
    """Measure all qubits `shots` times. Returns counts keyed by bitstring.

    Bitstrings are written with qubit 0 on the RIGHT, matching the index bits.
    """
    rng = rng or np.random.default_rng()
    n = int(np.log2(len(state)))
    outcomes = rng.choice(len(state), size=shots, p=probabilities(state))
    return Counter(format(int(i), f"0{n}b") for i in outcomes)
