"""Tests for the pieces around the compiler: parser, depth, benchmark suite, web worker."""

import pytest

from quebit.bench import run_case, suite
from quebit.circuit import Gate, depth, parse
from quebit.web.worker import compile_request


def test_parse_reads_gates_comments_and_qasm_style():
    text = "# comment\nh 0\ncx 0, 1  // trailing\n\ncz q[2], q[0];\n"
    assert parse(text) == [Gate("h", (0,)), Gate("cx", (0, 1)), Gate("cz", (2, 0))]


@pytest.mark.parametrize(
    "text, message",
    [("foo 1", "unknown gate"), ("cx 0", "takes 2"), ("cx 1, 1", "different qubits"), ("h x", "could not read")],
)
def test_parse_reports_the_line(text, message):
    with pytest.raises(ValueError, match=f"line 2: .*{message}"):
        parse("h 0\n" + text)


def test_depth_runs_independent_gates_in_parallel():
    circuit = [Gate("cx", (0, 1)), Gate("cx", (2, 3)), Gate("h", (0,)), Gate("cx", (1, 2))]
    assert depth(circuit) == 2
    assert depth(circuit, two_qubit_only=True) == 2
    assert depth([Gate("h", (0,)), Gate("h", (0,))], two_qubit_only=True) == 0


def test_every_benchmark_case_compiles_to_a_legal_circuit():
    cases = suite()
    assert len(cases) == 66 and len({case.id for case in cases}) == 66
    for case in cases:
        result = run_case(case)
        assert result["legal"], case.id
        assert result["verified"] is not False, case.id


def test_worker_trace_matches_the_routed_stage():
    out = compile_request({"text": "cx 0, 1\ncx 1, 2\ncx 0, 2", "chip": {"shape": "line", "n": 3}})
    steps = out["trace"]["steps"]
    assert [s["inserted"] for s in steps] == [False, False, True, False]
    assert steps[2]["serves"] == "cx 0, 2"
    assert steps[-1]["placement"] == out["summary"]["placement"] == [1, 0, 2]
    assert out["summary"]["swaps_added"] == 1


def test_worker_rejects_a_circuit_too_big_for_the_chip():
    with pytest.raises(ValueError, match="only has qubits 0 to 2"):
        compile_request({"text": "cx 0, 5", "chip": {"shape": "line", "n": 3}})


# --- models -----------------------------------------------------------------


def test_naive_model_is_registered_and_matches_the_pipeline():
    from quebit import models
    from quebit.compiler import Chip, compile_circuit

    circuit = [Gate("cx", (0, 2)), Gate("h", (1,)), Gate("cx", (2, 0))]
    chip = Chip.line(3)
    assert models.DEFAULT_MODEL in models.MODELS
    assert models.get("naive").compile(circuit, chip).circuit == compile_circuit(circuit, chip).circuit
    with pytest.raises(ValueError, match="unknown model 'nope'"):
        models.get("nope")


def test_model_keys_must_be_unique():
    from quebit import models

    with pytest.raises(ValueError, match="both called 'naive'"):
        models.model("naive", "Again", "")(lambda circuit, chip: None)


def test_runs_are_tagged_with_their_model(tmp_path):
    import json

    from quebit.bench import load_runs, record

    # A run saved before models existed has no "model" field: it was the naive pipeline.
    (tmp_path / "runs.json").write_text(json.dumps([{"id": "old", "label": "v0"}]))
    run = record("v1", data_dir=tmp_path, model="naive")
    assert run["model"] == "naive" and run["model_name"] == "Naive router"
    assert set(run["git"]) == {"commit", "uncommitted"}
    assert [r["model"] for r in load_runs(tmp_path)] == ["naive", "naive"]


def test_worker_reports_the_model_and_where_the_router_ran():
    out = compile_request({"text": "cx 0, 2", "chip": {"shape": "line", "n": 3}, "model": "naive"})
    assert out["model"] == {"key": "naive", "name": "Naive router"}
    assert out["stages"][out["routed_stage"]]["name"] == "Routed"
    assert [s["space"] for s in out["stages"]] == ["program", "program", "physical", "physical", "physical"]
    assert out["trace"]["start"] == [0, 1, 2]
    with pytest.raises(ValueError, match="unknown model"):
        compile_request({"text": "cx 0, 1", "chip": {"shape": "line", "n": 3}, "model": "nope"})


