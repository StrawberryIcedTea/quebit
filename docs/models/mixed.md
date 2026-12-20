---
summary: Best of many tries from different kinds of starting placement, with more tries for small circuits.
order: 9
---

# Mixed starts

**Key:** `mixed` · **Result:** 34,033 two-qubit gates, depth 10,828, 84.4 s

The current best model on gate count, and the slowest of ours. The [best-of-8 model](tries.md) makes all of its tries from one kind of starting placement. This one tries several kinds, and gives small circuits more tries.

## The problem it fixes

Every model since [round-trip placement](roundtrip.md) finds its starting placement the same way: improve the default layout by exchange, then route there and back twice, in written order. That search was built for an older router. It does not know that the final pass now merges SWAPs and reorders commuting gates, and for some circuits it chooses a placement the final pass does badly from.

Bernstein-Vazirani on a line shows it. Every qubit has one gate with the same helper qubit.

```text
Helper at the end of the line (the default layout):

  do the gate with its neighbour, swap past it, do the next gate, swap, ...
  every SWAP follows a gate on the same pair, so every SWAP merges.     13 gates

Helper in the middle (what the search chooses):

  sweep to one end the same way, then walk all the way back
  past qubits that are already finished. Those SWAPs merge with nothing.   22 gates
```

The search put the helper in the middle because that is the best place when a SWAP always costs three gates. With merging, starting at an end is better. Qiskit gets 12.

Trying to fix the search itself had already failed twice: using the merge bonus or the commuting rule inside the search made other families much worse. So this model does not pick one search. It runs several and lets the final result decide.

## How it works

A final routing pass costs one pass. A placement search costs four. The model makes these tries and keeps the one with the fewest two-qubit gates:

| Starting placement | Passes to find it | Final passes from it |
|---|---:|---:|
| The usual search, ties broken the fixed way | 4 | 4 |
| The usual search, ties broken at random | 4 | 4 |
| The default layout as it is, no search | 0 | 1 |
| A search from the default layout back to front | 4 | 2 |
| A search that reorders commuting gates, random ties | 4 | 2 |

The first two rows are exactly the eight tries of the best-of-8 model, with the same seeds. So this model contains that one, and can never be worse than it on any circuit.

That is 13 tries in 29 routing passes for a large circuit.

### More tries for small circuits

A try on an 8-qubit circuit takes a few milliseconds, so there is no reason to stop at 13. The last row, and from the second round the second row too, are repeated with new random seeds on smaller chips:

| Qubits on the chip | Rounds | Tries | Routing passes |
|---|---:|---:|---:|
| More than 40 | 1 | 13 | 29 |
| 21 to 40 | 2 | 19 | 43 |
| 11 to 20 | 4 | 31 | 71 |
| 10 or fewer | 8 | 55 | 127 |

Even with 55 tries, all twelve 8-qubit benchmark circuits compile in 0.8 seconds between them. The 64-qubit ones take 66 seconds.

## Results

3.5% fewer two-qubit gates than the best-of-8 model, better on 40 of the 66 circuits and worse on none. It takes twice as long.

| Family | Best of 8 tries | Mixed starts | Change | Qiskit |
|---|---:|---:|---:|---:|
| GHZ, chain | 654 | 615 | −6% | **532** |
| GHZ, fan-out | 733 | **708** | −3% | 948 |
| Bernstein-Vazirani | 888 | **720** | −19% | 957 |
| All pairs (QFT pattern) | 20,402 | 19,875 | −3% | **19,401** |
| QAOA, 3-regular | 1,856 | **1,683** | −9% | 2,237 |
| Random | 10,749 | **10,432** | −3% | 11,557 |
| **Total** | **35,282** | **34,033** | **−3.5%** | 35,632 |

**Against Qiskit.** 4% fewer gates in total. Case by case it wins 43, ties 15 and loses 8, where the best-of-8 model lost 18. It is now ahead at every circuit size:

| Qubits | Mixed starts | Qiskit |
|---:|---:|---:|
| 8 | **340** | 389 |
| 16 | **1,596** | 1,825 |
| 32 | **6,355** | 6,754 |
| 64 | **25,742** | 26,664 |

**Against TKET.** Half the gates (34,033 against 68,723). It wins 57 cases, ties 7 and loses 2.

**Where Qiskit still wins.** Five of the eight losses are on the heavy-hex chip, and one of them is most of the remaining gap:

