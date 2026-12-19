---
summary: Routes each circuit six times with different chunk sizes and keeps the best result.
order: 3
---

# Adaptive chunk

**Key:** `adaptive` · **Result:** 83,698 two-qubit gates, depth 29,308, 40.9 s

The chunk router needs a chunk size, and no single size suits every circuit. This model does not try to predict the size. It tries six and keeps the winner.

## How it works

For each circuit:

1. Route it with the [naive router](naive.md), which is the same as no chunking at all.
2. Route it with the [chunk router](chunk.md) at chunk sizes 5, 10, 20, 40 and 80.
3. Finish all six results through the rest of the pipeline.
4. Keep the one with the fewest two-qubit gates. On a tie, keep the shallower circuit.

The choice is made once per circuit. The chunk size does not change partway through.

## Results

21% fewer two-qubit gates than the fixed chunk of 20, and 34% fewer than naive.

| Family | Naive | Chunk of 20 | Adaptive |
|---|---:|---:|---:|
| GHZ, chain | 1,136 | 1,211 | 954 |
| GHZ, fan-out | 1,527 | 1,553 | 1,291 |
| Bernstein-Vazirani | 21,842 | 3,392 | 2,294 |
| All pairs (QFT pattern) | 66,917 | 74,912 | 56,420 |
| QAOA, 3-regular | 9,351 | 5,526 | 4,695 |
| Random | 26,202 | 19,766 | 18,044 |

It beats both of the models it is built from in every family. That is guaranteed: it contains both of them as options and takes the minimum.

## The cost

It is the slowest model: 40.9 seconds, about seven times the chunk router. Six routing runs cost roughly six times as much as one, and the larger chunk sizes are slower per decision.

Its depth is slightly worse than the fixed chunk of 20 (29,308 against 28,902), because it picks on gate count and only uses depth to break ties.

## What we learned

Picking the size per circuit is worth a lot, which proves the size matters. But this model buys that by brute force, and it still only sees six sizes.

The [chunk size experiment](../experiments/chunk-size.md) went further and tried 38 sizes per circuit. Even picking the best of all 38 only reached 78,676. The [per-qubit router](perqubit.md) beats that in a single pass, so the search for the right chunk size ended there.

## Code

`adaptive` and `ADAPTIVE_CHUNK_SIZES` in [models.py](../../src/quebit/models.py).