# --- chunk router -----------------------------------------------------------


def test_chunk_router_output_fits_the_chip_and_keeps_every_gate():
    from quebit.bench import random_circuit
    from quebit.chunk_router import route_chunked
    from quebit.compiler import Chip
    from quebit.verify import legal

    for chip in (Chip.line(7), Chip.grid(2, 4), Chip.ring(6), Chip.star(6), Chip.heavy_hex(2, 7)):
        circuit = random_circuit(chip.num_qubits, 80, seed=3)
        routed = route_chunked(circuit, chip)
        assert legal(routed.circuit, chip)
        kept = [gate for gate, added in zip(routed.circuit, routed.inserted) if not added]
        assert sorted(gate.name for gate in kept) == sorted(gate.name for gate in circuit)
        assert sorted(routed.placement) == list(range(chip.num_qubits))
        assert len(routed.serves) == len(routed.circuit)


def test_chunk_router_adds_nothing_when_nothing_is_blocked():
    from quebit.bench import ghz_chain
    from quebit.chunk_router import route_chunked
    from quebit.compiler import Chip

    routed = route_chunked(ghz_chain(8), Chip.line(8))
    assert routed.circuit == ghz_chain(8) and not any(routed.inserted)


def test_chunk_model_is_correct_on_small_circuits():
    """Simulates the circuit before and after compiling, from a random starting state."""
    from quebit import models
    from quebit.bench import random_circuit
    from quebit.compiler import Chip
    from quebit.verify import equivalent

    for seed in range(5):
        for chip in (Chip.line(6), Chip.grid(2, 3), Chip.star(5)):
            circuit = random_circuit(chip.num_qubits, 40, seed)
            result = equivalent(circuit, models.get("chunk").compile(circuit, chip), chip)
            if result is None:
                pytest.skip("sim.apply_gate is not written yet")
            assert result is True


def test_worker_traces_the_chunk_model():
    out = compile_request({"text": "cx 0, 3\ncx 1, 2\ncx 0, 2", "chip": {"shape": "line", "n": 4}, "model": "chunk"})
    assert out["summary"]["legal"]
    assert out["stages"][out["routed_stage"]]["name"] == "Routed in chunks"
    swaps = [s for s in out["trace"]["steps"] if s["inserted"]]
    assert swaps and "in the chunk" in swaps[0]["serves"]
    assert out["trace"]["steps"][-1]["placement"] == out["summary"]["placement"]


def test_adaptive_model_is_never_worse_than_naive_or_the_fixed_chunk():
    from quebit import models
    from quebit.bench import all_pairs, bernstein_vazirani, random_circuit
    from quebit.circuit import two_qubit_count
    from quebit.compiler import Chip
    from quebit.verify import legal

    for circuit, chip in [(all_pairs(8), Chip.grid(2, 4)), (bernstein_vazirani(8), Chip.line(8)), (random_circuit(8, 60, 1), Chip.heavy_hex(2, 7))]:
        count = {key: two_qubit_count(models.get(key).compile(circuit, chip).circuit) for key in ("naive", "chunk", "adaptive")}
        assert count["adaptive"] <= min(count["naive"], count["chunk"])
        assert legal(models.get("adaptive").compile(circuit, chip).circuit, chip)


def test_chunk_router_can_be_stepped_and_copied():
    from quebit.bench import random_circuit
    from quebit.chunk_router import ChunkRouter, route_chunked
    from quebit.compiler import Chip

    chip = Chip.grid(2, 4)
    circuit = random_circuit(8, 80, seed=4)
    whole = route_chunked(circuit, chip, chunk_size=10)

    router = ChunkRouter(circuit, chip)
    for _ in range(5):
        router.step(10)
    twin = router.copy()
    while twin.step(3):  # the copy goes its own way with another chunk size...
        pass
    while router.step(10):  # ...without disturbing the original
        pass
    assert router.result().circuit == whole.circuit
    assert router.swaps == sum(whole.inserted)
    assert twin.result().circuit != whole.circuit


# --- per-qubit router -------------------------------------------------------


