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
    assert len(cases) == 24 and len({case.id for case in cases}) == 24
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
