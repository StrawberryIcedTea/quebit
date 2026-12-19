---
summary: Ways of choosing where the qubits start, from formulas to random starts to routing the circuit backwards.
order: 2
---

# Choosing a starting placement

Every model up to the [per-qubit router](../models/perqubit.md) starts with program qubit `i` on physical qubit `i`. This page records the attempts to choose a better start. The winner became the [round-trip model](../models/roundtrip.md).

All routing here uses the per-qubit router with its final settings (1 gate per qubit, weight 0.25). All figures are two-qubit gates after the full pipeline, totalled over the 66 benchmark circuits.

## Summary

| Starting placement | Routing passes | Two-qubit gates |
|---|---:|---:|
| Default (qubit `i` on physical qubit `i`) | 1 | 70,550 |
| One random placement | 1 | 110,015 |
| Greedy build | 1 | 93,851 |
| Greedy build + exchange | 1 | 84,703 |
| Default + exchange | 1 | 66,343 |
| Best of 12 random placements, each with 1 round trip | 36 | 64,237 |
| Default + 1 round trip | 3 | 62,349 |
| Default + 2 round trips | 5 | 59,824 |
| **Default + exchange + 2 round trips** (the model) | 5 | **59,324** |
| Better of two different starts, 2 round trips each | 10 | 57,904 |

## Does the cost formula predict the result?

A placement can be given a **cost** without routing anything: for every pair of qubits that share gates, the number of shared gates times the distance between them, added up. If a low cost reliably meant few gates after routing, a good placement could be calculated directly.

To test that, each circuit was routed from 17 different placements (the calculated ones on this page plus 12 random ones), and the placements were ranked twice: once by cost and once by the gate count after routing. A rank correlation of 1 means the two rankings agree exactly, and 0 means they are unrelated.

| Family | Rank correlation |
|---|---:|
| GHZ, chain | 0.79 |
| QAOA, 3-regular | 0.68 |
| Random | 0.55 |
| GHZ, fan-out | 0.29 |
| All pairs (QFT pattern) | 0.28 |
| Bernstein-Vazirani | 0.27 |
| **All circuits** | **0.51** |

Ten circuits are left out of these averages: every placement gave them the same gate count, so there is nothing to rank.

The cost is a rough guide and no more. It works for circuits shaped like a chain and fails where one qubit talks to all the others, because there the order in which the gates arrive matters more than the average distance.

Counting early gates more heavily than late ones raised the overall figure only slightly, to 0.55.

## Calculated placements

### Greedy build

Put the busiest qubit on the best-connected, most central physical qubit. Then, one at a time, place the qubit that interacts most with those already placed, as close to them as possible.

Result: **93,851**, much worse than the default's 70,550.

### Improve by exchange

Start from a placement and exchange pairs of qubits whenever that lowers the cost, until no exchange helps.

| Start | After exchange |
|---|---:|
| Greedy build | 84,703 |
| Greedy build, early gates weighted | 88,458 |
| Default | **66,343** |