def test_two_qubit_layers_follow_shared_qubits_not_written_order():
    from quebit.qubit_router import two_qubit_layers

    circuit = parse("cx 0, 1\ncx 2, 3\nh 4\ncx 1, 2\ncx 0, 3\ncx 4, 5")
    assert two_qubit_layers(circuit) == {0: 0, 1: 0, 3: 1, 4: 1, 5: 0}


@pytest.mark.parametrize("settings", [{}, {"layers": 3}, {"gates_per_qubit": None, "layers": 2}])
def test_per_qubit_router_output_fits_the_chip_and_keeps_every_gate(settings):
    from quebit.bench import random_circuit
    from quebit.compiler import Chip
    from quebit.qubit_router import route_per_qubit
    from quebit.verify import legal

    for chip in (Chip.line(7), Chip.grid(2, 4), Chip.star(6), Chip.heavy_hex(2, 7)):
        circuit = random_circuit(chip.num_qubits, 80, seed=5)
        routed = route_per_qubit(circuit, chip, **settings)
        assert legal(routed.circuit, chip)
        kept = [gate for gate, added in zip(routed.circuit, routed.inserted) if not added]
        assert sorted(gate.name for gate in kept) == sorted(gate.name for gate in circuit)
        assert len(routed.serves) == len(routed.circuit)


def test_per_qubit_model_is_correct_on_small_circuits():
    """Simulates the circuit before and after compiling, from a random starting state."""
    from quebit import models
    from quebit.bench import random_circuit
    from quebit.compiler import Chip
    from quebit.verify import equivalent

    for seed in range(5):
        for chip in (Chip.line(6), Chip.grid(2, 3), Chip.star(5)):
            circuit = random_circuit(chip.num_qubits, 40, seed)
            result = equivalent(circuit, models.get("perqubit").compile(circuit, chip), chip)
            if result is None:
                pytest.skip("sim.apply_gate is not written yet")
            assert result is True


# --- placement --------------------------------------------------------------


def test_exchange_never_raises_the_cost_and_keeps_a_valid_placement():
    from quebit.bench import random_circuit
    from quebit.compiler import Chip
    from quebit.placement import cost, improve_by_exchange, pair_weights

    chip = Chip.grid(3, 4)
    circuit = random_circuit(12, 80, seed=2)
    weights = pair_weights(circuit)
    start = list(range(12))
    better = improve_by_exchange(weights, chip, start)
    assert sorted(better) == start
    assert cost(weights, chip, better) <= cost(weights, chip, start)


def test_round_trip_finds_the_layout_a_chain_needs():
    from quebit import models
    from quebit.bench import ghz_chain
    from quebit.circuit import two_qubit_count
    from quebit.compiler import Chip
    from quebit.verify import legal

    chip = Chip.grid(4, 4)  # a 16-qubit chain can snake through the grid with no SWAPs at all
    compiled = models.get("roundtrip").compile(ghz_chain(16), chip)
    assert legal(compiled.circuit, chip)
    assert two_qubit_count(compiled.circuit) == 15
    assert sorted(compiled.routed.start) == list(range(16)) and compiled.routed.start != list(range(16))


def test_round_trip_model_is_correct_on_small_circuits():
    """Simulates the circuit before and after compiling, from a random starting state."""
    from quebit import models
    from quebit.bench import random_circuit
    from quebit.compiler import Chip
    from quebit.verify import equivalent

    for seed in range(5):
        for chip in (Chip.line(6), Chip.grid(2, 3), Chip.star(5)):
            circuit = random_circuit(chip.num_qubits, 40, seed)
            result = equivalent(circuit, models.get("roundtrip").compile(circuit, chip), chip)
            if result is None:
                pytest.skip("sim.apply_gate is not written yet")
            assert result is True


def test_worker_shows_the_starting_placement_of_the_round_trip_model():
    out = compile_request({"text": "cx 0, 3\ncx 0, 3\ncx 1, 2\ncx 0, 2\ncx 3, 1", "chip": {"shape": "line", "n": 4}, "model": "roundtrip"})
    assert out["summary"]["legal"]
    assert sorted(out["trace"]["start"]) == [0, 1, 2, 3]
    assert out["trace"]["steps"][-1]["placement"] == out["summary"]["placement"]


