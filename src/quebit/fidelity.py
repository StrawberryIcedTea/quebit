"""A rough estimate of how often a compiled circuit would give the right answer on a real chip.

Two things go wrong on real hardware, and this counts both:

  gates     every two-qubit gate has a small chance of failing
  waiting   a qubit that sits idle slowly loses its state

The estimate needs only three numbers about a compiled circuit: how many
two-qubit gates it has, its two-qubit depth, and how many qubits it uses.
That is deliberate. It is all that is recorded for Qiskit and TKET, so every
compiler is judged by exactly the same rule.

    errors from gates    = gates x (error per gate)
    errors from waiting  = (qubit-layers spent idle) x (layer time) / (coherence time)
    chance of success    = exp(-(errors from gates + errors from waiting))

A circuit of depth D on n qubits has n x D qubit-layers in all. Each two-qubit
gate occupies two of them; the rest are idle.

What it leaves out: single-qubit gates (roughly ten times more reliable),
measurement errors (the same whichever compiler is used), the fact that real
qubits and connections differ from each other, and crosstalk. So treat the
result as a way to compare compilers and to weigh gates against depth, not as
a prediction for a particular machine on a particular day.

List the devices:

    uv run python -m quebit.fidelity
"""

import json
import math
import sys
from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class Device:
    key: str
    name: str
    two_qubit_error: float  # chance that one two-qubit gate fails
    t1_us: float  # how long a qubit keeps its energy, in microseconds
    t2_us: float  # how long a qubit keeps its phase, in microseconds
    layer_ns: float  # how long one layer of two-qubit gates takes, in nanoseconds
    source: str  # where the figures come from, and what is assumed

    @property
    def idle_error_per_layer(self) -> float:
        """Chance that one idle qubit is disturbed during one layer."""
        decay_per_ns = (1 / self.t1_us + 1 / self.t2_us) / 2 / 1000  # the two kinds of decay, averaged
        return self.layer_ns * decay_per_ns


DEVICES = {
    device.key: device
    for device in [
        Device(
            "heron",
            "IBM Heron class (heavy-hex)",
            two_qubit_error=0.003,
            t1_us=190,
            t2_us=130,
            layer_ns=70,
            source="Rounded from published calibrations of IBM's 156-qubit Heron r2 machines: median CZ error about 0.3%, "
            "T1 145 to 204 microseconds, T2 103 to 140, CZ gate about 70 ns.",
        ),
        Device(
            "willow",
            "Google Willow class (grid)",
            two_qubit_error=0.0033,
            t1_us=68,
            t2_us=68,
            layer_ns=40,
            source="Google's Willow spec sheet: mean CZ error 0.33%, mean T1 68 microseconds. The sheet gives no T2 or "
            "gate time; T2 is taken as equal to T1 and the gate as 40 ns, which are assumptions.",
        ),
        Device(
            "future",
            "Ten times better (hypothetical)",
            two_qubit_error=0.0003,
            t1_us=1900,
            t2_us=1300,
            layer_ns=70,
            source="Not a real machine: the Heron figures with ten times fewer gate errors and ten times longer coherence.",
        ),
    ]
}
DEFAULT_DEVICE = "heron"


def expected_errors(two_qubit_gates: int, depth: int, qubits: int, device: Device) -> dict:
    """How many errors to expect in one run: {"gates", "waiting", "total"}."""
    idle_qubit_layers = max(0, qubits * depth - 2 * two_qubit_gates)
    from_gates = two_qubit_gates * device.two_qubit_error
    from_waiting = idle_qubit_layers * device.idle_error_per_layer
    return {"gates": from_gates, "waiting": from_waiting, "total": from_gates + from_waiting}


def success(two_qubit_gates: int, depth: int, qubits: int, device: Device) -> float:
    """Estimated chance that a run has no error at all."""
    return math.exp(-expected_errors(two_qubit_gates, depth, qubits, device)["total"])


def gates_per_layer(qubits: int, device: Device) -> float:
    """How many two-qubit gates one extra layer of depth is worth, on a circuit this wide."""
    return qubits * device.idle_error_per_layer / device.two_qubit_error


def listing() -> list[dict]:
    return [{**asdict(device), "idle_error_per_layer": device.idle_error_per_layer} for device in DEVICES.values()]


def main() -> None:
    if "--json" in sys.argv:
        json.dump({"devices": listing(), "default": DEFAULT_DEVICE}, sys.stdout)
        return
    for device in DEVICES.values():
        print(f"{device.key:8} {device.name}")
        print(f"{'':8} gate error {device.two_qubit_error:.2%}, idle error per qubit per layer {device.idle_error_per_layer:.3%}")
        print(f"{'':8} one layer on 64 qubits costs as much as {gates_per_layer(64, device):.1f} gates")


if __name__ == "__main__":
    main()
