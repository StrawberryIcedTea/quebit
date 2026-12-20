---
summary: Writes a SWAP and the gate beside it as two CX instead of four, and steers the router towards SWAPs that can be merged.
order: 6
---

# SWAP merging

**Key:** `swapmerge` · **Result:** 46,558 two-qubit gates, depth 14,653, 11.8 s

Every earlier model treats a SWAP as a fixed cost of three CX. This one uses the fact that a SWAP sitting right next to a gate on the same two qubits is much cheaper than that.

It is the [round-trip model](roundtrip.md) with two changes: a new pass that merges SWAPs, and a router that knows the pass exists.

## The idea

A SWAP is built from three CX gates. If the gate just before it is a CX on the same two qubits, the first of those three cancels against it:

```text
cx a,b                     the gate
cx a,b  cx b,a  cx a,b     the SWAP, written out

The first two are the same gate twice, which does nothing. What is left:

cx b,a  cx a,b             two CX for the gate and the SWAP together
```

So a gate plus a SWAP costs 2 two-qubit gates instead of 4. The same holds for a CZ, where the pair becomes two CX with a Hadamard on each side:

| Gate and SWAP on the same pair | Written as | Two-qubit gates |
|---|---|---:|
| `cx a,b` then SWAP | `cx b,a` `cx a,b` | 2 |
| SWAP then `cx a,b` | `cx a,b` `cx b,a` | 2 |
| `cz a,b` and SWAP, either order | `h a` `cx a,b` `cx b,a` `h b` | 2 |

Put another way: a SWAP on its own adds three two-qubit gates, and a merged SWAP adds one.

## How it works

The placement search is the round-trip model's, unchanged. Two things differ after that.

### 1. The router prefers SWAPs that can merge

The final routing pass is the [per-qubit router](perqubit.md) with one addition. When it scores a candidate SWAP, it checks whether the last two-qubit gate on both of those physical qubits was the same CX or CZ. If so, the SWAP can merge, and 0.5 is taken off its score.

The score is measured in qubit distance, so 0.5 is half of one step closer. It is enough to choose a merging SWAP over an equally good one that cannot merge, and not enough to choose it over a SWAP that is clearly better for the distances.

### 2. The merge pass

This replaces the "expand SWAPs" pass. For every SWAP it looks at what sits beside it on its two qubits:

- If that is a CX or CZ on the same pair, the two are replaced by the merged form above.
- Otherwise the SWAP is written out as three CX, as before.

Single-qubit gates in between do not get in the way. A single-qubit gate before a SWAP is the same as that gate on the other qubit after the SWAP, so the pass moves them to the far side:

```text
cx 0,1   t 0   swap 0,1      becomes      cx 1,0   cx 0,1   t 1
```

A gate merges with at most one SWAP, and a SWAP with at most one gate.

## Results

22% fewer two-qubit gates than the round-trip model, and 16% less depth, in about the same compile time.

| Family | Round-trip | SWAP merging | Change |
|---|---:|---:|---:|
| GHZ, chain | 668 | 654 | −2% |
| GHZ, fan-out | 1,156 | 1,158 | 0% |
| Bernstein-Vazirani | 1,736 | 1,454 | −16% |
| All pairs (QFT pattern) | 38,105 | 26,386 | −31% |
| QAOA, 3-regular | 2,577 | 2,482 | −4% |
| Random | 15,082 | 14,424 | −4% |
| **Total** | **59,324** | **46,558** | **−22%** |

**Where it helps most.** All pairs. Every pair of qubits there shares exactly one gate, so once a gate has run its two qubits have no more business with each other, and swapping them straight away is usually a good move. That is exactly the pattern that merges.

On a line chip the result is now as good as this approach can get. The 64-qubit circuit has 2,016 gates and comes out at 4,031, two per gate, which beats Qiskit's 4,175.