def _unitary(circuit, n):
    """The matrix of a small circuit, built without the simulator."""
    import numpy as np

    from quebit.circuit import MATRICES

    total = np.eye(2**n, dtype=complex)
    for gate in circuit:
        matrix = MATRICES[gate.name]
        full = np.zeros((2**n, 2**n), dtype=complex)
        for column in range(2**n):
            small = sum(((column >> q) & 1) << i for i, q in enumerate(gate.qubits))
            for r in range(len(matrix)):
                row = column
                for i, q in enumerate(gate.qubits):
                    row = (row & ~(1 << q)) | (((r >> i) & 1) << q)
                full[row, column] += matrix[r, small]
        total = full @ total
    return total


@pytest.mark.parametrize(
    "text",
    ["cx 0, 1\nswap 0, 1", "cx 1, 0\nswap 0, 1", "swap 0, 1\ncx 0, 1", "cz 0, 1\nswap 1, 0", "swap 0, 1\ncz 0, 1"],
)
def test_a_gate_and_the_swap_beside_it_merge_into_two_gates(text):
    import numpy as np

    from quebit.circuit import two_qubit_count
    from quebit.compiler import merge_swaps

    circuit = parse(text)
    merged = merge_swaps(circuit)
    assert two_qubit_count(merged) == 2
    assert np.allclose(_unitary(merged, 2), _unitary(circuit, 2))


def test_single_qubit_gates_between_a_gate_and_its_swap_do_not_stop_the_merge():
    import numpy as np

    from quebit.circuit import two_qubit_count
    from quebit.compiler import merge_swaps

    circuit = parse("cx 0, 1\nt 0\nh 1\ns 0\nswap 0, 1")
    merged = merge_swaps(circuit)
    assert two_qubit_count(merged) == 2
    assert np.allclose(_unitary(merged, 2), _unitary(circuit, 2))
    # A two-qubit gate in between does stop it: the SWAP is then written as three CX.
    assert two_qubit_count(merge_swaps(parse("cx 0, 1\ncx 1, 2\nswap 0, 1"))) == 5


def test_merging_never_changes_what_a_circuit_does():
    import random

    import numpy as np

    from quebit.compiler import cancel, expand_swaps, merge_swaps
    from quebit.circuit import two_qubit_count

    rng = random.Random(7)
    for _ in range(300):
        n = rng.choice([2, 3, 4])
        circuit = []
        for _ in range(rng.randint(1, 14)):
            if rng.random() < 0.4:
                circuit.append(Gate(rng.choice("hxyzst"), (rng.randrange(n),)))
            else:
                circuit.append(Gate(rng.choice(["cx", "cz", "swap", "swap"]), tuple(rng.sample(range(n), 2))))
        merged = cancel(merge_swaps(circuit))
        assert all(gate.name != "swap" for gate in merged)
        assert two_qubit_count(merged) <= two_qubit_count(expand_swaps(circuit))
        assert np.allclose(_unitary(merged, n), _unitary(circuit, n))


def test_swap_merging_model_fits_the_chip_and_is_exactly_right_on_small_circuits():
    """Checked against the full matrix, so it does not need the simulator."""
    import numpy as np

    from quebit import models
    from quebit.bench import random_circuit
    from quebit.compiler import Chip

    for seed in range(4):
        for chip in (Chip.line(5), Chip.grid(2, 3), Chip.star(5)):
            n = chip.num_qubits
            circuit = random_circuit(n, 40, seed)
            compiled = models.get("swapmerge").compile(circuit, chip)
            assert all(len(g.qubits) == 1 or chip.connected(*g.qubits) for g in compiled.circuit)
            # Undo the placement with SWAPs (free here: no chip in a matrix) and compare.
            start, end = compiled.routed.start, compiled.placement

            def sort_wires(now: list[int]) -> list[Gate]:
                """SWAPs that bring program qubit q from wire now[q] to wire q."""
                now, swaps = list(now), []
                for q in range(n):
                    if now[q] != q:
                        other = now.index(q)
                        swaps.append(Gate("swap", (now[q], q)))
                        now[other], now[q] = now[q], q
                return swaps

            # program wires -> starting wires, the compiled circuit, ending wires -> program wires
            framed = [Gate(g.name, g.qubits) for g in reversed(sort_wires(start))] + compiled.circuit + sort_wires(end)
            assert np.allclose(_unitary(framed, n), _unitary(circuit, n))


