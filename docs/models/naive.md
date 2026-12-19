---
summary: One gate at a time, along the shortest path. The baseline every other model has to beat.
order: 1
---

# Naive router

**Key:** `naive` · **Result:** 126,975 two-qubit gates, depth 50,059, 0.5 s

The simplest router that works. It never looks ahead: it handles one gate, then the next, in the order they were written.

## How it works

Program qubit `i` starts on physical qubit `i`. Then, for each gate in order:

1. If it is a single-qubit gate, run it.
2. If it is a two-qubit gate and its qubits are neighbours, run it.
3. Otherwise, find the shortest path between the two qubits and walk the **first** qubit along it, one SWAP per wire, until it is next to the second. Then run the gate.

```text
Line chip:   0 - 1 - 2 - 3 - 4

Gate: CX q0, q4      (4 wires apart)

  SWAP 0,1   SWAP 1,2   SWAP 2,3      q0 walks to physical qubit 3
  CX   3,4                            now they touch
```

Nothing is moved back afterwards. Every qubit that q0 walked past has shifted one place, and the next gate starts from that new arrangement.

## Why it is wasteful

It only moves the first qubit of each gate, and it only thinks about the gate in front of it.

Bernstein-Vazirani shows the problem clearly. Every qubit in that circuit has one gate with the same helper qubit, the last one. The naive router walks each qubit across the chip to the helper, one after another. The helper never moves, because it is always the second qubit of the gate. Moving the helper into the middle of the chip once would have shortened every trip.

| Family | Input | Naive | × input |
|---|---:|---:|---:|
| GHZ, chain | 341 | 1,136 | 3.3× |
| GHZ, fan-out | 341 | 1,527 | 4.5× |
| Bernstein-Vazirani | 341 | 21,842 | 64.1× |
| All pairs (QFT pattern) | 7,952 | 66,917 | 8.4× |
| QAOA, 3-regular | 528 | 9,351 | 17.7× |
| Random | 1,086 | 26,202 | 24.1× |

## What it is good for

- **Speed.** It compiles all 66 circuits in half a second, more than six times faster than any other model.
- **A fixed reference.** Every other model is measured against it.
- **A safety net.** The other routers fall back to this walk if their scoring stops making progress, which guarantees they always finish.

## Code

The router is `route` in [compiler.py](../../src/quebit/compiler.py).
