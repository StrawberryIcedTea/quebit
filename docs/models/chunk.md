---
summary: Scores each SWAP against the next 20 two-qubit gates instead of serving one gate at a time.
order: 2
---

# Chunk router

**Key:** `chunk` · **Result:** 106,360 two-qubit gates, depth 28,902, 6.0 s

The first router that looks ahead. Before choosing a SWAP it looks at a **chunk**: the next 20 two-qubit gates that have not run yet. It picks the SWAP that is best for the chunk as a whole.

## How it works

Program qubit `i` starts on physical qubit `i`. Then the router repeats four steps until the circuit is finished.

1. **Run what can run.** Every ready gate whose qubits are already neighbours runs. That may make more gates ready, so repeat until nothing moves.
2. **Build the chunk.** Start with the blocked gates. Then add the next two-qubit gates in circuit order until the chunk holds 20.
3. **Score every candidate SWAP.** A candidate is any SWAP that moves a qubit of a blocked gate. For each one, work out how far apart the chunk's qubit pairs would be afterwards:

   ```text
   score = average distance of the blocked gates
         + 0.5 × average distance of the later gates in the chunk
   ```

4. **Do the single best SWAP**, the one with the lowest score, and go back to step 1.

The blocked gates count fully and the later ones count half, so the router still cares most about what is stuck now.

Two rules keep it from going wrong:

- It never undoes the SWAP it has just made.
- If it makes more SWAPs in a row than the chip has qubits without getting a gate to run, it gives up on scoring for that gate and does the naive walk instead.

## What changed from the naive router

| | Naive | Chunk |
|---|---|---|
| Gates considered per decision | 1 | Up to 20 |
| Which qubit moves | Always the first qubit of the gate | Whichever SWAP scores best |
| Gate order | As written | Gates on separate qubits may run in a different order |
| SWAPs per decision | A whole path | One |

Running gates in a different order is safe when they share no qubit: the result is the same either way.

## Results

16% fewer two-qubit gates than the naive router in total, and 42% less depth. The gains are uneven.

| Family | Naive | Chunk | Change |
|---|---:|---:|---:|
| GHZ, chain | 1,136 | 1,211 | +7% |
| GHZ, fan-out | 1,527 | 1,553 | +2% |
| Bernstein-Vazirani | 21,842 | 3,392 | −84% |
| All pairs (QFT pattern) | 66,917 | 74,912 | +12% |
| QAOA, 3-regular | 9,351 | 5,526 | −41% |
| Random | 26,202 | 19,766 | −25% |

**Where it wins.** Bernstein-Vazirani drops by 84%. The chunk shows that many upcoming gates all need the same helper qubit, so moving the helper scores well.

**Where it loses.** All pairs gets 12% worse, and that family is three quarters of the suite. In that circuit the next 20 gates involve many different qubits pulling in different directions. Most of them are not touched by the SWAP being scored, so they add noise to the score without telling the router anything.

**Compile time.** About thirteen times slower than naive: every decision scores every candidate SWAP against 20 gates.

## What we learned

Looking ahead helps, but 20 is an arbitrary number, and the right number is different for every circuit. That led to two follow-ups:

- [Adaptive chunk](adaptive.md): try several sizes and keep the best.
- [Choosing a chunk size](../experiments/chunk-size.md): the full experiment on whether a good size can be predicted.

## Code

`ChunkRouter` and `route_chunked` in [chunk_router.py](../../src/quebit/chunk_router.py).