| All pairs, 64 qubits | Round-trip | SWAP merging | TKET | Qiskit |
|---|---:|---:|---:|---:|
| Line | 8,052 | **4,031** | 6,350 | 4,175 |
| Grid | 8,766 | 7,212 | 6,187 | **5,663** |
| Heavy-hex | 13,167 | 10,041 | 10,830 | **5,237** |

**Where it helps least.** GHZ fan-out and GHZ chain. Their SWAPs are mostly there to carry a qubit across the chip, and a qubit in transit is not next to a gate it has just run.

**Against the reference tools.** 32% fewer gates than TKET (68,723). Qiskit is at 35,632, so the gap is now a factor of 1.31, down from 1.66.

## What each part contributes

| Version | Two-qubit gates | SWAPs added |
|---|---:|---:|
| Round-trip model | 59,324 | 16,373 |
| + merge pass, routing unchanged | 51,010 | 16,373 |
| + router prefers SWAPs that can merge | **46,558** | 15,783 |

The pass alone is worth 14% and changes nothing about the routing: about a quarter of the SWAPs the router was already adding happened to sit beside a gate. Teaching the router to look for that is worth another 9%.

## Choosing the bonus

The bonus was tried at eleven values, and in two ways: in every routing pass including the placement search, or only in the final pass.

| Bonus | Final pass only | Every pass |
|---:|---:|---:|
| 0 | 51,010 | 51,010 |
| 0.01 | 48,013 | 46,582 |
| 0.25 | 47,865 | 46,436 |
| 0.5 | **46,558** | 49,343 |
| 0.75 | 47,225 | 48,675 |
| 1.0 | 46,604 | 47,993 |
| 1.25 | 46,813 | 46,307 |
| 1.5 | 45,024 | 48,226 |
| 2.0 | 47,124 | 51,047 |
| 3.0 | 49,111 | 53,032 |

Three things came out of this:

- **Any bonus helps, and the exact value hardly matters.** Even 0.01, which only breaks ties, gets most of the gain. From 0.5 to 1.5 the totals move up and down with no pattern, which is noise from the router taking a different path, so 0.5 was picked as a round value on the flat part, not as the lowest cell.
- **Too much hurts.** At 3.0 the router starts making SWAPs because they are cheap, not because they are useful.
- **The bonus must stay out of the placement search.** Used in every pass, the totals look similar, but QAOA more than doubles (2,529 to about 5,600) and GHZ chain gets 19% worse, at every value. Those two families depend on the round trips finding a near-perfect placement, and the bonus disturbs that search. In the final pass only, no family gets worse by more than 1%.

## A caveat about the bonus

The gain from the bonus comes almost entirely from all pairs. On 110 random circuits that were not used for any tuning, the merge pass alone saved 1.5%, and adding the bonus gave back 0.9% of that.

| 110 held-out random circuits | Two-qubit gates |
|---|---:|
| Round-trip model | 136,178 |
| + merge pass | 134,082 |
| + bonus of 0.5 in the final pass | 135,272 |

So the pass is a safe gain everywhere, and the bonus is a large gain on circuits shaped like all pairs and roughly neutral elsewhere. A random circuit rarely runs a gate and then wants those two qubits apart.

## Checking it is right

Rewriting gates is riskier than adding SWAPs, so this model is checked more heavily than the earlier ones.

- The merge pass was compared against the exact matrix of the original on 3,000 random small circuits, with no differences.
- The model's output was simulated for every benchmark and held-out circuit of up to 16 qubits, 130 in all, and each one gave the same result as its input.
- The project's tests now include the matrix check, so it runs without the unfinished simulator.

## What came next

The [commuting gates model](commute.md) keeps both changes and lets the router run gates in a better order.

## Code

`merge_swaps` in [compiler.py](../../src/quebit/compiler.py), the `merge_bonus` setting in [qubit_router.py](../../src/quebit/qubit_router.py), and the model `swapmerge` in [models.py](../../src/quebit/models.py). The experiment is [swap_merge.py](../../experiments/swap_merge.py).
