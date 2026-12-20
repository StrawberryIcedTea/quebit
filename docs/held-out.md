---
summary: A second set of circuits that no setting was ever tuned on, to check that a gain on the main suite is real.
order: 3
---

# The held-out suite

Every setting in every model was chosen by looking at the same 66 benchmark circuits. That is a risk. A model can end up fitted to those particular circuits and look better on them than it really is.

The held-out suite is the check. It is 121 circuits that are never used for choosing anything. A model is only run on them after it is finished.

## What is in it

| Part | Circuits | What it tests |
|---|---:|---|
| Scrambled suite | 66 | The benchmark circuits with their qubit numbers shuffled |
| New random | 55 | Random circuits from five seeds the benchmark does not use, at every size and chip |

**Why scramble.** The benchmark numbers its qubits in a friendly way: qubit `i` mostly interacts with qubit `i+1`. On a line or grid chip the default layout already puts those two side by side, so every model starts with help it would not get on an arbitrary circuit. Shuffling the numbers gives exactly the same circuits without the help.

**Why new random circuits.** The benchmark has one random circuit per size, from one seed. Five more per size and chip show whether a result on that one was luck.

## Results

Two-qubit gates. The circuits go in with 15,894 between them.

| Compiler | Scrambled suite | New random | Total | × input | Against Qiskit | Depth |
|---|---:|---:|---:|---:|---:|---:|
| [Naive router](models/naive.md) | 321,101 | 131,953 | 453,054 | 28.5× | 4.88× | 333,451 |
| [Chunk router](models/chunk.md) | 250,134 | 97,180 | 347,314 | 21.9× | 3.74× | 66,467 |
| [Adaptive chunk](models/adaptive.md) | 134,340 | 90,116 | 224,456 | 14.1× | 2.42× | 56,030 |
| [Per-qubit router](models/perqubit.md) | 111,720 | 97,767 | 209,487 | 13.2× | 2.26× | 62,870 |
| [Round-trip placement](models/roundtrip.md) | 71,345 | 68,035 | 139,380 | 8.8× | 1.50× | 40,987 |
| [SWAP merging](models/swapmerge.md) | 57,200 | 66,962 | 124,162 | 7.8× | 1.34× | 38,053 |
| [Commuting gates](models/commute.md) | 41,446 | 59,010 | 100,456 | 6.3× | 1.08× | 26,393 |
| [Best of 8 tries](models/tries.md) | 38,187 | 53,366 | 91,553 | 5.8× | 0.99× | 22,105 |
| [Mixed starts](models/mixed.md) | 37,378 | 52,341 | 89,719 | 5.6× | 0.97× | 21,098 |
| [Depth-aware tries](models/shallow.md) | 37,345 | 52,179 | 89,524 | 5.6× | 0.96× | **19,274** |
| [Fitted starts](models/fitted.md) | 35,421 | 52,341 | **87,762** | 5.5× | 0.95× | 20,147 |
| TKET 2.18.5 | 59,356 | 85,161 | 144,517 | 9.1× | 1.56× | 41,544 |
| Qiskit 2.6.3 | 37,877 | 54,922 | 92,799 | 5.8× | | 22,005 |

Every output is legal for its chip. The 55 circuits on chips of up to 16 qubits were also simulated before and after compiling, for each of our eleven models, and all 605 gave the same result as their input.

## What it shows

The first ten models were all run here at the same time, after the tenth was finished. Fitted starts came later, and is covered [further down](#what-happened-next).

**The order of the models is the same.** Every model that beat the one before it on the main suite beats it here too. No step was an artefact of the benchmark.

**The lead over Qiskit holds, and is a little smaller.** Mixed starts uses 3% fewer gates than Qiskit here, against 4% on the main suite. Case by case it wins 88 of the 121 circuits, ties 5 and loses 28. The depth-aware model has 4% fewer gates and 12% less depth.

**The early models relied on the friendly numbering far more than the late ones.** The naive router goes from 12 times the input on the main suite to 30 times on the scrambled one. Mixed starts goes from 3.2 to 3.5. The round trips, and later the mix of starting placements, are what removed the dependence.

**On new random circuits we are ahead at every size.**

| Qubits | Mixed starts | Qiskit | TKET |
|---:|---:|---:|---:|
| 8 | **476** | 488 | 615 |
| 16 | **2,823** | 2,884 | 3,968 |
| 32 | **10,441** | 10,846 | 17,357 |
| 64 | **38,601** | 40,704 | 63,221 |

## What it found

One clear weakness, which the main suite hides completely. The figures below are for mixed starts, the best model at the time. The [fitted starts model](models/fitted.md) was built to fix it.

| Scrambled suite, by family | Mixed starts | Qiskit | TKET |
|---|---:|---:|---:|
| GHZ, chain | 2,324 | 700 | **534** |
| GHZ, fan-out | **716** | 1,859 | 4,928 |
| Bernstein-Vazirani | **773** | 2,090 | 4,804 |
| All pairs (QFT pattern) | 20,371 | **19,248** | 28,813 |
| QAOA, 3-regular | **1,909** | 2,475 | 4,109 |
| Random | **11,285** | 11,505 | 16,168 |

On GHZ chain we use more than three times the gates Qiskit does. A chain of 64 qubits can be laid along a 64-qubit line with no SWAPs at all, and both other tools find that layout:

| GHZ chain, scrambled | Mixed starts | Qiskit | TKET |
|---|---:|---:|---:|
| 32 qubits, line | 323 | 31 | 31 |
| 64 qubits, line | 1,193 | 63 | 63 |
| 64 qubits, grid | 175 | 63 | 63 |
| 64 qubits, heavy-hex | 398 | 351 | 208 |

On the main suite the default layout happens to be that perfect layout, so the problem never showed. With the numbers shuffled our placement search has to find it, and it does not. The [placement experiments](experiments/placement.md#can-a-circuit-fit-with-no-swaps-at-all) already include a search for an exact fit that finds these layouts. It had never been added to a model, because on the main suite it changed nothing.

## What happened next

The [fitted starts model](models/fitted.md) adds that search, and a second layout built from the circuit, as two more tries. It was developed on a different set of scrambled circuits, then run here once:

| Scrambled GHZ chain, all eleven circuits | Two-qubit gates |
|---|---:|
| Mixed starts | 2,324 |
| **Fitted starts** | **456** |
| TKET | 534 |
| Qiskit | 700 |

Its held-out total is 87,762, which is 5% below Qiskit's.

## Running it

```bash
uv run quebit-bench --model mixed --held-out              # one model
uv run --group baselines quebit-baselines --held-out      # Qiskit and TKET
```

Results are kept in `benchmarks/held_out.json`, one per model, and shown on the Industry baselines page. No compile times are taken: the circuits are compiled side by side to save time, which makes timing meaningless.

## The rule

Do not use these circuits to choose a setting. The moment a number from this page decides how a model works, the suite stops being a check and a new one is needed. Finding a weakness here, as above, is fine. Tuning the fix against these circuits is not: the fix should be developed on the main suite or on new circuits, and then checked here once.

## Code

`held_out` and `run_held_out` in [bench.py](../src/quebit/bench.py).
