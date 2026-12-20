---
summary: Runs the commuting gates model eight times with ties broken at random, and keeps the best result.
order: 8
---

# Best of 8 tries

**Key:** `tries` · **Result:** 35,282 two-qubit gates, depth 10,688, 42.9 s

The first model to finish ahead of Qiskit on the benchmark total (35,632). It adds no new routing idea. It runs the [commuting gates model](commute.md) several times with small random differences and keeps the best.

## The idea

When the router scores the candidate SWAPs, several often come out exactly equal. Until now it always took the first one in the list, the connection with the lowest qubit numbers. That choice is arbitrary, and it is the same arbitrary choice every time, so one unlucky decision early in a circuit can never be undone.

Picking among the equal SWAPs at random gives a different routing on every run. Each is as reasonable as the others, some turn out shorter, and a compiler can afford to make several and keep the shortest.

## How it works

A full attempt is five routing passes: four for the two round trips that search for a starting placement, and one final pass. The model makes eight attempts but shares the expensive part:

1. **Two placement searches.** The first breaks ties the fixed way. The second breaks them at random.
2. **Four final passes from each placement.** The very first breaks ties the fixed way; the other seven break them at random.
3. **Keep the best.** Fewest two-qubit gates wins. On a tie, the shallower circuit.

That is 2 × (4 + 4) = 16 routing passes for 8 results, where 8 separate attempts would need 40.

Two details matter:

- **Try number one is the commuting gates model, unchanged.** So the result can never be worse than that model on any circuit.
- **The random seeds are fixed.** The same circuit always compiles to the same output.

## Results

7% fewer two-qubit gates than the commuting gates model and 11% less depth, for about four times the compile time.

| Family | Commuting gates | Best of 8 tries | Change | Qiskit |
|---|---:|---:|---:|---:|
| GHZ, chain | 654 | 654 | 0% | **532** |
| GHZ, fan-out | 872 | **733** | −16% | 948 |
| Bernstein-Vazirani | 1,070 | **888** | −17% | 957 |
| All pairs (QFT pattern) | 21,131 | 20,402 | −3% | **19,401** |
| QAOA, 3-regular | 1,947 | **1,856** | −5% | 2,237 |
| Random | 12,326 | **10,749** | −13% | 11,557 |
| **Total** | **38,000** | **35,282** | **−7%** | 35,632 |

**Against Qiskit.** 1% fewer gates in total, and ahead in four of the six families. Case by case over the 66 circuits it wins 36, ties 12 and loses 18.

**Against TKET.** 49% fewer gates. It wins 56 cases, ties 7 and loses 3.

**Against the commuting gates model.** Better on 37 of the 66 circuits and worse on none.

## On circuits it was not tuned on

220 new random circuits, 20 per size and chip, none of them used for choosing any setting:

| Qubits | Circuits | Best of 8 tries | Qiskit | Difference | Circuits won |
|---:|---:|---:|---:|---:|---:|
| 8 | 40 | 2,181 | 2,030 | 7% more | 11 |
| 16 | 60 | 11,393 | 11,095 | 3% more | 17 |
| 32 | 60 | 42,165 | 42,590 | 1% fewer | 35 |
| 64 | 60 | 155,868 | 163,015 | 4% fewer | 52 |
| **All** | **220** | **211,607** | **218,730** | **3% fewer** | **115** |

The pattern is the same one seen against TKET earlier: this compiler does better as circuits grow. Qiskit still wins on small ones. Against TKET (341,092) the total is 38% lower.

## How fair is the comparison?

A few things to keep in mind before reading "ahead of Qiskit" as more than it is.

- **Both sides get several tries.** Qiskit's figure is the best of 5 seeds at optimisation level 3. Ours is the best of 8. Giving Qiskit more seeds would improve its figure too.
- **Qiskit is much faster.** Its 5.9 s is the time for one seed, so about 30 s for the five. This model takes 42.9 s, in plain Python.
- **Qiskit's circuits are still shallower.** Depth 9,645 against 10,688. This model only chooses on gate count.
- **The suite was used for tuning.** The held-out table above is the fairer test, and there the lead is 3%, coming entirely from the larger circuits.

