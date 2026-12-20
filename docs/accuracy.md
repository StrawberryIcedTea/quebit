---
summary: Turning gate counts and depth into a rough chance that a compiled circuit gives the right answer on a real chip.
order: 4
---

# Estimating accuracy on a real chip

Every model is scored on two-qubit gates and depth. Those are stand-ins. What actually matters is how often the compiled circuit gives the right answer on a real, noisy machine. This page describes a rough estimate of that, what it says about our models, and how far to trust it.

It is an estimate from published error figures. Nothing here was run on a quantum computer.

## Two ways a run goes wrong

| What | Why | How big |
|---|---|---|
| A gate fails | Every two-qubit gate has a small chance of doing the wrong thing | About 0.3% per gate on today's best chips |
| A qubit decays while waiting | A qubit that sits idle slowly loses its state | About 0.05% per qubit, per layer it waits |

A gate error is about seven times more likely than a waiting error. But there are far more chances to wait: a circuit on 64 qubits has 64 qubits waiting or working in every layer, and usually only a few of them are in a gate.

## The estimate

It needs three numbers about a compiled circuit: its two-qubit gates, its two-qubit depth, and how many qubits it uses.

```text
qubit-layers in all     = qubits × depth
qubit-layers in a gate  = 2 × gates
qubit-layers waiting    = the rest

expected errors  = gates × (error per gate)  +  waiting × (error per qubit per layer)
chance of success = e ^ (−expected errors)
```

"Success" means a run with no error at all. One expected error gives a 37% chance of that, two gives 14%, five gives under 1%.

Only those three numbers are used on purpose. They are all that is recorded for Qiskit and TKET, so every compiler is judged by exactly the same rule.

### An example

QAOA on 16 qubits, on a grid chip, compiled three ways:

| Compiler | Gates | Depth | Errors from gates | Errors from waiting | Chance of success |
|---|---:|---:|---:|---:|---:|
| Naive router | 96 | 68 | 0.29 | 0.41 | 50% |
| Qiskit | 33 | 26 | 0.10 | 0.16 | 77% |
| Fitted starts | 31 | 8 | 0.09 | 0.03 | **88%** |

Qiskit and our model use almost the same number of gates. The difference is depth: ours finishes in 8 layers and Qiskit's in 26, so its qubits spend three times as long waiting.

## The chips

| Chip | Gate error | T1 | T2 | Layer time | Waiting error per qubit per layer |
|---|---:|---:|---:|---:|---:|
| IBM Heron class (heavy-hex) | 0.30% | 190 µs | 130 µs | 70 ns | 0.045% |
| Google Willow class (grid) | 0.33% | 68 µs | 68 µs | 40 ns | 0.059% |
| Ten times better (hypothetical) | 0.03% | 1,900 µs | 1,300 µs | 70 ns | 0.005% |

T1 and T2 are how long a qubit keeps its energy and its phase. The waiting error is the layer time divided by those, averaged.

**Where the figures come from.**

- **Heron:** rounded from published calibrations of IBM's 156-qubit Heron r2 machines. Papers using `ibm_fez`, `ibm_kingston` and `ibm_marrakesh` report a median CZ error of 0.27% to 0.4%, T1 of 145 to 204 µs, T2 of 103 to 140 µs, and a CZ gate of about 70 ns.
- **Willow:** Google's Willow spec sheet gives a mean CZ error of 0.33% and a mean T1 of 68 µs. It gives no T2 and no gate time. T2 is taken as equal to T1 and the gate as 40 ns. Both of those are assumptions.
- **Ten times better** is not a real machine. It is the Heron figures with ten times fewer gate errors and ten times longer coherence, to show what changes as hardware improves.

Real machines drift from day to day and differ from one qubit to the next. These are round figures for a typical qubit on a good day.

## What it says

For the Heron-class chip, over the 66 benchmark circuits. "Usually correct" is the number of circuits with a better than even chance of a clean run.

