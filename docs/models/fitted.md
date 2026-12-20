---
summary: Mixed starts plus two tries that begin from a layout built from the circuit, so the result no longer depends on how the qubits are numbered.
order: 11
---

# Fitted starts

**Key:** `fitted` · **Result:** 33,882 two-qubit gates, depth 10,765, 91.6 s

The current best model on gate count. It is the [mixed starts model](mixed.md) with two more tries. Both start from a layout worked out from the circuit itself, instead of from "qubit `i` on physical qubit `i`".

It exists because of a weakness that only the [held-out suite](../held-out.md) could show.

## The problem it fixes

Every earlier model begins its search from the default layout: program qubit `i` on physical qubit `i`. The benchmark numbers its qubits so that neighbours mostly interact, which makes that a good place to start. Shuffle the numbers and it is a bad one, and the search does not always recover.

GHZ chain is the clearest case. Each qubit has a gate with the next, so the circuit is a chain, and a chain can be laid along a line or snaked across a grid with every pair already on a connection. No SWAP is needed at all.

| GHZ chain, 64 qubits, scrambled numbering | Mixed starts | Qiskit | TKET |
|---|---:|---:|---:|
| Line chip | 1,193 | 63 | 63 |
| Grid chip | 175 | 63 | 63 |
| Heavy-hex chip | 398 | 351 | 208 |

63 is the circuit itself, with nothing added. Both other tools find that layout. Ours did not, and used nineteen times the gates.

The Benchmark suite page in the interface shows this directly: with the suite's numbering all 63 interacting pairs start on a connection, and after scrambling only a handful do.

## How it works

It makes every try the mixed starts model makes, then two more. Each is a single routing pass.

### An exact fit, when there is one

A search looks for a layout in which every pair of qubits that share a gate already sits on a connection of the chip. It places the qubits one at a time, each next to the partners already placed, and backs up when it gets stuck.

Most circuits have no such layout, and that is usually quick to tell: a qubit with more partners than any physical qubit has neighbours can never fit. When one does exist, routing from it adds no SWAPs.

The search gives up after 50,000 attempts, so on a large chip it can miss a fit that exists.

### A greedy layout

The busiest qubit goes on the best-connected, most central physical qubit. Then, repeatedly, the qubit that interacts most with those already placed goes as close to its placed partners as it can.

This always produces a layout, including for circuits with no exact fit. It is not tuned and not improved afterwards. It is one more place to start from, built from the circuit instead of from the numbering.

### Why it is safe to add

The model keeps the try with the fewest two-qubit gates. The mixed starts tries are all still there, so the result can never be worse than that model's on any circuit.

## Results

On the benchmark suite the gain is small, because the suite's friendly numbering already hides the problem: 0.4% fewer gates than mixed starts, better on 3 circuits and worse on none.

| Family | Mixed starts | Fitted starts | Qiskit |
|---|---:|---:|---:|
| GHZ, chain | 615 | **465** | 532 |
| GHZ, fan-out | **708** | **708** | 948 |
| Bernstein-Vazirani | **720** | **720** | 957 |
| All pairs (QFT pattern) | 19,875 | 19,875 | **19,401** |
| QAOA, 3-regular | 1,683 | **1,682** | 2,237 |
| Random | **10,432** | **10,432** | 11,557 |
| **Total** | 34,033 | **33,882** | 35,632 |

GHZ chain is now ahead of Qiskit. The two circuits that changed are the chain on the heavy-hex chip, where no exact fit exists and the greedy layout is what helped:

| GHZ chain on heavy-hex | Mixed starts | Fitted starts | Qiskit |
|---|---:|---:|---:|
| 32 qubits | 129 | **81** | 87 |
| 64 qubits | 238 | **136** | 185 |

**Against Qiskit, case by case.** It wins 45 of the 66 circuits, ties 15 and loses 6. Mixed starts lost 8.

## On circuits it was not tuned on

This is where the model was meant to help, and the [held-out suite](../held-out.md) was run once, after the model was finished.

| Held-out suite | Mixed starts | Fitted starts | Qiskit | TKET |
|---|---:|---:|---:|---:|
| Scrambled suite | 37,378 | **35,421** | 37,877 | 59,356 |
| New random | 52,341 | 52,341 | 54,922 | 85,161 |
| **Total** | 89,719 | **87,762** | 92,799 | 144,517 |

5% fewer gates than Qiskit in total, where mixed starts had 3%. It wins 89 of the 121 circuits, ties 10 and loses 22, and is worse than mixed starts on none.

The scrambled GHZ chain, which was the reason for the model:

| GHZ chain, scrambled | Mixed starts | Fitted starts | Qiskit | TKET |
|---|---:|---:|---:|---:|
| 32 qubits, line | 323 | **31** | **31** | **31** |
| 32 qubits, grid | 57 | **31** | **31** | **31** |
| 32 qubits, heavy-hex | 95 | 81 | 98 | **67** |
| 64 qubits, line | 1,193 | **63** | **63** | **63** |
| 64 qubits, grid | 175 | **63** | **63** | **63** |
| 64 qubits, heavy-hex | 398 | **105** | 351 | 208 |
| **All eleven chain circuits** | 2,324 | **456** | 700 | 534 |

On line and grid chips it now finds the same zero-SWAP layout the other tools do. On the 64-qubit heavy-hex chip, where no such layout exists, it uses half the gates TKET does and under a third of Qiskit's.

The new random circuits did not change at all. A random circuit has no layout that fits, and the greedy one was never the best try.

## How it was developed

The held-out suite found the weakness, and the rule is that it must not be used to tune the fix. So the fix was developed on different circuits: the benchmark suite scrambled with a different shuffle from the held-out one.

| Development circuits (66, scrambled differently) | Two-qubit gates | GHZ chain |
|---|---:|---:|
| Mixed starts | 36,526 | 1,685 |
| + exact fit | 35,497 | 656 |
| + greedy layout | 36,141 | 1,453 |
| **+ exact fit + greedy layout** (the model) | **35,195** | 507 |
| + both, and a search from the greedy layout | 35,120 | 479 |

The exact fit does most of the work, and the greedy layout covers the chips where no exact fit exists. A full placement search starting from the greedy layout gained another 0.2% for six more routing passes, so it was left out.

## The cost

Two more routing passes on a circuit that already takes 29, plus the exact-fit search, which takes up to a fifth of a second when it fails. The suite compiles in 91.6 s, against 84.4 s for mixed starts.

## Checking it is right

- Every output on the benchmark suite and the held-out suite fits its chip.
- All 85 circuits on chips of up to 16 qubits, 30 in the benchmark suite and 55 held out, were simulated before and after compiling and gave the same result.

## Code

`exact_fit` and `greedy` in [placement.py](../../src/quebit/placement.py), and the model `fitted` in [models.py](../../src/quebit/models.py). The experiment is [fit.py](../../experiments/fit.py).