Exchange from the default is the only calculated placement that beat the default. This was a surprise: the "clever" greedy start is a worse place to begin than doing nothing. Part of the reason is the benchmark itself, covered under [the shuffled suite](#the-shuffled-suite) below.

## Random starts

Qiskit tries several random starting placements and keeps the best. The same was tried here with 12 random placements per circuit.

| Method | Two-qubit gates |
|---|---:|
| One random placement | 110,015 |
| Best of 12 random placements | 98,838 |
| One random placement + 1 round trip | 71,217 |
| Best of 12, each with 1 round trip | 64,237 |

A random placement on its own is far worse than the default. One round trip repairs almost all of the damage, bringing a random start to within 1% of the default with no trip. But even the best of 12 repaired random starts (64,237, for 36 routing passes) loses to two round trips from the default (59,824, for 5 passes).

## Round trips

A round trip routes the circuit forwards, then routes the reversed circuit from where the forward pass ended. The placement at the end is the new start. The [model page](../models/roundtrip.md#why-routing-backwards-works) explains why this works.

| Start | Trips | Routing passes | Two-qubit gates |
|---|---:|---:|---:|
| Default | 0 | 1 | 70,550 |
| Default | 1 | 3 | 62,349 |
| Default | 2 | 5 | 59,824 |
| Default | 3 | 7 | 60,563 |
| Default + exchange | 2 | 5 | **59,324** |
| Greedy + exchange | 1 | 3 | 81,607 |
| Greedy + exchange | 2 | 5 | 71,854 |

The first trip gives the largest gain and the second a smaller one. The third makes the result slightly worse, so two is the setting used.

Round trips improve whatever they start from, but they do not erase a bad start: the greedy placement is still 12,000 gates behind after two trips.

## Starting from two ends and taking the mean

One idea was to begin from two opposite starting points, run a trip from each, average the two resulting placements, and run a third trip from the average.

Two versions were tried.

**Two ends of the chip.** One trip from the default placement and one from its mirror image (qubit `i` on the last physical qubit, counting down).

| Step | Routing passes | Two-qubit gates |
|---|---:|---:|
| Default + 1 trip | 3 | 62,349 |
| Mirrored + 1 trip | 3 | 64,069 |
| Mean of the two results, no further trip | 5 | 95,744 |
| Mean of the two, + 1 trip (3 trips in all) | 7 | 73,206 |
| Simply keep the better of the two trips | 6 | 60,468 |

**Two ends of the circuit.** Route forwards from the default and, separately, backwards from the default, then average where the two end.

| Step | Routing passes | Two-qubit gates |
|---|---:|---:|
| Where the backward pass ends | 2 | 64,631 |
| Mean of the forward and backward ends | 3 | 69,963 |

The mean was worse than either of the placements it was made from, in both versions. A placement is an arrangement, not a quantity. Two good arrangements can put the same group of qubits in different corners of the chip, and a point halfway between them puts those qubits in neither corner and scatters the group.

Keeping the better of the two trips does work (60,468), but two trips from a single start is better and cheaper (59,824 for 5 passes).

## Can a circuit fit with no SWAPs at all?

For some circuits there is a placement where every pair of qubits that share a gate are neighbours. Then no SWAP is needed. A search for such an exact fit was run on every case.

| Outcome | Cases |
|---|---:|
| Exact fit found | 8 |
| Proved that no exact fit exists | 9 |
| Impossible: a qubit has more partners than any physical qubit has neighbours | 48 |
| Search gave up | 1 |

The eight fits are all GHZ chain circuits on line and grid chips, where the chain can be laid along the chip like a snake. For most circuits the question is settled by counting: a qubit that needs to interact with ten others cannot have them all as neighbours on a chip where no qubit has more than four.

An exact fit is worth looking for first because it is cheap to rule out, but it only helps a small class of circuits.

## The shuffled suite

The benchmark circuits are built so that qubit `i` mostly interacts with qubit `i+1`. On a line or grid chip the default placement already puts those two next to each other, so the default gets a head start it would not get on an arbitrary circuit.

To remove that advantage, the same 66 circuits were run again with the qubit numbers scrambled. The circuits are identical apart from the names.

| Starting placement | Standard suite | Shuffled suite |
|---|---:|---:|
| Default | 70,550 | 115,705 |
| Greedy + exchange | 84,703 | 108,131 |
| Default + 1 round trip | 62,349 | 73,588 |
| Default + 2 round trips | 59,824 | 70,773 |
| Default + 3 round trips | 60,563 | 69,793 |
| Greedy + exchange + 2 round trips | 71,854 | 69,409 |
| **Default + exchange + 2 round trips** (the model) | **59,324** | **68,584** |
| Better of two different starts, 2 round trips each | 57,904 | 64,574 |
| TKET | 68,723 | 68,406 |
| Qiskit | 35,632 | 38,395 |

What this shows:

- **The default placement was lucky.** Without the friendly numbering it goes from 70,550 to 115,705.
- **The reference tools do not care.** TKET and Qiskit barely move, because they never relied on the numbering.
- **Round trips hold up.** The model loses 16% on the shuffled circuits and finishes level with TKET (68,584 against 68,406).
- **The greedy start is no longer worse.** On shuffled circuits it is about as good a starting point as the default once two round trips have run.

The honest comparison with TKET is therefore "about level" on arbitrary circuits, and "14% ahead" on circuits whose numbering suits the chip.

## An option not taken

Running two round trips from the default and two from the greedy placement, then keeping the better result, scored 57,904 on the standard suite and 64,574 on the shuffled one. That is the best figure on this page. It needs ten routing passes instead of five, so it was left out of the model, but it is the obvious next thing to add if compile time matters less than gate count.

## Code

[placement.py](../../experiments/placement.py) and [placement2.py](../../experiments/placement2.py). The tools that made it into the compiler are in [src/quebit/placement.py](../../src/quebit/placement.py), and the raw results for every circuit are in [experiments/results](../../experiments/results).
