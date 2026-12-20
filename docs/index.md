---
summary: Every model QueBit has tried, what each one does, and how they compare.
order: 1
---

# Overview

QueBit takes a quantum circuit and rewrites it so it can run on a real chip. On a real chip a two-qubit gate only works between qubits that are wired together, so the compiler has to move qubits around with SWAP gates until every gate has its two qubits side by side. Each SWAP costs three extra two-qubit gates, and two-qubit gates are where most of the errors come from. The fewer we add, the better the result.

A **model** is one complete way of doing that job. These pages describe every model tried so far, in the order they were built, including the ideas that were measured and dropped.

If the words SWAP, placement or layer are new, read [the basics](concepts.md) first. To see how the models do on circuits they were not tuned on, read [the held-out suite](held-out.md). To see what gate counts and depth mean on a real chip, read [estimating accuracy](accuracy.md).

## The models

All figures are totals over the 66 benchmark circuits. The circuits go in with 10,589 two-qubit gates between them, so "× input" is how many times bigger the compiled circuits are.

| Model | Key | Two-qubit gates | × input | Two-qubit depth | Compile time |
|---|---|---:|---:|---:|---:|
| [Naive router](models/naive.md) | `naive` | 126,975 | 12.0× | 50,059 | 0.5 s |
| [Chunk router](models/chunk.md) | `chunk` | 106,360 | 10.0× | 28,902 | 6.0 s |
| [Adaptive chunk](models/adaptive.md) | `adaptive` | 83,698 | 7.9× | 29,308 | 40.9 s |
| [Per-qubit router](models/perqubit.md) | `perqubit` | 70,550 | 6.7× | 20,492 | 3.1 s |
| [Round-trip placement](models/roundtrip.md) | `roundtrip` | 59,324 | 5.6× | 17,379 | 12.2 s |
| [SWAP merging](models/swapmerge.md) | `swapmerge` | 46,558 | 4.4× | 14,653 | 11.8 s |
| [Commuting gates](models/commute.md) | `commute` | 38,000 | 3.6× | 12,025 | 11.8 s |
| [Best of 8 tries](models/tries.md) | `tries` | 35,282 | 3.3× | 10,688 | 42.9 s |
| [Mixed starts](models/mixed.md) | `mixed` | 34,033 | 3.2× | 10,828 | 84.4 s |
| [Depth-aware tries](models/shallow.md) | `shallow` | 34,553 | 3.3× | 9,551 | 88.3 s |
| [Fitted starts](models/fitted.md) | `fitted` | 33,882 | 3.2× | 10,765 | 91.6 s |
| TKET 2.18.5 | | 68,723 | 6.5× | 19,667 | 381.6 s |
| Qiskit 2.6.3 | | 35,632 | 3.4× | 9,645 | 5.9 s |

The fitted starts model is the current best on gate count. It produces 73% fewer two-qubit gates than the naive router, half as many as TKET and 5% fewer than Qiskit. Qiskit is still much faster and its circuits are shallower; the [model page](models/mixed.md#the-cost-and-how-fair-the-comparison-is) says how far that comparison can be trusted.

The [depth-aware model](models/shallow.md) gives up 1.5% of that gate count for 12% less depth, which puts it ahead of Qiskit on both gates and depth.

## By circuit family

Two-qubit gates after compiling, per family. "Input" is the gate count before compiling.

| Family | Input | Naive | Chunk | Adaptive | Per-qubit | Round-trip | SWAP merging | Commuting | 8 tries | Mixed | TKET | Qiskit |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| GHZ, chain | 341 | 1,136 | 1,211 | 954 | 1,489 | 668 | 654 | 654 | 654 | 615 | 595 | 532 |
| GHZ, fan-out | 341 | 1,527 | 1,553 | 1,291 | 1,240 | 1,156 | 1,158 | 872 | 733 | 708 | 7,399 | 948 |
| Bernstein-Vazirani | 341 | 21,842 | 3,392 | 2,294 | 2,129 | 1,736 | 1,454 | 1,070 | 888 | 720 | 7,379 | 957 |
| All pairs (QFT pattern) | 7,952 | 66,917 | 74,912 | 56,420 | 41,231 | 38,105 | 26,386 | 21,131 | 20,402 | 19,875 | 31,072 | 19,401 |
| QAOA, 3-regular | 528 | 9,351 | 5,526 | 4,695 | 5,262 | 2,577 | 2,482 | 1,947 | 1,856 | 1,683 | 4,053 | 2,237 |
| Random | 1,086 | 26,202 | 19,766 | 18,044 | 19,199 | 15,082 | 14,424 | 12,326 | 10,749 | 10,432 | 18,225 | 11,557 |

The all-pairs family decides the total. It holds three quarters of the input gates, so a model that does well there does well overall.

## The experiments

Not every idea became a model. These pages record what was measured and why it was dropped or kept.

- [Choosing a chunk size](experiments/chunk-size.md): 38 fixed sizes, sizes that change during a circuit, and a chunk built from the blocked qubits.
- [Choosing a starting placement](experiments/placement.md): calculated placements, random starts, round trips, and averaging two placements.
- [The bridge gate](experiments/bridge.md): running a gate through the qubit in between instead of moving anyone. Measured and not adopted.

## How the numbers are measured

- **The suite.** 66 circuits: six families, at 8, 16, 32 and 64 qubits, on line, grid and heavy-hex chips. The code is in [bench.py](../src/quebit/bench.py).
- **Two-qubit gates.** The count after the full pipeline, with every SWAP written out as three CX gates. This is the main score.
- **Two-qubit depth.** How many steps the circuit takes if gates on separate qubits run at the same time. Lower means the qubits spend less time waiting and losing their state.
- **Compile time.** Total for all 66 circuits on this machine. Each circuit is compiled three times and the fastest is kept. Times depend on what else the machine is doing, so the four newest models were all timed again on a quiet machine to make them comparable.
- **Checks.** Every compiled circuit is checked to be legal for its chip: each two-qubit gate sits on two connected qubits. Circuits on chips of up to 16 qubits are also simulated, before and after compiling, from a random starting state, to check that the compiled circuit still computes the same thing. That covers 30 of the 66 cases. Larger ones are too big to simulate and are only checked to be legal. The runs recorded before the simulator was finished show these checks as not done; the models from SWAP merging onwards were checked separately at the time, as their pages describe.
- **Circuits nothing was tuned on.** The [held-out suite](held-out.md) is 121 more circuits, used only to check that a gain here is real.
- **The reference tools.** Qiskit and TKET were run on this machine on the same 66 circuits. Qiskit used optimisation level 3 and the best of 5 seeds. TKET used `FullPeepholeOptimise`, `CXMappingPass` with `GraphPlacement`, `SynthesiseTket` and `RemoveRedundancies`.
