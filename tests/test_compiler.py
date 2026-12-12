import numpy as np
import pytest

from quebit.circuit import Gate, simulate, two_qubit_count
from quebit.compiler import Chip, cancel, compile_circuit, expand_swaps, route


def random_circuit(n: int, length: int, rng: np.random.Generator) -> list[Gate]:
    circuit = []
    for _ in range(length):
        if rng.random() < 0.5:
            name = str(rng.choice(["h", "x", "z", "s", "t"]))
            circuit.append(Gate(name, (int(rng.integers(n)),)))
        else:
            a, b = rng.choice(n, size=2, replace=False)
            circuit.append(Gate(str(rng.choice(["cx", "cz"])), (int(a), int(b))))
    return circuit


def to_program_order(state: np.ndarray, placement: list[int]) -> np.ndarray:
    """Re-index a state on physical qubits so bit q is program qubit q again."""
    n = len(placement)
    out = np.empty_like(state)
    for program_index in range(len(state)):
        physical_index = 0
        for q in range(n):
            if program_index >> q & 1:
                physical_index |= 1 << placement[q]
        out[program_index] = state[physical_index]
    return out


@pytest.fixture
def rng() -> np.random.Generator:
    return np.random.default_rng(7)


@pytest.fixture
def needs_simulator():
    """Skip equivalence tests until sim.apply_gate has been written."""
    try:
        simulate([Gate("h", (0,))], 1)
    except NotImplementedError:
        pytest.skip("sim.apply_gate is not implemented yet")


# --- chip -------------------------------------------------------------------


def test_line_chip_connections():
    chip = Chip.line(3)
    assert chip.connected(0, 1) and chip.connected(1, 0) and chip.connected(1, 2)
    assert not chip.connected(0, 2)


def test_shortest_path_on_a_line():
    assert Chip.line(5).shortest_path(4, 1) == [4, 3, 2, 1]


def test_shortest_path_takes_the_short_way_round_a_ring():
    ring = Chip(6, [(0, 1), (1, 2), (2, 3), (3, 4), (4, 5), (5, 0)])
    assert ring.shortest_path(0, 4) == [0, 5, 4]


# --- cancellation -----------------------------------------------------------


def test_cancel_removes_adjacent_pair():
    assert cancel([Gate("h", (0,)), Gate("h", (0,))]) == []


def test_cancel_ignores_gates_on_other_qubits_in_between():
    circuit = [Gate("cx", (0, 1)), Gate("h", (2,)), Gate("cx", (0, 1))]
    assert cancel(circuit) == [Gate("h", (2,))]


def test_cancel_is_blocked_by_a_gate_in_between():
    circuit = [Gate("cx", (0, 1)), Gate("h", (1,)), Gate("cx", (0, 1))]
    assert cancel(circuit) == circuit


def test_cancel_cascades_outwards():
    circuit = [Gate("cx", (0, 1)), Gate("h", (0,)), Gate("h", (0,)), Gate("cx", (0, 1))]
    assert cancel(circuit) == []


def test_cancel_keeps_cx_with_reversed_direction():
    circuit = [Gate("cx", (0, 1)), Gate("cx", (1, 0))]
    assert cancel(circuit) == circuit


def test_cancel_leaves_non_self_inverse_gates():
    circuit = [Gate("t", (0,)), Gate("t", (0,))]
    assert cancel(circuit) == circuit


# --- routing ----------------------------------------------------------------


def test_route_the_conversation_example():
    circuit = [Gate("cx", (0, 1)), Gate("cx", (1, 2)), Gate("cx", (0, 2))]
    routed = route(circuit, Chip.line(3))
    assert routed.circuit == [
        Gate("cx", (0, 1)),
        Gate("cx", (1, 2)),
        Gate("swap", (0, 1)),
        Gate("cx", (1, 2)),
    ]
    assert routed.placement == [1, 0, 2]


def test_route_leaves_an_already_legal_circuit_alone():
    circuit = [Gate("h", (0,)), Gate("cx", (0, 1)), Gate("cx", (2, 1))]
    routed = route(circuit, Chip.line(3))
    assert routed.circuit == circuit
    assert routed.placement == [0, 1, 2]


def test_route_respects_starting_placement():
    # Put program qubits 0 and 2 next to each other from the start: no SWAP.
    routed = route([Gate("cx", (0, 2))], Chip.line(3), placement=[0, 2, 1])
    assert routed.circuit == [Gate("cx", (0, 1))]


@pytest.mark.parametrize("seed", range(5))
def test_routed_gates_all_sit_on_connections(seed):
    rng = np.random.default_rng(seed)
    chip = Chip.line(6)
    routed = compile_circuit(random_circuit(6, 60, rng), chip)
    for gate in routed.circuit:
        if len(gate.qubits) == 2:
            assert chip.connected(*gate.qubits), f"{gate} is not on a connection"
    assert sorted(routed.placement) == list(range(6))


def test_expand_swaps_costs_three_cx():
    out = expand_swaps([Gate("swap", (0, 1))])
    assert [gate.name for gate in out] == ["cx", "cx", "cx"]
    assert two_qubit_count(out) == 3


# --- the compiled circuit must do the same thing as the original ------------


@pytest.mark.parametrize("seed", range(8))
def test_cancel_preserves_behaviour(seed, needs_simulator):
    rng = np.random.default_rng(seed)
    circuit = random_circuit(4, 20, rng)
    circuit = circuit + circuit[::-1]  # guarantees plenty to cancel (s, t survive)
    np.testing.assert_allclose(simulate(cancel(circuit), 4), simulate(circuit, 4), atol=1e-10)


@pytest.mark.parametrize(
    "chip",
    [
        Chip.line(5),
        Chip(5, [(0, 1), (1, 2), (2, 3), (3, 4), (4, 0)]),  # ring
        Chip(5, [(0, 1), (0, 2), (0, 3), (0, 4)]),  # star
    ],
    ids=["line", "ring", "star"],
)
@pytest.mark.parametrize("seed", range(4))
def test_compiled_circuit_matches_original(chip, seed, needs_simulator):
    rng = np.random.default_rng(seed)
    n = chip.num_qubits
    circuit = random_circuit(n, 40, rng)

    start = rng.normal(size=2**n) + 1j * rng.normal(size=2**n)
    start /= np.linalg.norm(start)

    compiled = compile_circuit(circuit, chip)
    expected = simulate(circuit, n, start)
    actual = to_program_order(simulate(compiled.circuit, n, start), compiled.placement)
    np.testing.assert_allclose(actual, expected, atol=1e-10)


def test_heavy_hex_chip_has_bridges_and_at_most_three_neighbours():
    chip = Chip.heavy_hex(2, 7)
    assert chip.num_qubits == 16
    assert chip.connected(0, 7) and chip.connected(7, 9) and chip.connected(4, 8) and chip.connected(8, 13)
    assert not chip.connected(0, 9)
    for rows, width, expected in [(3, 9, 32), (5, 11, 67), (7, 15, 129)]:
        big = Chip.heavy_hex(rows, width)
        assert big.num_qubits == expected == len(big.positions)
        assert max(len(n) for n in big.neighbours.values()) == 3
        assert len(big.shortest_path(0, big.num_qubits - 1)) > 1  # connected
