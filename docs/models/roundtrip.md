---
summary: Chooses where the qubits start before routing, by exchanging qubits and then routing the circuit forwards and backwards.
order: 5
---

# Round-trip placement

**Key:** `roundtrip` · **Result:** 59,324 two-qubit gates, depth 17,379, 12.2 s

Every earlier model starts with program qubit `i` on physical qubit `i`, which ignores the circuit completely. This one works out a better starting placement first, then routes with the [per-qubit router](perqubit.md).

## How it works

Three stages. Only the last one produces the output; the first two exist to find a good place to start.

### 1. Improve the default placement by exchange

Give a placement a **cost**: for every pair of qubits that share gates, multiply the number of gates they share by how far apart they start, and add it all up. A low cost means qubits that interact a lot start close together.

Start from the default placement. Try exchanging every pair of qubits. Keep an exchange if it lowers the cost and undo it if not. Repeat until no exchange helps.

### 2. Two round trips

A round trip is two routing passes:

1. Route the circuit **forwards** from the current placement. The SWAPs drag interacting qubits together, so where the qubits end up suits the end of the circuit.
2. Route the circuit **backwards**, last gate first, starting from where the forward pass ended. Where that ends up suits the start of the circuit.

The placement after the backward pass becomes the new starting placement. The routed circuits from both passes are thrown away. Only the final positions are kept.

This is done twice.

### 3. Route for real

Route the circuit forwards one last time from the placement the round trips produced. This is the output.

That makes five routing passes in total: two trips of two passes each, plus the final one.

## Why routing backwards works

A reversed circuit has the same gates between the same pairs of qubits, in the opposite order. Routing it is the same kind of problem.

When a router finishes a circuit, the qubits are arranged well for the gates it just handled, the last ones. Finishing the reversed circuit means the last gates handled were the original circuit's first gates. So the qubits are now arranged well for the start, which is exactly what a starting placement needs.

The router is being used as a tool to discover a placement, instead of calculating one from a formula.

## Results

16% fewer two-qubit gates than the per-qubit router on its own, and better in every family.

| Family | Per-qubit | Round-trip | Change |
|---|---:|---:|---:|
| GHZ, chain | 1,489 | 668 | −55% |
| GHZ, fan-out | 1,240 | 1,156 | −7% |
| Bernstein-Vazirani | 2,129 | 1,736 | −18% |
| All pairs (QFT pattern) | 41,231 | 38,105 | −8% |
| QAOA, 3-regular | 5,262 | 2,577 | −51% |
| Random | 19,199 | 15,082 | −21% |
| **Total** | **70,550** | **59,324** | **−16%** |

**Where it helps most.** GHZ chain and QAOA halve. Both have a fixed pattern of which qubits interact, and a placement that matches the pattern removes most of the SWAPs.

**Where it helps least.** All pairs and GHZ fan-out. When every qubit interacts with every other, or one qubit interacts with all of them, no starting placement can put all the partners close together.

**Against the reference tools.** 14% fewer gates than TKET (68,723). Qiskit is at 35,632, so there is still a factor of 1.66 to close.

## The cost

12.2 seconds, four times the per-qubit router. Five routing passes instead of one, plus the exchange step.

## What each part contributes

Measured with the same router throughout:

| Starting placement | Routing passes | Two-qubit gates |
|---|---:|---:|
| Default | 1 | 70,550 |
| Default + exchange | 1 | 66,343 |
| Default + 1 round trip | 3 | 62,349 |
| Default + 2 round trips | 5 | 59,824 |
| Default + 3 round trips | 7 | 60,563 |
| Default + exchange + 2 round trips | 5 | **59,324** |

The round trips do most of the work. A third trip makes things slightly worse, so the model stops at two. The exchange step adds a small gain on top.

The many other placement ideas that were tried, including random starts and averaging two placements, are on the [placement experiments](../experiments/placement.md) page.

## A caveat about the benchmark

The benchmark circuits are built so that qubit `i` mostly interacts with qubit `i+1`. That happens to suit the default placement, so the default is a better start than it would be on an arbitrary circuit.

To check, the same circuits were run with their qubit numbers scrambled. The default placement got much worse (115,705 gates), but this model held up at 68,584, level with TKET on those circuits. See [the shuffled suite](../experiments/placement.md#the-shuffled-suite).

## What came next

The [SWAP merging model](swapmerge.md) keeps this placement search and makes the SWAPs themselves cheaper.

## Code

`improve_by_exchange` and `round_trips` in [placement.py](../../src/quebit/placement.py). The model is `roundtrip` in [models.py](../../src/quebit/models.py).
