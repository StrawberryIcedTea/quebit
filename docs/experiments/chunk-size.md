---
summary: Can the right chunk size be found or predicted? Six ways of choosing it, measured on all 66 circuits.
order: 1
---

# Choosing a chunk size

The [chunk router](../models/chunk.md) scores each SWAP against the next N two-qubit gates. The first version used N = 20, picked by hand. This page records every attempt to choose N better.

**The short answer:** no rule for choosing a chunk size came close to the [per-qubit router](../models/perqubit.md), which does not use a chunk at all. Chunks were dropped.

All figures are two-qubit gates after the full pipeline, totalled over the 66 benchmark circuits.

## Summary

| Method | Two-qubit gates | Routing runs per circuit |
|---|---:|---:|
| Naive router, no chunk | 126,975 | 1 |
| Fixed chunk of 20 | 106,360 | 1 |
| Random size at every decision | 96,196 to 98,900 | 1 |
| Best single fixed size (120) | 91,980 | 1 |
| Size from the number of blocked gates (×20) | 88,859 | 1 |
| Size re-chosen every 50 gates | 85,101 | About 6 |
| Best of 6 sizes per circuit (the [adaptive](../models/adaptive.md) model) | 83,698 | 6 |
| Best of 38 sizes per circuit | 78,676 | 39 |
| Chunk built from the blocked qubits | 71,616 | 1 |
| Per-qubit router, for comparison | 70,550 | 1 |

## One fixed size for everything

Every circuit was routed with 38 different chunk sizes from 1 to 160.

| Chunk size | Two-qubit gates | | Chunk size | Two-qubit gates |
|---:|---:|---|---:|---:|
| 1 | 238,504 | | 30 | 105,152 |
| 2 | 188,389 | | 40 | 99,744 |
| 3 | 186,033 | | 50 | 99,255 |
| 4 | 112,551 | | 60 | 100,804 |
| 5 | 111,966 | | 70 | 98,346 |
| 6 | 107,265 | | 80 | 100,105 |
| 10 | 115,773 | | 100 | 96,335 |
| 15 | 110,818 | | 120 | **91,980** |
| 20 | 106,360 | | 160 | 185,712 |

Three things to notice:

- **20 was not a good guess.** The best single size is 120, at 91,980.
- **Very small chunks are worse than no chunk.** Sizes 1 to 3 do far worse than the naive router's 126,975.
- **The curve is not smooth.** 6 is better than 10, 70 is better than 60 and 80, and 160 collapses. A single SWAP chosen differently early on changes everything after it, so nearby sizes can give very different results.

## The best size for each circuit

If the best of the 38 sizes is picked separately for every circuit, with the naive router as a 39th option, the total is **78,676**. That is the limit for any method that picks one chunk size per circuit from these sizes.

The best size is different from circuit to circuit. On the 58 circuits where the size makes any difference, the winning size ranged from 2 to 160, with no size winning a majority.

| Circuit | Naive | Size 5 | Size 20 | Size 80 | Size 160 |
|---|---:|---:|---:|---:|---:|
| Bernstein-Vazirani, 64 qubits, grid | 1,932 | **405** | 456 | 750 | 750 |
| Random, 64 qubits, line | 12,544 | 13,811 | 9,571 | 9,011 | **8,472** |
| All pairs, 64 qubits, grid | 16,137 | 24,084 | 22,578 | 18,549 | **15,549** |

Bernstein-Vazirani wants a small chunk. The large random and all-pairs circuits want the biggest one on offer.

## Changing the size during a circuit

A circuit might need a small chunk in one part and a large one in another. Three ways of varying the size were tried.

### Re-choose every stretch

Every so many two-qubit gates, try each of six sizes (2, 5, 10, 20, 40, 80) for the next stretch and keep whichever needed the fewest SWAPs.

| Stretch length | Two-qubit gates |
|---:|---:|
| 10 gates | 85,873 |
| 25 gates | 85,740 |
| 50 gates | 85,101 |

This is no better than choosing one size for the whole circuit (83,698 with nearly the same six options) and costs about the same. Picking the best size for the next stretch does not look past the stretch, so a choice that saves SWAPs now can leave the qubits badly arranged for what follows.

### Size from the number of blocked gates

Set the chunk size to a multiple of how many gates are blocked at that moment. Many blocked gates means a bigger chunk.

| Multiplier | Two-qubit gates |
|---:|---:|
| ×2 | 107,758 |
| ×5 | 107,107 |
| ×10 | 102,115 |
| ×20 | 88,859 |

At ×20 this is the best rule that needs only one routing run and still uses a plain chunk. It beats every fixed size.

### Random sizes

As a control, pick a random size from the six at every single decision. Three runs with different seeds gave 96,740, 98,900 and 96,196.

Choosing at random beats the fixed chunk of 20 (106,360) and beats most fixed sizes. That is a sign the chunk size is a weak control: if rolling a die does about as well as a carefully chosen constant, the constant was not carrying much information.

## A chunk built from the blocked qubits

The last attempt removed the size altogether. The chunk is built from what is stuck:

```text
chunk = the blocked gates
      + the next k two-qubit gates of every qubit in a blocked gate
```

The chunk is small when one gate is stuck and large when many are. The SWAP is then scored the way the chunk router always scores it.

| k (gates per qubit) | Two-qubit gates | Average chunk size |
|---:|---:|---:|
| 1 | **71,616** | 5.4 |
| 2 | 76,772 | 7.9 |
| 3 | 77,389 | 9.6 |
| 4 | 78,714 | 11.6 |
| 6 | 82,625 | 14.1 |

This is the best chunk-based result by a wide margin, and better than picking the best of 38 fixed sizes per circuit. The chunks it builds are small, 5 gates on average.

It works because of which gates are in the chunk, not how many. Every gate in it involves a qubit that is stuck right now.

## Conclusion

The question "what is the right chunk size?" turned out to be the wrong question. A chunk chosen by position in the circuit is mostly made of gates the SWAP cannot affect. Once the gates are chosen by which qubits they involve, the size stops mattering, and the natural next step is to choose them per SWAP instead of per decision. That is the [per-qubit router](../models/perqubit.md), which scored 70,550 in one pass.

## Code

[chunk_experiments.py](../../experiments/chunk_experiments.py) and [qubit_chunk.py](../../experiments/qubit_chunk.py). The raw results for every circuit are in [experiments/results](../../experiments/results).
