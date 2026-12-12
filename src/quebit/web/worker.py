"""Compile one circuit and print everything the frontend needs, as JSON.

The web server runs this in a fresh process for every request, so the page
always shows what the compiler code on disk does right now, with no restart.

    echo '{"text": "cx 0, 2", "chip": {"shape": "line", "n": 3}}' | python -m quebit.web.worker
"""

import json
import sys

from quebit.circuit import Circuit, depth, num_qubits, parse, two_qubit_count
from quebit import models
from quebit.compiler import Chip
from quebit.verify import MAX_SIMULATED_QUBITS, equivalent, legal

MAX_QUBITS = 128


def build_chip(spec: dict) -> tuple[Chip, dict]:
    shape = spec.get("shape", "line")
    if shape == "grid":
        rows, cols = int(spec["rows"]), int(spec["cols"])
        if rows < 1 or cols < 1 or rows * cols > MAX_QUBITS:
            raise ValueError(f"grid must have between 1 and {MAX_QUBITS} qubits")
        chip = Chip.grid(rows, cols)
        return chip, {"shape": shape, "n": chip.num_qubits, "rows": rows, "cols": cols}
    if shape == "heavyhex":
        rows, width = int(spec["rows"]), int(spec["cols"])
        if rows < 1 or width < 2:
            raise ValueError("a heavy-hex chip needs at least 1 row of 2 qubits")
        chip = Chip.heavy_hex(rows, width)
        if chip.num_qubits > MAX_QUBITS:
            raise ValueError(f"that heavy-hex chip has {chip.num_qubits} qubits; the limit is {MAX_QUBITS}")
        return chip, {"shape": shape, "n": chip.num_qubits, "rows": rows, "cols": width, "positions": chip.positions}
    n = int(spec["n"])
    if not 2 <= n <= MAX_QUBITS:
        raise ValueError(f"chip must have between 2 and {MAX_QUBITS} qubits")
    makers = {"line": Chip.line, "ring": Chip.ring, "star": Chip.star, "full": Chip.full}
    if shape not in makers:
        raise ValueError(f"unknown chip shape '{shape}'")
    return makers[shape](n), {"shape": shape, "n": n}


def gates_json(circuit: Circuit) -> list[dict]:
    return [{"name": gate.name, "qubits": list(gate.qubits)} for gate in circuit]


def routing_trace(routed) -> dict:
    """Replay the router's output one gate at a time, tracking who sits where."""
    tidy, start = routed.source, routed.start
    where = list(start)
    steps = []
    source = 0  # index into `tidy` of the gate currently being served
    for index, (gate, inserted) in enumerate(zip(routed.circuit, routed.inserted)):
        if inserted:
            a, b = gate.qubits
            where = [b if p == a else a if p == b else p for p in where]
        steps.append(
            {
                "name": gate.name,
                "qubits": list(gate.qubits),
                "inserted": inserted,
                "serves": routed.serves[index] if routed.serves else str(tidy[source]),
                "placement": list(where),
            }
        )
        if not inserted:
            source += 1
    return {"start": list(start), "steps": steps}


def compile_request(request: dict) -> dict:
    chip, chip_json = build_chip(request["chip"])
    circuit = parse(request["text"])
    if not circuit:
        raise ValueError("the circuit is empty")
    needed = num_qubits(circuit)
    if needed > chip.num_qubits:
        raise ValueError(f"the circuit uses qubit {needed - 1} but the chip only has qubits 0 to {chip.num_qubits - 1}")

    model = models.get(request.get("model") or models.DEFAULT_MODEL)
    compiled = model.compile(circuit, chip)
    chip_json["connections"] = [list(pair) for pair in chip.connections]

    stages = [
        {
            "name": stage.name,
            "note": stage.note,
            "space": "physical" if stage.physical else "program",
            "gates": gates_json(stage.circuit),
            "two_qubit": two_qubit_count(stage.circuit),
            "depth": depth(stage.circuit, two_qubit_only=True),
        }
        for stage in compiled.stages
    ]
    # Which tab shows the router's own output, so its SWAPs can be highlighted there.
    routed_stage = next((i for i, stage in enumerate(compiled.stages) if stage.circuit is compiled.routed.circuit), None)
    verified = equivalent(circuit, compiled, chip)
    if verified is None:
        too_big = chip.num_qubits > MAX_SIMULATED_QUBITS
        why = f"chip has more than {MAX_SIMULATED_QUBITS} qubits" if too_big else "sim.apply_gate is not written yet"
    else:
        why = ""
    return {
        "model": {"key": model.key, "name": model.name},
        "chip": chip_json,
        "stages": stages,
        "routed_stage": routed_stage,
        "trace": routing_trace(compiled.routed),
        "summary": {
            "two_qubit_in": two_qubit_count(circuit),
            "two_qubit_out": two_qubit_count(compiled.circuit),
            "swaps_added": sum(compiled.routed.inserted),
            "depth_in": depth(circuit, two_qubit_only=True),
            "depth_out": depth(compiled.circuit, two_qubit_only=True),
            "legal": legal(compiled.circuit, chip),
            "verified": verified,
            "verified_reason": why,
            "placement": compiled.placement,
        },
    }


def main() -> None:
    try:
        result = compile_request(json.load(sys.stdin))
    except (ValueError, KeyError) as error:
        result = {"error": str(error)}
    json.dump(result, sys.stdout)


if __name__ == "__main__":
    main()
