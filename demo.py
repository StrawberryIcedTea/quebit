"""Compile the three-gate example from our conversation. Run: uv run demo.py"""

from quebit.circuit import Gate, two_qubit_count
from quebit.compiler import Chip, cancel, expand_swaps, route


def show(title: str, circuit) -> None:
    print(f"\n{title}  ({two_qubit_count(circuit)} two-qubit gates)")
    for gate in circuit:
        print(f"    {gate}")


chip = Chip.line(3)  # 0 - 1 - 2   (the A - B - C chip)

circuit = [
    Gate("h", (0,)),
    Gate("h", (0,)),  # two H gates in a row: pure waste, should vanish
    Gate("cx", (0, 1)),
    Gate("cx", (1, 2)),
    Gate("cx", (0, 2)),  # qubits 0 and 2 are not connected: needs a SWAP
]

show("1. Original, on program qubits", circuit)

tidy = cancel(circuit)
show("2. After cancellation", tidy)

routed = route(tidy, chip)
show("3. After routing, on physical qubits", routed.circuit)
print(f"    program qubit -> physical qubit at the end: {routed.placement}")

expanded = expand_swaps(routed.circuit)
show("4. SWAPs written out as CX gates", expanded)

final = cancel(expanded)
show("5. After a final cancellation", final)
