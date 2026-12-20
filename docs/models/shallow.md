---
summary: The mixed starts model with depth taken into account, in the router and in choosing which try to keep.
order: 10
---

# Depth-aware tries

**Key:** `shallow` · **Result:** 34,553 two-qubit gates, depth 9,551, 88.3 s

Every model so far counts gates and treats depth as a tie-breaker. This one trades a few gates for clearly shallower circuits. It is not a replacement for [mixed starts](mixed.md), which still has the fewest gates. It is the one to use when the time a circuit takes matters as much as the number of gates in it.

It is the first model ahead of Qiskit on both totals at once: 3% fewer gates and 1% less depth.

## Where the depth was going

Before this model our circuits had fewer gates than Qiskit's but were 12% deeper. That gap was not spread evenly. It was all in one family:

| Family | Mixed starts depth | Qiskit depth |
|---|---:|---:|
| GHZ, chain | 504 | 498 |
| GHZ, fan-out | 684 | 920 |
| Bernstein-Vazirani | 682 | 934 |
| All pairs (QFT pattern) | 6,472 | 3,269 |
| QAOA, 3-regular | 277 | 1,718 |
| Random | 2,209 | 2,306 |

Everywhere except all pairs, our circuits were already as shallow as Qiskit's or shallower, by a factor of six on QAOA. On all pairs they were twice as deep.

## How it works

Two changes, both about time.

### 1. A router that knows what time it is

The router keeps a clock for every physical qubit: the layer in which that qubit's last two-qubit gate finishes. A SWAP cannot start until both of its qubits are free. So of two SWAPs that are equally good for the distances, the one on qubits that have been idle starts sooner and runs alongside the others, and the one on busy qubits has to wait and makes the circuit longer.

Each layer a SWAP would start later than the earliest candidate adds 0.01 to its score. That is small enough to act only between SWAPs that are otherwise nearly equal. The lateness is capped, so that a long wait cannot outweigh the merge bonus:

| Setting | Lateness counted up to |
|---|---:|
| Plain | Not counted |
| Light | 12 layers |
| Strong | 30 layers |

The cap matters. A first version with no cap made Bernstein-Vazirani three times larger (3,165 gates against 1,070), because after a long run of gates the lateness penalty grew bigger than the merge bonus and the router stopped making the SWAPs that merge.

### 2. Choosing on gates and depth together

The model makes exactly the tries of the mixed starts model, from the same starting placements. The final passes take turns: plain, light, strong, plain, and so on.

It then keeps the try with the lowest value of

```text
gates + 0.5 × depth
```

So a try with ten more gates wins if it is more than twenty layers shallower.

## Results

1.5% more two-qubit gates than mixed starts and 12% less depth, in about the same compile time (88.3 s against 84.4 s).

| Family | Mixed starts (gates / depth) | Depth-aware (gates / depth) | Qiskit (gates / depth) |
|---|---:|---:|---:|
| GHZ, chain | 615 / 504 | 615 / 504 | 532 / 498 |
| GHZ, fan-out | 708 / 684 | 708 / 684 | 948 / 920 |
| Bernstein-Vazirani | 720 / 682 | 720 / 682 | 957 / 934 |
| All pairs (QFT pattern) | 19,875 / 6,472 | 20,185 / 5,658 | 19,401 / 3,269 |
| QAOA, 3-regular | 1,683 / 277 | 1,689 / 246 | 2,237 / 1,718 |
| Random | 10,432 / 2,209 | 10,636 / 1,777 | 11,557 / 2,306 |
| **Total** | **34,033 / 10,828** | **34,553 / 9,551** | **35,632 / 9,645** |

**Where it changed things.** All pairs and random. The three families built around one busy qubit did not move at all: their SWAPs follow that qubit, and there is nothing to run them alongside.

**Against Qiskit, case by case.** On gates it wins 43, ties 15 and loses 8, the same as mixed starts. On depth it wins 41, ties 15 and loses 10.

**What it does not fix.** All pairs on grid and heavy-hex chips is still far deeper than Qiskit's version:

