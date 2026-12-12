"""The benchmark suite, and a recorder that keeps one entry per iteration of a model.

Record a run from the terminal:

    uv run quebit-bench --model naive --label "v1: look-ahead router"

Each run is appended to benchmarks/runs.json, tagged with the model it ran. The suite is fixed on purpose:
numbers are only comparable between iterations if the circuits never change.
If you do change the suite, bump SUITE_VERSION.
"""

import argparse
import json
import random
import subprocess
import sys
import time
from dataclasses import dataclass
from datetime import datetime, timezone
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
    parser.add_argument("--label", required=True, help='short name for this iteration, e.g. "v1: look-ahead"')
    parser.add_argument("--notes", default="", help="what changed in the compiler")
    parser.add_argument("--data-dir", type=Path, default=DEFAULT_DATA_DIR)
    parser.add_argument("--dry-run", action="store_true", help="run but do not save")
    parser.add_argument("--json", action="store_true", help="print the full run as JSON")
    args = parser.parse_args()

    try:
        models.get(args.model)
    except ValueError as error:
        if args.json:
            json.dump({"error": str(error)}, sys.stdout)
            return
        parser.error(str(error))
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