def test_worker_shows_the_merged_stage_of_the_swap_merging_model():
    out = compile_request({"text": "cz 0, 1\ncz 0, 2\ncz 0, 3\ncz 1, 2", "chip": {"shape": "line", "n": 4}, "model": "swapmerge"})
    assert out["summary"]["legal"]
    assert [stage["name"] for stage in out["stages"]][3] == "SWAPs merged"
    assert out["routed_stage"] == 2


def _on_program_wires(compiled, n):
    """The compiled circuit with SWAPs added before and after (free here: a matrix has no chip)
    so that program qubit q sits on wire q at both ends, ready to compare with the original."""

    def sort_wires(now: list[int]) -> list[Gate]:
        now, swaps = list(now), []
        for q in range(n):
            if now[q] != q:
                other = now.index(q)
                swaps.append(Gate("swap", (now[q], q)))
                now[other], now[q] = now[q], q
        return swaps

    return sort_wires(compiled.routed.start)[::-1] + compiled.circuit + sort_wires(compiled.placement)


def test_gates_the_router_calls_commuting_really_commute():
    import itertools

    import numpy as np

    from quebit.qubit_router import commuting_kind

    singles = [Gate(name, (q,)) for name in "hxyzst" for q in range(3)]
    doubles = [Gate(name, pair) for name in ("cx", "cz", "swap") for pair in itertools.permutations(range(3), 2)]
    claimed = 0
    for first, second in itertools.product(singles + doubles, repeat=2):
        shared = set(first.qubits) & set(second.qubits)
        kinds = [(commuting_kind(first, q), commuting_kind(second, q)) for q in shared]
        if shared and all(a is not None and a == b for a, b in kinds):
            claimed += 1
            assert np.allclose(_unitary([first, second], 3), _unitary([second, first], 3)), (first, second)
    assert claimed > 100


def test_running_commuting_gates_out_of_order_never_changes_what_a_circuit_does():
    import random
    from types import SimpleNamespace

    import numpy as np

    from quebit.compiler import Chip
    from quebit.qubit_router import route_per_qubit

    rng = random.Random(11)
    reordered = 0
    for trial in range(150):
        chip = rng.choice([Chip.line(5), Chip.grid(2, 3), Chip.star(5), Chip.ring(6)])
        n = chip.num_qubits
        circuit = []
        for _ in range(rng.randint(5, 30)):
            if rng.random() < 0.3:
                circuit.append(Gate(rng.choice("hxyzst"), (rng.randrange(n),)))
            else:
                circuit.append(Gate(rng.choice(["cx", "cz"]), tuple(rng.sample(range(n), 2))))
        placement = list(range(n))
        rng.shuffle(placement)
        routed = route_per_qubit(circuit, chip, placement, gates_per_qubit=1, later_weight=0.25, commute=True, focus=rng.choice([None, 1, 2]))
        assert all(len(g.qubits) == 1 or chip.connected(*g.qubits) for g in routed.circuit)
        kept = [serves for serves, added in zip(routed.serves, routed.inserted) if not added]
        assert sorted(kept) == sorted(str(g) for g in circuit)
        reordered += kept != [str(g) for g in circuit]
        compiled = SimpleNamespace(circuit=routed.circuit, routed=routed, placement=routed.placement)
        assert np.allclose(_unitary(_on_program_wires(compiled, n), n), _unitary(circuit, n))
    assert reordered > 50  # the freedom is really being used


def test_commuting_model_fits_the_chip_and_is_exactly_right_on_small_circuits():
    import numpy as np

    from quebit import models
    from quebit.bench import all_pairs, bernstein_vazirani, ghz_fanout, random_circuit
    from quebit.compiler import Chip

    for chip in (Chip.line(5), Chip.grid(2, 3), Chip.star(5)):
        n = chip.num_qubits
        for circuit in [random_circuit(n, 40, seed) for seed in range(3)] + [all_pairs(n), bernstein_vazirani(n), ghz_fanout(n)]:
            compiled = models.get("commute").compile(circuit, chip)
            assert all(len(g.qubits) == 1 or chip.connected(*g.qubits) for g in compiled.circuit)
            assert np.allclose(_unitary(_on_program_wires(compiled, n), n), _unitary(circuit, n))


