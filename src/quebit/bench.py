"""The benchmark suite, and a recorder that keeps one entry per iteration of a model.

Record a run from the terminal:

    uv run quebit-bench --model naive --label "v1: look-ahead router"

Each run is appended to benchmarks/runs.json, tagged with the model it ran. The suite is fixed on purpose:
numbers are only comparable between iterations if the circuits never change.
If you do change the suite, bump SUITE_VERSION.

A second set of circuits, the held-out suite, is never used for tuning. Run a
model on it to see whether a gain on the main suite is real:

    uv run quebit-bench --model mixed --held-out

That keeps one result per model in benchmarks/held_out.json.
"""

import argparse
import json
import random
import subprocess
import sys
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from multiprocessing import Pool
from pathlib import Path

from quebit import models
from quebit.circuit import Circuit, Gate, depth, two_qubit_count
from quebit.compiler import Chip
from quebit.verify import equivalent, legal

SUITE_VERSION = 2  # 2: added 32 and 64 qubit cases and heavy-hex chips (was 24 cases, now 66)
DEFAULT_DATA_DIR = Path("benchmarks")

# --- circuit families -------------------------------------------------------
# Only gates the compiler knows (h, x, cx, cz, ...). Where a real algorithm
# needs a gate we do not have yet, the family keeps the algorithm's pattern of
# which qubits interact, which is all that routing depends on.


def ghz_chain(n: int) -> Circuit:
    """GHZ state built neighbour to neighbour. Needs no routing on a line."""
    return [Gate("h", (0,))] + [Gate("cx", (i, i + 1)) for i in range(n - 1)]


def ghz_fanout(n: int) -> Circuit:
    """GHZ state built from one hub qubit: qubit 0 talks to everyone."""
    return [Gate("h", (0,))] + [Gate("cx", (0, i)) for i in range(1, n)]


def bernstein_vazirani(n: int) -> Circuit:
    """Bernstein-Vazirani with the all-ones secret. The last qubit is the helper."""
    helper = n - 1
    layer = [Gate("h", (q,)) for q in range(n)]
    oracle = [Gate("cx", (q, helper)) for q in range(n - 1)]
    return [Gate("x", (helper,))] + layer + oracle + layer


def all_pairs(n: int) -> Circuit:
    """Every pair of qubits interacts once: the interaction pattern of the QFT."""
    circuit: Circuit = []
    for a in range(n):
        circuit.append(Gate("h", (a,)))
        circuit += [Gate("cz", (a, b)) for b in range(a + 1, n)]
    return circuit


