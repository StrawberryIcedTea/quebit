"""Experiment: let the per-qubit idea decide the chunk size.

    uv run python experiments/qubit_chunk.py

The chunk router needs a chunk size. Here nobody picks one. The chunk is built
from the gates that are blocked right now:

    chunk = the blocked gates
          + the next `k` two-qubit gates of every qubit in a blocked gate

So the chunk is small when one gate is stuck (2 qubits, at most 2k later gates)
and large when many gates are stuck at once. The SWAP is then scored the way
the chunk router always scores it. Saved per case: the gate count, and the
average chunk size this produced, to compare with the best fixed size.
"""

import json
import time
from multiprocessing import Pool
from pathlib import Path

from quebit.bench import suite
from quebit.chunk_router import ChunkRouter
from quebit.circuit import two_qubit_count
from quebit.compiler import cancel, expand_swaps

RESULTS = Path(__file__).parent / "results"
GATES_PER_QUBIT = [1, 2, 3, 4, 6]


def qubit_chunk(tidy, chip, k: int) -> tuple[int, float]:
    router = ChunkRouter(tidy, chip)
    gates_on: dict[int, list[int]] = {}
    for i, gate in enumerate(tidy):
        if len(gate.qubits) == 2:
            for q in gate.qubits:
                gates_on.setdefault(q, []).append(i)
    finished = {q: 0 for q in gates_on}
    sizes = []
    while True:
        blocked = router.blocked()
        if not blocked:
            break
        later: set[int] = set()
        for q in {q for i in blocked for q in tidy[i].qubits}:
            mine = gates_on[q]
            while finished[q] < len(mine) and router.done[mine[finished[q]]]:
                finished[q] += 1
            picked = [i for i in mine[finished[q] : finished[q] + k + 1] if i not in router.ready][:k]
            later.update(picked)
        sizes.append(len(blocked) + len(later))
        router.step(0, later=sorted(later))
    count = two_qubit_count(cancel(expand_swaps(router.result().circuit)))
    return count, round(sum(sizes) / len(sizes), 1) if sizes else 0.0


def one_case(index: int) -> dict:
    case = suite()[index]
    tidy = cancel(case.circuit)
    out = {"id": case.id, "family": case.family, "qubits": case.qubits, "chip": case.chip_name, "by_k": {}}
    for k in GATES_PER_QUBIT:
        count, mean_size = qubit_chunk(tidy, case.chip, k)
        out["by_k"][str(k)] = {"count": count, "mean_chunk": mean_size}
    return out


def main() -> None:
    started = time.time()
    with Pool() as pool:
        cases = pool.map(one_case, range(len(suite())), chunksize=1)
    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / "qubit_chunk.json").write_text(json.dumps({"gates_per_qubit": GATES_PER_QUBIT, "cases": cases}, indent=1) + "\n")
    print(f"{len(cases)} cases in {time.time() - started:.0f} s, saved to {RESULTS / 'qubit_chunk.json'}")
    for k in GATES_PER_QUBIT:
        print(k, sum(c["by_k"][str(k)]["count"] for c in cases))


if __name__ == "__main__":
    main()