## What was measured

### Random ties are better even once

Each kind of change was first tried on its own: eight different seeds, one attempt each.

| One attempt | Suite | 110 held-out random circuits |
|---|---:|---:|
| Commuting gates model (ties broken the fixed way) | 38,000 | 119,356 |
| Random ties, average of 8 seeds | 37,189 | 113,580 |
| Random starting placement, average of 8 | 41,668 | 118,697 |
| Random start and random ties, average of 8 | 40,396 | 113,836 |
| Starting from the mirrored placement | 37,261 | 119,214 |
| Starting from a calculated (greedy) placement | 41,282 | 120,824 |
| Commuting used in the placement search too | 47,084 | 121,644 |

A single random-ties attempt beats the fixed rule on average: 2% fewer gates on the suite and 5% fewer on the held-out circuits. So always taking the lowest-numbered connection is a bias, not just an arbitrary choice. The likely reason is that it keeps favouring the same side of the chip, though that was not tested directly.

Random starting placements are worse. The default placement, improved by exchange, is a better place to begin than a shuffled one, which matches what the [placement experiments](../experiments/placement.md) found.

### More attempts, smaller gains

Best of k full attempts with random ties, averaged over many choices of which seeds:

| Attempts | Routing passes | Suite | Held-out |
|---:|---:|---:|---:|
| 1 | 5 | 37,192 | 113,529 |
| 2 | 10 | 35,857 | 109,858 |
| 3 | 15 | 35,403 | 108,103 |
| 4 | 20 | 35,080 | 107,041 |
| 5 | 25 | 34,869 | 106,268 |
| 6 | 30 | 34,681 | 105,715 |
| 8 | 40 | 34,440 | 104,928 |

The second attempt is worth 3.6%. The eighth is worth about a third of a percent.

### Sharing the placement search

A new final pass costs one routing pass. A new placement search costs four more. Every split of up to 4 searches and 8 final passes per search was measured:

| Searches × final passes | Routing passes | Suite | Held-out |
|---|---:|---:|---:|
| 1 × 1 | 5 | 37,061 | 113,307 |
| 1 × 4 | 8 | 36,098 | 108,466 |
| 1 × 8 | 12 | 35,643 | 107,184 |
| 2 × 2 | 12 | 35,718 | 107,559 |
| **2 × 4** | **16** | **35,126** | **105,649** |
| 4 × 1 | 20 | 35,092 | 107,233 |
| 2 × 8 | 24 | 34,714 | 104,217 |
| 3 × 4 | 24 | 34,911 | 104,027 |
| 4 × 4 | 32 | 34,625 | 103,206 |
| 4 × 8 | 48 | 34,435 | 102,071 |

Two searches with four final passes each (16 passes) does as well as four complete attempts (20 passes) on the suite and better on the held-out circuits. Both kinds of variety are needed: one search with eight final passes is clearly behind two searches with four.

The model uses 2 × 4. Its total is 35,282, not the 35,126 in this table, because the table has every try random and the model keeps its first try fixed.

## Options not taken

- **A cheaper version.** One search with four final passes is 8 routing passes, about 1.6 times the commuting model's compile time. It scores 36,098 on the suite, 1% behind Qiskit, and 108,466 on the held-out circuits, 2% ahead of Qiskit's 110,200 there.
- **A more expensive one.** Four searches with eight final passes reaches 34,435, at three times this model's compile time.

## Checking it is right

Nothing here rewrites gates in a new way, so the checks are the same as for the commuting gates model, repeated on this model's output.

- All 130 benchmark and held-out circuits of up to 16 qubits were simulated, and each output gave the same result as its input.
- The tests check that the same seed gives the same routing, that different seeds give different ones, and that the model's output matches the exact matrix on small circuits.

## What came next

The [mixed starts model](mixed.md) keeps these eight tries and adds more from other kinds of starting placement.

## Code

The `rng` setting in [qubit_router.py](../../src/quebit/qubit_router.py) and the model `tries` in [models.py](../../src/quebit/models.py). The experiments are [tries.py](../../experiments/tries.py) and [tries_split.py](../../experiments/tries_split.py).