def qaoa_3_regular(n: int) -> Circuit:
    """One QAOA round on a 3-regular graph (a ring plus opposite-corner chords).

    CZ stands in for the ZZ rotation; the qubit pairs are the same.
    """
    edges = [(i, (i + 1) % n) for i in range(n)] + [(i, i + n // 2) for i in range(n // 2)]
    layer = [Gate("h", (q,)) for q in range(n)]
    return layer + [Gate("cz", edge) for edge in edges] + layer


def random_circuit(n: int, length: int | None = None, seed: int = 0) -> Circuit:
    """Half single-qubit gates, half CX/CZ between random pairs. Fixed seed."""
    rng = random.Random(seed)
    circuit: Circuit = []
    for _ in range(length or 6 * n):
        if rng.random() < 0.5:
            circuit.append(Gate(rng.choice(["h", "x", "z", "s", "t"]), (rng.randrange(n),)))
        else:
            circuit.append(Gate(rng.choice(["cx", "cz"]), tuple(rng.sample(range(n), 2))))
    return circuit


FAMILIES = {
    "ghz-chain": ("GHZ, chain", ghz_chain),
    "ghz-fanout": ("GHZ, fan-out", ghz_fanout),
    "bv": ("Bernstein-Vazirani", bernstein_vazirani),
    "all-pairs": ("All pairs (QFT pattern)", all_pairs),
    "qaoa": ("QAOA, 3-regular", qaoa_3_regular),
    "random": ("Random", random_circuit),
}

# (circuit qubits, chip name) -> chip. The heavy-hex chip for 64-qubit circuits
# has 67 qubits: a circuit smaller than its chip is the normal case on real hardware.
CHIPS = {
    (8, "line"): lambda: Chip.line(8),
    (8, "grid"): lambda: Chip.grid(2, 4),
    (16, "line"): lambda: Chip.line(16),
    (16, "grid"): lambda: Chip.grid(4, 4),
    (16, "heavyhex"): lambda: Chip.heavy_hex(2, 7),
    (32, "line"): lambda: Chip.line(32),
    (32, "grid"): lambda: Chip.grid(4, 8),
    (32, "heavyhex"): lambda: Chip.heavy_hex(3, 9),
    (64, "line"): lambda: Chip.line(64),
    (64, "grid"): lambda: Chip.grid(8, 8),
    (64, "heavyhex"): lambda: Chip.heavy_hex(5, 11),
}


# The same chips as the interface describes them, so it can draw one.
CHIP_SPECS = {
    (8, "line"): {"shape": "line", "n": 8},
    (8, "grid"): {"shape": "grid", "rows": 2, "cols": 4},
    (16, "line"): {"shape": "line", "n": 16},
    (16, "grid"): {"shape": "grid", "rows": 4, "cols": 4},
    (16, "heavyhex"): {"shape": "heavyhex", "rows": 2, "cols": 7},
    (32, "line"): {"shape": "line", "n": 32},
    (32, "grid"): {"shape": "grid", "rows": 4, "cols": 8},
    (32, "heavyhex"): {"shape": "heavyhex", "rows": 3, "cols": 9},
    (64, "line"): {"shape": "line", "n": 64},
    (64, "grid"): {"shape": "grid", "rows": 8, "cols": 8},
    (64, "heavyhex"): {"shape": "heavyhex", "rows": 5, "cols": 11},
}


@dataclass
class Case:
    id: str
    family: str
    family_label: str
    qubits: int
    chip_name: str
    circuit: Circuit
    chip: Chip


def suite() -> list[Case]:
    return [
        Case(f"{family}-{n}-{shape}", family, label, n, shape, build(n), make_chip())
        for family, (label, build) in FAMILIES.items()
        for (n, shape), make_chip in CHIPS.items()
    ]


# --- the held-out suite -----------------------------------------------------
# The models' settings were chosen by looking at the suite above, so a model
# can look better on it than it really is. These circuits are never used for
# choosing anything. They answer one question: does a gain carry over?
#
#   scrambled    the 66 suite circuits with their qubit numbers shuffled. The
#                suite numbers qubits so that neighbours mostly interact,
#                which suits the default layout; shuffling removes that help.
#   new random   random circuits from seeds the suite does not use.

HELD_OUT_VERSION = 1
HELD_OUT_SEEDS = range(1, 6)


def scrambled(case: Case) -> Case:
    """The same circuit with its qubit numbers shuffled. Always the same shuffle for the same case."""
    labels = list(range(case.qubits))
    random.Random(f"scrambled/{case.id}").shuffle(labels)
    circuit = [Gate(gate.name, tuple(labels[q] for q in gate.qubits)) for gate in case.circuit]
    return Case(f"{case.id}-scrambled", case.family, case.family_label, case.qubits, case.chip_name, circuit, case.chip)


def held_out() -> list[Case]:
    new_random = [
        Case(f"random-{n}-{shape}-seed{seed}", "random-new", "Random, new seeds", n, shape, random_circuit(n, seed=seed), make_chip())
        for (n, shape), make_chip in CHIPS.items()
        for seed in HELD_OUT_SEEDS
    ]
    return [scrambled(case) for case in suite()] + new_random


def held_out_part(case_id: str) -> str:
    return "scrambled" if case_id.endswith("-scrambled") else "new_random"


def held_out_totals(cases: dict[str, dict]) -> dict:
    """Totals for each part and for everything: {"scrambled": {...}, "new_random": {...}, "all": {...}}."""
    out = {}
    for part in ("scrambled", "new_random", "all"):
        mine = [c for case_id, c in cases.items() if part in ("all", held_out_part(case_id))]
        out[part] = {"two_qubit_out": sum(c["two_qubit_out"] for c in mine), "depth_out": sum(c["depth_out"] for c in mine)}
    return out


def _held_out_case(job: tuple[int, str]) -> tuple[str, dict]:
    index, model = job
    case = held_out()[index]
    compiled = models.get(model).compile(case.circuit, case.chip)
    return case.id, {
        "two_qubit_out": two_qubit_count(compiled.circuit),
        "depth_out": depth(compiled.circuit, two_qubit_only=True),
        "legal": legal(compiled.circuit, case.chip),
        "verified": equivalent(case.circuit, compiled, case.chip),
    }


def run_held_out(model: str, only: list[int] | None = None) -> dict:
    """One model on the held-out circuits. Cases run side by side, so no compile times are taken.

    `only` picks cases by their position in `held_out()`, for a quick partial run.
    """
    chosen = models.get(model)
    with Pool() as pool:
        cases = dict(pool.map(_held_out_case, [(i, model) for i in (range(len(held_out())) if only is None else only)], chunksize=1))
    return {
        "model": chosen.key,
        "model_name": chosen.name,
        "recorded_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "code_hash": chosen.code_hash(),
        "git": git_state(),
        "all_legal": all(c["legal"] for c in cases.values()),
        "verified": _summarise_verification(list(cases.values())),
        "totals": held_out_totals(cases),
        "cases": cases,
    }


def load_held_out(data_dir: Path = DEFAULT_DATA_DIR) -> dict:
    """{"version", "two_qubit_in", "models": {key: latest result}, "tools": {key: result}}."""
    path = data_dir / "held_out.json"
    data = json.loads(path.read_text()) if path.exists() else {}
    if data.get("version") != HELD_OUT_VERSION:  # results for a different set of circuits cannot be mixed in
        data = {"version": HELD_OUT_VERSION, "models": {}, "tools": {}}
    cases = held_out()
    data["two_qubit_in"] = {
        part: sum(two_qubit_count(c.circuit) for c in cases if part in ("all", held_out_part(c.id))) for part in ("scrambled", "new_random", "all")
    }
    return data


def save_held_out(data: dict, data_dir: Path = DEFAULT_DATA_DIR) -> None:
    data_dir.mkdir(parents=True, exist_ok=True)
    (data_dir / "held_out.json").write_text(json.dumps(data, indent=1) + "\n")


def record_held_out(model: str, data_dir: Path = DEFAULT_DATA_DIR, only: list[int] | None = None) -> dict:
    """Run a model on the held-out circuits and keep it as that model's result, replacing any earlier one."""
    result = run_held_out(model, only)
    data = load_held_out(data_dir)
    data["models"][result["model"]] = result
    save_held_out(data, data_dir)
    return result


# --- describing the suites, for the interface --------------------------------


def _case_summary(case: Case, part: str) -> dict:
    return {
        "id": case.id,
        "part": part,  # "suite", "scrambled" or "new_random"
        "family": case.family,
        "family_label": case.family_label,
        "qubits": case.qubits,
        "chip": case.chip_name,
        "chip_qubits": case.chip.num_qubits,
        "gates": len(case.circuit),
        "two_qubit_in": two_qubit_count(case.circuit),
        "depth_in": depth(case.circuit, two_qubit_only=True),
    }


def describe_suites() -> dict:
    """Every circuit of both suites, without its gates: what the Suite page lists."""
    families = [{"key": key, "label": label, "description": " ".join((build.__doc__ or "").split())} for key, (label, build) in FAMILIES.items()]
    cases = [_case_summary(case, "suite") for case in suite()] + [_case_summary(case, held_out_part(case.id)) for case in held_out()]
    return {"suite_version": SUITE_VERSION, "held_out_version": HELD_OUT_VERSION, "families": families, "cases": cases}


def describe_case(case_id: str) -> dict:
    """One circuit in full: its gates, its chip, and which pairs of qubits it makes interact."""
    for case, part in [(c, "suite") for c in suite()] + [(c, held_out_part(c.id)) for c in held_out()]:
        if case.id == case_id:
            break
    else:
        raise ValueError(f"no benchmark circuit is called '{case_id}'")
    chip = dict(CHIP_SPECS[case.qubits, case.chip_name], n=case.chip.num_qubits, connections=[list(pair) for pair in case.chip.connections])
    if case.chip.positions:
        chip["positions"] = case.chip.positions
    # How often each pair interacts, and how far apart they start if qubit i sits on physical qubit i.
    distance, counts = case.chip.distances(), {}
    for gate in case.circuit:
        if len(gate.qubits) == 2:
            pair = tuple(sorted(gate.qubits))
            counts[pair] = counts.get(pair, 0) + 1
    pairs = [{"a": a, "b": b, "gates": n, "distance": distance[a][b]} for (a, b), n in sorted(counts.items())]
    return {
        **_case_summary(case, part),
        "chip_spec": chip,
        "gate_list": [{"name": gate.name, "qubits": list(gate.qubits)} for gate in case.circuit],
        "text": "\n".join(str(gate) for gate in case.circuit),
        "pairs": pairs,
    }


# --- running ----------------------------------------------------------------


def run_case(case: Case, model: str = models.DEFAULT_MODEL) -> dict:
    compile_with = models.get(model).compile
    best = float("inf")
    for _ in range(3):
        started = time.perf_counter()
        compiled = compile_with(case.circuit, case.chip)
        best = min(best, time.perf_counter() - started)
    return {
        "id": case.id,
        "family": case.family,
        "family_label": case.family_label,
        "qubits": case.qubits,
        "chip": case.chip_name,
        "two_qubit_in": two_qubit_count(case.circuit),
        "two_qubit_out": two_qubit_count(compiled.circuit),
        "swaps_added": sum(compiled.routed.inserted),
        "depth_in": depth(case.circuit, two_qubit_only=True),
        "depth_out": depth(compiled.circuit, two_qubit_only=True),
        "time_ms": round(best * 1000, 3),
        "legal": legal(compiled.circuit, case.chip),
        "verified": equivalent(case.circuit, compiled, case.chip),
    }


def totals(cases: list[dict]) -> dict:
    return {
        "two_qubit_in": sum(c["two_qubit_in"] for c in cases),
        "two_qubit_out": sum(c["two_qubit_out"] for c in cases),
        "swaps_added": sum(c.get("swaps_added", 0) for c in cases),
        "depth_out": sum(c["depth_out"] for c in cases),
        "time_ms": round(sum(c["time_ms"] for c in cases), 3),
    }


def git_state() -> dict:
    """The commit the code is at, and whether the package has edits on top of it.

    With a clean commit recorded, any old iteration can be checked out and
    re-run. Both values are None when the project is not a git repository.
    """
    package = Path(__file__).parent

    def git(*args: str) -> str | None:
        try:
            done = subprocess.run(["git", "-C", str(package), *args], capture_output=True, text=True, timeout=10)
        except (OSError, subprocess.TimeoutExpired):
            return None
        return done.stdout.strip() if done.returncode == 0 else None

    commit = git("rev-parse", "--short", "HEAD")
    changes = git("status", "--porcelain", "--", ".")
    return {"commit": commit, "uncommitted": None if commit is None or changes is None else bool(changes)}


def run_suite(label: str, notes: str = "", model: str = models.DEFAULT_MODEL) -> dict:
    chosen = models.get(model)
    cases = [run_case(case, model) for case in suite()]
    return {
        "id": datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ"),
        "model": chosen.key,
        "model_name": chosen.name,
        "label": label,
        "notes": notes,
        "recorded_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "suite_version": SUITE_VERSION,
        # Fingerprint of the code the model runs, so two runs of identical code are recognisable.
        "code_hash": chosen.code_hash(),
        "git": git_state(),
        "all_legal": all(c["legal"] for c in cases),
        "verified": _summarise_verification(cases),
        "totals": totals(cases),
        "cases": cases,
    }


def _summarise_verification(cases: list[dict]) -> dict:
    results = [c["verified"] for c in cases]
    return {
        "passed": results.count(True),
        "failed": results.count(False),
        "not_checked": results.count(None),
    }


# --- storage ----------------------------------------------------------------


def load_runs(data_dir: Path = DEFAULT_DATA_DIR) -> list[dict]:
    path = data_dir / "runs.json"
    runs = json.loads(path.read_text()) if path.exists() else []
    for run in runs:
        # Runs recorded before models existed were all the naive pipeline.
        run.setdefault("model", "naive")
    return runs


def record(label: str, notes: str = "", data_dir: Path = DEFAULT_DATA_DIR, model: str = models.DEFAULT_MODEL) -> dict:
    run = run_suite(label, notes, model)
    runs = load_runs(data_dir) + [run]
    data_dir.mkdir(parents=True, exist_ok=True)
    (data_dir / "runs.json").write_text(json.dumps(runs, indent=1) + "\n")
    return run


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the benchmark suite and record the result.")
    parser.add_argument("--model", default=models.DEFAULT_MODEL, help=f"which model to run: {', '.join(models.MODELS)}")
    parser.add_argument("--label", help='short name for this iteration, e.g. "v1: look-ahead"')
    parser.add_argument("--held-out", action="store_true", help="run the held-out circuits instead of the suite (no label needed)")
    parser.add_argument("--notes", default="", help="what changed in the compiler")
    parser.add_argument("--cases", action="store_true", help="print a JSON list of every circuit in both suites")
    parser.add_argument("--case", help="print one circuit in full as JSON, by its id")
    parser.add_argument("--data-dir", type=Path, default=DEFAULT_DATA_DIR)
    parser.add_argument("--dry-run", action="store_true", help="run but do not save")
    parser.add_argument("--json", action="store_true", help="print the full run as JSON")
    args = parser.parse_args()

    if args.cases:
        json.dump(describe_suites(), sys.stdout)
        return
    if args.case:
        try:
            json.dump(describe_case(args.case), sys.stdout)
        except ValueError as error:
            json.dump({"error": str(error)}, sys.stdout)
        return

    try:
        models.get(args.model)
    except ValueError as error:
        if args.json:
            json.dump({"error": str(error)}, sys.stdout)
            return
        parser.error(str(error))
    if args.held_out:
        result = run_held_out(args.model) if args.dry_run else record_held_out(args.model, args.data_dir)
        if args.json:
            json.dump(result, sys.stdout)
            return
        print(f"{result['model_name']} on the held-out circuits  (code {result['code_hash']})")
        for part, name in (("scrambled", "scrambled suite"), ("new_random", "new random"), ("all", "all")):
            print(f"  {name + ':':<17}{result['totals'][part]['two_qubit_out']:>8} two-qubit gates, depth {result['totals'][part]['depth_out']}")
        print(f"  all legal:       {result['all_legal']}")
        if not args.dry_run:
            print(f"  saved to {args.data_dir / 'held_out.json'}")
        return
    if not args.label:
        parser.error("--label is required (unless --held-out is given)")
    if args.dry_run:
        run = run_suite(args.label, args.notes, args.model)
    else:
        run = record(args.label, args.notes, args.data_dir, args.model)
    if args.json:
        json.dump(run, sys.stdout)
        return
    t = run["totals"]
    print(f"{run['model_name']}: {run['label']}  (code {run['code_hash']})")
    print(f"  two-qubit gates: {t['two_qubit_in']} in -> {t['two_qubit_out']} out")
    print(f"  SWAPs added:     {t['swaps_added']}")
    print(f"  all legal:       {run['all_legal']}")
    print(f"  equivalence:     {run['verified']}")
    if not args.dry_run:
        print(f"  saved to {args.data_dir / 'runs.json'}")


if __name__ == "__main__":
    main()