| All pairs, 64 qubits | Depth-aware (gates / depth) | Qiskit (gates / depth) |
|---|---:|---:|
| Line | 3,969 / 248 | 4,175 / 444 |
| Grid | 4,851 / 1,944 | 5,663 / 1,010 |
| Heavy-hex | 7,107 / 2,269 | 5,237 / 756 |

The total is level with Qiskit only because we are so much shallower on QAOA. On this family, on two-dimensional chips, Qiskit routes many pairs at once and we still work through them more or less one at a time.

## On circuits it was not tuned on

110 held-out random circuits:

| | Two-qubit gates | Depth |
|---|---:|---:|
| Mixed starts | 103,843 | 19,757 |
| **Depth-aware** | **104,259** | **17,551** |
| Qiskit | 110,200 | 21,067 |
| TKET | 171,570 | 48,471 |

Here the trade is better than on the suite: 0.4% more gates than mixed starts for 11% less depth. Against Qiskit that is 5% fewer gates and 17% less depth, and it is shallower than Qiskit on 83 of the 110 circuits.

## Choosing the settings

### How strong the router's preference should be

One try, with the weight and the cap varied:

| Weight, cap | Suite (gates / depth) | Held-out (gates / depth) |
|---|---:|---:|
| Off | 38,000 / 12,025 | 119,356 / 27,382 |
| 0.01, cap 6 | 38,260 / 11,354 | 116,140 / 23,374 |
| 0.01, cap 12 | 38,517 / 11,460 | 114,903 / 21,473 |
| 0.01, cap 30 | 38,562 / 10,226 | 115,343 / 20,124 |
| 0.01, no cap | 41,418 / 9,407 | 115,391 / 16,371 |
| 0.1, cap 12 | 39,926 / 10,049 | 119,463 / 18,732 |
| 0.1, no cap | 58,072 / 9,015 | 127,561 / 13,199 |

On random circuits a light preference is a gain on both counts: fewer gates and much less depth. On the structured circuits of the suite it costs gates. More weight buys more depth and costs many more gates.

### Which tries, and how to choose

Every try of the mixed starts model was run all three ways, and different mixes and selection rules compared. All of these use the same number of tries:

| Final passes | Rule | Suite (gates / depth) | Held-out (gates / depth) |
|---|---|---:|---:|
| All plain | Fewest gates | 34,033 / 10,846 | 103,843 / 19,757 |
| All plain | Gates + 0.5 × depth | 34,277 / 10,005 | 103,940 / 19,269 |
| Plain and light in turn | Gates + 0.5 × depth | 34,479 / 9,775 | 103,935 / 18,732 |
| **Plain, light, strong in turn** | **Gates + 0.5 × depth** | **34,553 / 9,551** | **104,259 / 17,551** |
| Plain, light, strong in turn | Fewest gates | 34,511 / 9,691 | 103,916 / 18,793 |

Changing the rule alone, with no change to the router, is worth 8% of depth for 0.7% more gates. The depth-aware passes add the rest.

Running every try all three ways and choosing from all of them does better still (34,141 gates at depth 9,562), but it triples the number of final passes, so it was left out.

## The weight is a judgement

How many gates a layer of depth is worth depends on the machine: how often its two-qubit gates fail against how fast its idle qubits lose their state. The 0.5 here is not derived from any chip. It was chosen because it brings the depth level with Qiskit's for a small cost in gates. On a real device the right figure should come from that device's error rates.

## Checking it is right

- All 130 benchmark and held-out circuits of up to 16 qubits were simulated, and each output gave the same result as its input.
- The tests check that the depth-aware router does produce shallower circuits, and check the model's output against the exact matrix on small circuits.

## Code

The `depth_weight` and `depth_cap` settings in [qubit_router.py](../../src/quebit/qubit_router.py) and the model `shallow` in [models.py](../../src/quebit/models.py). The experiments are [depth.py](../../experiments/depth.py) and [depth_tries.py](../../experiments/depth_tries.py).