| Compiler | Expected errors, all circuits | From waiting | Usually correct | Correct 1 time in 10 | Middle circuit |
|---|---:|---:|---:|---:|---:|
| Naive router | 1,521 | 75% | 18 | 29 | 6% |
| Chunk router | 936 | 66% | 21 | 35 | 15% |
| Adaptive chunk | 915 | 73% | 21 | 36 | 16% |
| Per-qubit router | 633 | 67% | 21 | 35 | 14% |
| Round-trip placement | 534 | 67% | 25 | 38 | 18% |
| SWAP merging | 445 | 69% | 25 | 41 | 21% |
| Commuting gates | 362 | 69% | 28 | 45 | 34% |
| Best of 8 tries | 329 | 68% | 28 | 46 | 34% |
| Mixed starts | 335 | 70% | **29** | 46 | 37% |
| Fitted starts | 332 | 69% | **29** | 46 | 37% |
| Depth-aware tries | 302 | 66% | **29** | **47** | **40%** |
| TKET | 609 | 66% | 23 | 36 | 19% |
| Qiskit | **294** | 64% | 26 | 43 | 30% |

### Two thirds of the errors come from waiting

For every compiler, more errors come from qubits waiting than from gates failing. That is the main thing this estimate shows, and it changes what matters. We spent most of the project counting gates. On these circuits, on this chip, depth is the larger part of the problem.

How many gates one extra layer of depth is worth depends on how wide the circuit is, because every qubit waits through that layer:

| Qubits | One layer of depth costs as much as |
|---:|---:|
| 8 | 1.2 gates |
| 16 | 2.4 gates |
| 32 | 4.8 gates |
| 64 | 9.7 gates |

The [depth-aware model](models/shallow.md) weighs a layer at half a gate, whatever the size. That was a guess made before this estimate existed. On 64 qubits it undervalues depth by a factor of about twenty.

### We are ahead on most circuits and behind on the total

Our best models would usually run 29 of the 66 circuits correctly, against Qiskit's 26, and the circuit in the middle of the range has a 37% to 40% chance against Qiskit's 30%.

But Qiskit has the lowest total. That total is dominated by the largest circuits, and on those, on grid and heavy-hex chips, Qiskit's circuits are much shallower than ours. All pairs on the 64-qubit heavy-hex chip alone accounts for about 100 of our 332 expected errors, and there Qiskit's depth is 756 against our 2,968.

None of those large circuits would work on today's hardware under any compiler: 100 expected errors is a chance of success with 43 zeros after the decimal point. So the "usually correct" column is the practical measure, and the total is the one that says what to fix next.

### The ranking barely changes with the chip

On the Willow-class figures every compiler does a little worse, and the order is the same. On the hypothetical chip, ten times better, 58 of the 66 circuits would usually be correct with our best models, against 55 with Qiskit. Better hardware raises everyone, and the gaps between compilers stay.

## How far to trust it

- **It assumes every qubit is in use from the first layer to the last.** A qubit that has not had its first gate yet is not really at risk. For circuits that bring qubits in one at a time, such as GHZ chain, this roughly doubles the waiting errors. It affects every compiler the same way.
- **It leaves out single-qubit gates.** They fail about ten times less often than two-qubit gates, and the three recorded numbers do not include them.
- **It leaves out measurement.** Reading a qubit out fails about 1% of the time. That is the same whichever compiler is used, so it does not change a comparison.
- **It treats every qubit and connection as average.** On a real chip some are several times worse than others, and a compiler that knew which could avoid them. Ours does not.
- **It ignores crosstalk**, where gates running side by side disturb each other. That counts against shallow circuits, which run more gates at once.
- **"No error at all" is a strict test.** Many algorithms give a useful answer despite some errors, and error mitigation can recover more.

Use it to compare compilers and to weigh gates against depth. Do not read a figure as a prediction for a particular machine on a particular day.

## Where it appears

- The **Industry baselines** page has a table of these figures for every compiler, with a chooser for the chip.
- The **Benchmark suite** page shows the estimated chance for each compiler on whichever circuit is selected.

## What it suggests next

The models that keep the best of several tries choose by gate count, or by gates plus half the depth. They could choose by this estimate directly. Taking the tries the depth-aware model already makes and keeping the one with the fewest expected errors would give about 294 on the main suite, level with Qiskit's total, for no extra compile time. That has not been built or checked on the held-out circuits.

## Code

[fidelity.py](../src/quebit/fidelity.py). List the chips with `uv run python -m quebit.fidelity`.
