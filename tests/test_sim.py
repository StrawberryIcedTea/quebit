import numpy as np
import pytest

from quebit import gates as g
from quebit.sim import apply_gate, probabilities, sample, zero_state


def basis(n: int, index: int) -> np.ndarray:
    state = np.zeros(2**n, dtype=complex)
    state[index] = 1
    return state


def random_state(n: int, rng: np.random.Generator) -> np.ndarray:
    v = rng.normal(size=2**n) + 1j * rng.normal(size=2**n)
    return v / np.linalg.norm(v)


def random_unitary(k: int, rng: np.random.Generator) -> np.ndarray:
    m = rng.normal(size=(2**k, 2**k)) + 1j * rng.normal(size=(2**k, 2**k))
    q, _ = np.linalg.qr(m)
    return q


@pytest.fixture
def rng() -> np.random.Generator:
    return np.random.default_rng(1234)


# --- single-qubit gates -----------------------------------------------------


@pytest.mark.parametrize("qubit, expected_index", [(0, 1), (1, 2), (2, 4)])
def test_x_flips_the_right_qubit(qubit, expected_index):
    out = apply_gate(zero_state(3), g.X, [qubit])
    np.testing.assert_allclose(out, basis(3, expected_index), atol=1e-12)


def test_h_makes_equal_superposition():
    out = apply_gate(zero_state(1), g.H, [0])
    np.testing.assert_allclose(out, np.array([1, 1]) / np.sqrt(2), atol=1e-12)


def test_h_on_every_qubit_is_uniform():
    state = zero_state(4)
    for q in range(4):
        state = apply_gate(state, g.H, [q])
    np.testing.assert_allclose(state, np.full(16, 0.25), atol=1e-12)


def test_z_only_changes_phase_of_one():
    state = np.array([0.6, 0.8], dtype=complex)
    np.testing.assert_allclose(apply_gate(state, g.Z, [0]), [0.6, -0.8], atol=1e-12)


def test_input_state_is_not_modified():
    state = zero_state(2)
    apply_gate(state, g.X, [0])
    np.testing.assert_allclose(state, basis(2, 0))


# --- two-qubit gates --------------------------------------------------------


@pytest.mark.parametrize(
    "control, target, start, end",
    [
        (0, 1, 0b00, 0b00),  # control is 0: nothing happens
        (0, 1, 0b01, 0b11),  # control (q0) is 1: flip q1
        (0, 1, 0b10, 0b10),  # only q1 is set, control q0 is 0
        (1, 0, 0b10, 0b11),  # control (q1) is 1: flip q0
        (1, 0, 0b01, 0b01),
        (0, 2, 0b001, 0b101),  # non-adjacent qubits
        (2, 0, 0b110, 0b111),
    ],
)
def test_cx_on_basis_states(control, target, start, end):
    n = 3
    out = apply_gate(basis(n, start), g.CX, [control, target])
    np.testing.assert_allclose(out, basis(n, end), atol=1e-12)


def test_bell_state():
    state = apply_gate(zero_state(2), g.H, [0])
    state = apply_gate(state, g.CX, [0, 1])
    np.testing.assert_allclose(state, np.array([1, 0, 0, 1]) / np.sqrt(2), atol=1e-12)


def test_ghz_state():
    state = apply_gate(zero_state(3), g.H, [0])
    state = apply_gate(state, g.CX, [0, 1])
    state = apply_gate(state, g.CX, [1, 2])
    expected = np.zeros(8, dtype=complex)
    expected[0] = expected[7] = 1 / np.sqrt(2)
    np.testing.assert_allclose(state, expected, atol=1e-12)


def test_swap_exchanges_qubits():
    out = apply_gate(basis(3, 0b001), g.SWAP, [0, 2])
    np.testing.assert_allclose(out, basis(3, 0b100), atol=1e-12)


# --- properties that must hold for any correct implementation ---------------


@pytest.mark.parametrize("qubits", [[0], [3], [0, 1], [1, 0], [0, 3], [3, 1], [2, 0, 3]])
def test_gate_then_inverse_is_identity(qubits, rng):
    state = random_state(4, rng)
    u = random_unitary(len(qubits), rng)
    out = apply_gate(apply_gate(state, u, qubits), u.conj().T, qubits)
    np.testing.assert_allclose(out, state, atol=1e-10)


def test_norm_is_preserved(rng):
    state = random_state(4, rng)
    for qubits in ([2], [1, 3], [3, 0], [0, 2, 1]):
        state = apply_gate(state, random_unitary(len(qubits), rng), qubits)
    assert np.linalg.norm(state) == pytest.approx(1.0)


def test_gates_on_disjoint_qubits_commute(rng):
    state = random_state(4, rng)
    a, b = random_unitary(2, rng), random_unitary(1, rng)
    ab = apply_gate(apply_gate(state, a, [0, 2]), b, [1])
    ba = apply_gate(apply_gate(state, b, [1]), a, [0, 2])
    np.testing.assert_allclose(ab, ba, atol=1e-10)


def test_listing_qubits_in_reverse_equals_swapping_around_the_gate(rng):
    # U on [a, b] must equal SWAP(a, b), then U on [b, a], then SWAP(a, b).
    state = random_state(4, rng)
    u = random_unitary(2, rng)
    direct = apply_gate(state, u, [1, 3])
    via_swap = apply_gate(state, g.SWAP, [1, 3])
    via_swap = apply_gate(via_swap, u, [3, 1])
    via_swap = apply_gate(via_swap, g.SWAP, [1, 3])
    np.testing.assert_allclose(direct, via_swap, atol=1e-10)


def test_two_qubit_gate_matches_explicit_matrix_on_two_qubits(rng):
    # With n=2 and qubits=[0, 1] the gate matrix acts on the state directly.
    state = random_state(2, rng)
    u = random_unitary(2, rng)
    np.testing.assert_allclose(apply_gate(state, u, [0, 1]), u @ state, atol=1e-10)


# --- measurement ------------------------------------------------------------


def test_probabilities_of_bell_state():
    state = np.array([1, 0, 0, 1j]) / np.sqrt(2)
    np.testing.assert_allclose(probabilities(state), [0.5, 0, 0, 0.5], atol=1e-12)


def test_probabilities_are_real_and_sum_to_one(rng):
    p = probabilities(random_state(5, rng))
    assert np.isrealobj(p)
    assert p.sum() == pytest.approx(1.0)


def test_sampling_bell_state_only_gives_correlated_outcomes(rng):
    state = apply_gate(zero_state(2), g.H, [0])
    state = apply_gate(state, g.CX, [0, 1])
    counts = sample(state, shots=2000, rng=rng)
    assert set(counts) == {"00", "11"}
    assert 850 < counts["00"] < 1150
