---
summary: Scores each SWAP only against the gates it can actually affect, the next gates of the two qubits it moves.
order: 4
---

# Per-qubit router

**Key:** `perqubit` · **Result:** 70,550 two-qubit gates, depth 20,492, 3.1 s

A SWAP moves exactly two qubits. Every other qubit stays where it is. So the only upcoming gates a SWAP can help or hurt are the gates on those two qubits.

The chunk router ignores this. It scores a SWAP against the next 20 gates of the whole circuit, and most of those gates do not involve either qubit being moved. This router only looks at the gates that matter for the SWAP in question.

## How it works

Program qubit `i` starts on physical qubit `i`. The loop is the same as the chunk router's: run what can run, score the candidate SWAPs, do the best one, repeat. Only the scoring is different.

For each candidate SWAP:

1. Take the two program qubits the SWAP would move.
2. For each of them, find its **next** two-qubit gate that is not already blocked. That gives at most two "later" gates.
3. Score the SWAP by how much closer or further it brings the qubit pairs:

   ```text
   score = change in distance for the blocked gates
         + 0.25 × change in distance for the later gates
   ```

A negative score means the SWAP brings qubits together. The lowest score wins.

```text
Candidate: SWAP between the physical qubits holding q3 and q7

  Blocked now:        CX q3, q9        this SWAP brings them 1 closer   -1
  Next gate of q3:    CZ q3, q5        1 further apart                  +1
  Next gate of q7:    CX q7, q2        1 closer                         -1

  score = -1 + 0.25 × (+1 - 1) = -1
```

Each candidate gets its own short list of later gates. Two different SWAPs are judged against different gates, because they move different qubits.

The same two safety rules apply as in the chunk router: never undo the SWAP just made, and fall back to the naive walk if the scoring stops making progress.

## Results

A single pass beats every chunk-based model, and it is faster than all of them.

| Family | Naive | Chunk of 20 | Adaptive | Per-qubit |
|---|---:|---:|---:|---:|
| GHZ, chain | 1,136 | 1,211 | 954 | 1,489 |
| GHZ, fan-out | 1,527 | 1,553 | 1,291 | 1,240 |
| Bernstein-Vazirani | 21,842 | 3,392 | 2,294 | 2,129 |
| All pairs (QFT pattern) | 66,917 | 74,912 | 56,420 | 41,231 |
| QAOA, 3-regular | 9,351 | 5,526 | 4,695 | 5,262 |
| Random | 26,202 | 19,766 | 18,044 | 19,199 |
| **Total** | **126,975** | **106,360** | **83,698** | **70,550** |

**Where it wins.** All pairs falls from 56,420 to 41,231. This is the family where the chunk's unrelated gates did the most damage.

**Where it loses.** GHZ chain, QAOA and random are worse than adaptive. Looking only one gate ahead per qubit is short-sighted on circuits with a clear long-range pattern. The [round-trip model](roundtrip.md) fixes most of this by choosing a better starting placement.

## Choosing the settings

Two numbers control the router: how many later gates to take per qubit, and how much weight they get. All 18 combinations were measured.

| Gates per qubit | Weight 0.25 | Weight 0.5 | Weight 1.0 |
|---:|---:|---:|---:|
| 1 | **70,550** | 74,918 | 82,674 |
| 2 | 71,004 | 73,014 | 92,044 |
| 3 | 70,800 | 76,348 | 97,053 |
| 4 | 72,000 | 84,290 | 109,855 |
| 5 | 75,414 | 91,237 | 119,520 |
| 6 | 78,140 | 96,996 | 129,186 |

Two patterns stand out:

- **Less is more.** More gates per qubit makes things worse at every weight. A gate five steps into a qubit's future will probably see that qubit move again before it runs, so its current distance says little.
- **Later gates should count for little.** At weight 1.0, where later gates count as much as blocked ones, the router is as bad as naive by six gates per qubit.

The first recorded version used 2 gates at weight 0.5 and scored 73,014. The sweep moved it to 1 gate at weight 0.25.

## Limiting by layers instead

The router can also choose later gates by time: take every upcoming gate on the two qubits that falls within a set number of layers of the blocked gates. Measured with no limit on the count:

| Layers ahead | Weight 0.25 | Weight 0.5 |
|---:|---:|---:|
| 2 | 92,623 | 86,723 |
| 4 | 76,673 | 81,987 |
| 8 | 80,690 | 94,658 |
| 16 | 93,214 | 113,891 |

None of these beats the plain "next 1 gate" rule, so the model does not use the layer limit. These eight figures were measured while writing this page and are not in the saved experiment results.

## What we learned

What a router looks at matters more than how much it looks at. One relevant gate per qubit beats 20 gates picked by position in the circuit.

The remaining weakness is the starting point. This router still begins with program qubit `i` on physical qubit `i`, whatever the circuit looks like.

## Code

`route_per_qubit` in [qubit_router.py](../../src/quebit/qubit_router.py). The settings are `PER_QUBIT` in [models.py](../../src/quebit/models.py), and the sweep is in [chunk_experiments.py](../../experiments/chunk_experiments.py).