def test_worker_traces_the_commuting_model():
    out = compile_request({"text": "cz 0, 3\ncz 0, 1\ncz 0, 2\ncz 1, 3", "chip": {"shape": "line", "n": 4}, "model": "commute"})
    assert out["summary"]["legal"]
    assert out["trace"]["steps"][-1]["placement"] == out["summary"]["placement"]


def test_random_ties_give_different_routings_and_the_same_one_for_the_same_seed():
    import random

    from quebit.bench import CHIPS, random_circuit
    from quebit.qubit_router import route_per_qubit

    chip, circuit = CHIPS[16, "grid"](), random_circuit(16, seed=3)

    def routed(seed):
        return route_per_qubit(circuit, chip, gates_per_qubit=1, later_weight=0.25, rng=random.Random(seed)).circuit

    assert routed(1) == routed(1)
    assert len({str(routed(seed)) for seed in range(6)}) > 1


def test_best_of_tries_model_repeats_itself_and_is_exactly_right_on_small_circuits():
    import numpy as np

    from quebit import models
    from quebit.bench import all_pairs, random_circuit
    from quebit.circuit import two_qubit_count
    from quebit.compiler import Chip

    for chip in (Chip.line(5), Chip.grid(2, 3), Chip.star(5)):
        n = chip.num_qubits
        for circuit in [random_circuit(n, 40, seed) for seed in range(3)] + [all_pairs(n)]:
            compiled = models.get("tries").compile(circuit, chip)
            assert compiled.circuit == models.get("tries").compile(circuit, chip).circuit  # fixed seeds
            assert all(len(g.qubits) == 1 or chip.connected(*g.qubits) for g in compiled.circuit)
            assert np.allclose(_unitary(_on_program_wires(compiled, n), n), _unitary(circuit, n))


def test_worker_traces_the_best_of_tries_model():
    out = compile_request({"text": "cz 0, 3\ncz 0, 1\ncz 0, 2\ncz 1, 3", "chip": {"shape": "line", "n": 4}, "model": "tries"})
    assert out["summary"]["legal"]
    assert out["trace"]["steps"][-1]["placement"] == out["summary"]["placement"]


def test_mixed_starts_model_is_exactly_right_and_never_worse_than_best_of_tries():
    import numpy as np

    from quebit import models
    from quebit.bench import all_pairs, bernstein_vazirani, random_circuit
    from quebit.circuit import two_qubit_count
    from quebit.compiler import Chip

    for chip in (Chip.line(5), Chip.grid(2, 3)):
        n = chip.num_qubits
        for circuit in [random_circuit(n, 40, seed) for seed in range(2)] + [all_pairs(n), bernstein_vazirani(n)]:
            compiled = models.get("mixed").compile(circuit, chip)
            assert all(len(g.qubits) == 1 or chip.connected(*g.qubits) for g in compiled.circuit)
            assert np.allclose(_unitary(_on_program_wires(compiled, n), n), _unitary(circuit, n))
            # It contains every try the best-of-8 model makes.
            assert two_qubit_count(compiled.circuit) <= two_qubit_count(models.get("tries").compile(circuit, chip).circuit)


def test_mixed_starts_gives_small_chips_more_rounds():
    from quebit.bench import CHIPS
    from quebit.models import mixed_rounds

    assert [mixed_rounds(CHIPS[key]()) for key in [(8, "grid"), (16, "heavyhex"), (32, "line"), (64, "heavyhex")]] == [8, 4, 2, 1]


def test_depth_weight_makes_a_random_circuit_shallower():
    from quebit.bench import CHIPS, random_circuit
    from quebit.circuit import depth
    from quebit.compiler import cancel, merge_swaps
    from quebit.qubit_router import route_per_qubit

    chip = CHIPS[32, "grid"]()
    plain = aware = 0
    for seed in range(4):
        circuit = random_circuit(32, seed=seed)
        for weight in (0.0, 0.01):
            routed = route_per_qubit(circuit, chip, gates_per_qubit=1, later_weight=0.25, commute=True, focus=1, depth_weight=weight, depth_cap=30)
            assert all(len(g.qubits) == 1 or chip.connected(*g.qubits) for g in routed.circuit)
            layers = depth(cancel(merge_swaps(routed.circuit)), two_qubit_only=True)
            plain, aware = (plain + layers, aware) if weight == 0 else (plain, aware + layers)
    assert aware < plain