| Case | Mixed starts | Qiskit |
|---|---:|---:|
| All pairs, 64 qubits, heavy-hex | 6,886 | 5,237 |
| All pairs, 32 qubits, heavy-hex | 1,357 | 1,246 |
| GHZ chain, 64 qubits, heavy-hex | 238 | 185 |
| GHZ chain, 32 qubits, heavy-hex | 129 | 87 |
| Random, 64 qubits, grid | 1,197 | 1,172 |
| Random, 16 qubits, heavy-hex | 192 | 177 |
| Random, 8 qubits, grid | 51 | 47 |
| All pairs, 8 qubits, grid | 44 | 42 |

## On circuits it was not tuned on

220 new random circuits, 20 per size and chip:

| Qubits | Circuits | Mixed starts | Qiskit | Difference | Circuits won |
|---:|---:|---:|---:|---:|---:|
| 8 | 40 | 1,949 | 2,030 | 4% fewer | 23 |
| 16 | 60 | 10,741 | 11,095 | 3% fewer | 36 |
| 32 | 60 | 39,906 | 42,590 | 6% fewer | 50 |
| 64 | 60 | 152,613 | 163,015 | 6% fewer | 58 |
| **All** | **220** | **205,209** | **218,730** | **6% fewer** | **167** |

This is the step that fixed small circuits. The best-of-8 model used 7% more gates than Qiskit at 8 qubits and 3% more at 16. This one is ahead at both.

## The cost, and how fair the comparison is

- **Compile time has doubled again.** 84.4 s for the suite, against 42.9 s for the best-of-8 model and 11.8 s for a single try. Qiskit takes about 30 s for its five seeds. Most of our time goes on the eighteen 64-qubit circuits.
- **Qiskit gets 5 tries and this model gets 13 to 55.** More seeds would improve Qiskit's figure too, and it was not given them.
- **Depth did not improve.** 10,828 against 10,688 for the best-of-8 model, and 9,645 for Qiskit. The model picks on gate count alone, so a try with one gate fewer wins even if it is deeper.
- **The suite was used for tuning.** The held-out table is the fairer test.

## What was measured

Eight final passes were run from each of eleven starting placements, for every circuit. Best of the first four final passes from each:

| Starting placement | Suite | 110 held-out random circuits |
|---|---:|---:|
| Default layout, no search | 44,212 | 153,758 |
| Default, improved by exchange, no search | 39,590 | 122,660 |
| The usual search, fixed ties | 37,387 | 110,242 |
| The usual search, random ties (3 seeds) | 35,907 to 36,644 | 108,534 to 109,184 |
| A search that reorders commuting gates, fixed ties | 43,865 | 113,758 |
| The same with random ties (2 seeds) | 41,783 to 42,970 | 108,233 to 108,888 |
| A search from the default, without the exchange step | 37,286 | 114,076 |
| A search from the mirrored default | 36,849 | 112,168 |

No single kind comes close to the usual search on its own. They earn their place by being best on the circuits where the usual search is worst:

| Best of 2 final passes | Usual search | Default, no search | Commuting search | Mirrored search |
|---|---:|---:|---:|---:|
| Bernstein-Vazirani | 1,059 | 800 | **774** | 775 |
| GHZ, fan-out | 862 | 798 | **793** | 812 |
| QAOA, 3-regular | 1,947 | 4,417 | **1,910** | 2,041 |
| GHZ, chain | **654** | 1,507 | **654** | 718 |

The default layout is terrible for QAOA and good for Bernstein-Vazirani. Taking the best of several kinds gets the good half of each.

Two kinds were measured and left out: exchange without a search, and a search without exchange. Exchange alone saved only about 20 more gates once the others were in. The search without exchange beats the usual search on Bernstein-Vazirani and fan-out, as the default layout does, but it was not measured in combination with the others, so it may still be worth adding.

## What came next

The [depth-aware model](shallow.md) makes the same tries but takes depth into account, in the router and in choosing which try to keep. The [fitted starts model](fitted.md) adds two tries that start from a layout built from the circuit.

## Checking it is right

- All 130 benchmark and held-out circuits of up to 16 qubits were simulated, and each output gave the same result as its input.
- The tests check the output against the exact matrix on small circuits, and that it is never worse than the best-of-8 model.

## Code

The model `mixed` and `mixed_rounds` in [models.py](../../src/quebit/models.py). The experiment is [portfolio.py](../../experiments/portfolio.py).