def test_depth_aware_model_is_exactly_right_on_small_circuits():
    import numpy as np

    from quebit import models
    from quebit.bench import all_pairs, random_circuit
    from quebit.compiler import Chip

    for chip in (Chip.line(5), Chip.grid(2, 3)):
        n = chip.num_qubits
        for circuit in [random_circuit(n, 40, seed) for seed in range(2)] + [all_pairs(n)]:
            compiled = models.get("shallow").compile(circuit, chip)
            assert all(len(g.qubits) == 1 or chip.connected(*g.qubits) for g in compiled.circuit)
            assert np.allclose(_unitary(_on_program_wires(compiled, n), n), _unitary(circuit, n))


def test_bridging_never_changes_what_a_circuit_does():
    import random
    from types import SimpleNamespace

    import numpy as np

    from quebit.compiler import Chip, cancel, merge_swaps
    from quebit.qubit_router import route_per_qubit

    rng = random.Random(5)
    bridged = 0
    for _ in range(120):
        chip = rng.choice([Chip.line(5), Chip.grid(2, 3), Chip.ring(6)])
        n = chip.num_qubits
        circuit = []
        for _ in range(rng.randint(5, 30)):
            if rng.random() < 0.3:
                circuit.append(Gate(rng.choice("hxyzst"), (rng.randrange(n),)))
            else:
                circuit.append(Gate(rng.choice(["cx", "cz"]), tuple(rng.sample(range(n), 2))))
        placement = list(range(n))
        rng.shuffle(placement)
        routed = route_per_qubit(circuit, chip, placement, gates_per_qubit=1, later_weight=0.25, merge_bonus=0.5, commute=True, focus=1, bridge=-1.0)
        assert all(len(g.qubits) == 1 or chip.connected(*g.qubits) for g in routed.circuit)
        bridged += any("bridged" in why for why in routed.serves)
        compiled = SimpleNamespace(circuit=cancel(merge_swaps(routed.circuit)), routed=routed, placement=routed.placement)
        assert np.allclose(_unitary(_on_program_wires(compiled, n), n), _unitary(circuit, n))
    assert bridged > 30  # bridges were really used


def test_held_out_circuits_are_the_suite_scrambled_plus_new_random_ones():
    from quebit.bench import held_out, held_out_part, suite
    from quebit.circuit import two_qubit_count

    cases, originals = held_out(), suite()
    assert len({case.id for case in cases}) == len(cases) == 121
    assert [case.id for case in held_out()] == [case.id for case in cases]  # the same circuits every time
    assert held_out()[40].circuit == cases[40].circuit
    for original, case in zip(originals, cases):  # same gates, different qubit numbers
        assert held_out_part(case.id) == "scrambled"
        assert [g.name for g in case.circuit] == [g.name for g in original.circuit]
        assert two_qubit_count(case.circuit) == two_qubit_count(original.circuit)
    assert any(case.circuit != original.circuit for original, case in zip(originals, cases))
    assert all(held_out_part(case.id) == "new_random" for case in cases[len(originals) :])
    assert not {case.id for case in cases} & {case.id for case in originals}


def test_held_out_results_keep_one_entry_per_model(tmp_path):
    from quebit.bench import held_out, load_held_out, record_held_out

    small = [i for i, case in enumerate(held_out()) if case.qubits == 8]  # the quick ones
    first = record_held_out("naive", tmp_path, only=small)
    record_held_out("naive", tmp_path, only=small)
    data = load_held_out(tmp_path)
    assert list(data["models"]) == ["naive"]
    assert first["all_legal"] and len(first["cases"]) == len(small) == 22
    assert first["verified"] == {"passed": 22, "failed": 0, "not_checked": 0}  # 8 qubits is small enough to simulate
    totals = first["totals"]
    assert totals["all"]["two_qubit_out"] == totals["scrambled"]["two_qubit_out"] + totals["new_random"]["two_qubit_out"]
    assert totals["scrambled"]["two_qubit_out"] > 0 and totals["new_random"]["two_qubit_out"] > 0


def test_the_suite_can_describe_itself_for_the_interface():
    from quebit.bench import CHIP_SPECS, CHIPS, describe_case, describe_suites
    from quebit.web.worker import build_chip

    listing = describe_suites()
    assert [sum(c["part"] == part for c in listing["cases"]) for part in ("suite", "scrambled", "new_random")] == [66, 66, 55]
    assert len(listing["families"]) == 6 and all(f["description"] for f in listing["families"])
    for key, make in CHIPS.items():  # the chip the interface draws is the chip the benchmark uses
        assert sorted(build_chip(CHIP_SPECS[key])[0].connections) == sorted(make().connections)

    chain = describe_case("ghz-chain-16-line")
    assert chain["two_qubit_in"] == len(chain["pairs"]) == 15 and all(p["distance"] == 1 for p in chain["pairs"])
    assert parse(chain["text"]) == [Gate(g["name"], tuple(g["qubits"])) for g in chain["gate_list"]]
    scrambled = describe_case("ghz-chain-16-line-scrambled")
    assert len(scrambled["pairs"]) == 15 and any(p["distance"] > 1 for p in scrambled["pairs"])
    with pytest.raises(ValueError):
        describe_case("no-such-circuit")


def test_exact_fit_lays_a_scrambled_chain_out_with_no_swaps():
    import random

    from quebit.bench import CHIPS, ghz_chain
    from quebit.compiler import cancel
    from quebit.placement import exact_fit, greedy, pair_weights
    from quebit.qubit_router import route_per_qubit

    chip = CHIPS[16, "grid"]()
    labels = list(range(16))
    random.Random(4).shuffle(labels)
    circuit = cancel([Gate(g.name, tuple(labels[q] for q in g.qubits)) for g in ghz_chain(16)])
    weights = pair_weights(circuit)

    fit = exact_fit(weights, chip)
    assert fit is not None and sorted(fit) == list(range(16))
    assert all(chip.connected(fit[a], fit[b]) for a in weights for b in weights[a])
    assert sum(route_per_qubit(circuit, chip, fit, gates_per_qubit=1, later_weight=0.25).inserted) == 0
    assert sorted(greedy(weights, chip)) == list(range(16))
    # A hub with 15 partners cannot fit anywhere on a grid, where no qubit has more than 4 neighbours.
    assert exact_fit({0: {q: 1.0 for q in range(1, 16)}, **{q: {0: 1.0} for q in range(1, 16)}}, chip) is None


def test_fitted_model_is_exactly_right_and_never_worse_than_mixed_starts():
    from quebit import models
    from quebit.bench import ghz_chain, random_circuit
    from quebit.circuit import two_qubit_count
    from quebit.compiler import Chip
    from quebit.verify import equivalent

    for chip in (Chip.line(6), Chip.grid(2, 3)):
        n = chip.num_qubits
        for circuit in [random_circuit(n, 40, seed) for seed in range(2)] + [ghz_chain(n)[::-1]]:
            compiled = models.get("fitted").compile(circuit, chip)
            assert equivalent(circuit, compiled, chip) is True
            assert two_qubit_count(compiled.circuit) <= two_qubit_count(models.get("mixed").compile(circuit, chip).circuit)


def test_accuracy_estimate_counts_gate_errors_and_waiting():
    import math

    from quebit.fidelity import DEVICES, expected_errors, gates_per_layer, success

    device = DEVICES["heron"]
    # 10 gates in 10 layers on 2 qubits: both qubits are busy the whole time, so only gates count.
    busy = expected_errors(10, 10, 2, device)
    assert busy["waiting"] == 0 and busy["total"] == pytest.approx(10 * device.two_qubit_error)
    # The same gates spread over 20 layers on 4 qubits: 80 qubit-layers, 20 of them busy.
    spread = expected_errors(10, 20, 4, device)
    assert spread["gates"] == busy["gates"] and spread["waiting"] == pytest.approx(60 * device.idle_error_per_layer)
    assert success(10, 20, 4, device) == pytest.approx(math.exp(-spread["total"]))
    assert success(10, 20, 4, device) < success(10, 10, 2, device) < 1
    assert success(0, 0, 4, device) == 1
    # Fewer gates and less depth are both always better.
    assert success(9, 20, 4, device) > success(10, 20, 4, device) < success(10, 19, 4, device)
    assert gates_per_layer(64, device) == pytest.approx(2 * gates_per_layer(32, device))
    assert all(0 < d.idle_error_per_layer < d.two_qubit_error < 0.05 for d in DEVICES.values())
