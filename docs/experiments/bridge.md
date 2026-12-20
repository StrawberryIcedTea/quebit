---
summary: Running a gate through the qubit in between instead of moving anyone. Measured, and not adopted.
order: 3
---

# The bridge gate

When a gate's two qubits are two connections apart, the router normally SWAPs one of them a step closer and then runs the gate. A **bridge** runs the gate through the qubit in between, and nobody moves.

```text
Line chip:   a - m - c          the circuit wants  cx a,c

SWAP then gate:     swap a,m ; cx m,c            3 + 1 = 4 CX, and a has moved
Bridge:             cx a,m ; cx m,c ; cx a,m ; cx m,c     4 CX, nobody has moved
```

The cost is the same. The only difference is where the qubits are afterwards, so a bridge is worth using only when moving would have been a mistake.

**The short answer:** it is not worth adding. On its own it never beats routing without it, and as extra tries inside the best model it buys about 1% for nearly half as many final passes again.

All figures are two-qubit gates after the full pipeline.

## One try

The router's `bridge` setting says when to bridge: when the best SWAP on offer scores worse than −1 + setting. A score of −1 is a SWAP that brings the blocked pair one step closer and does nothing else.

| Setting | Meaning | Suite | 110 held-out random circuits | Bridges used |
|---|---|---:|---:|---:|
| Off | Never bridge | **38,000** | 119,356 | 0 |
| −1 | Bridge almost whenever a gate is two apart | 52,863 | 122,564 | 14,153 |
| −0.25 | Bridge unless the best SWAP also helps a later gate | 41,278 | 116,725 | 5,071 |
| 0 | Bridge when the best SWAP harms a later gate | 38,596 | 118,750 | 346 |
| 0.25 | Bridge only when the SWAP is clearly harmful | 38,000 | 119,252 | 10 |
| 0.5 | | 38,000 | 119,356 | 0 |

Bridging freely is much worse. Qubits that share one gate usually share more with each other or with each other's neighbours, so bringing them together pays off later, and a bridge throws that away. It also cannot merge: a SWAP after a gate costs one extra CX with [SWAP merging](../models/swapmerge.md), where a bridge always costs three.

Bridging rarely, only when the SWAP is harmful, changes almost nothing, because the router's best SWAP is hardly ever harmful.

## By family

At the −0.25 setting, where bridges are common:

| Family | Off | Bridge at −0.25 |
|---|---:|---:|
| GHZ, chain | 654 | **588** |
| GHZ, fan-out | 872 | 890 |
| Bernstein-Vazirani | 1,070 | **1,021** |
| All pairs (QFT pattern) | 21,131 | 23,981 |
| QAOA, 3-regular | 1,947 | 1,950 |
| Random | 12,326 | 12,848 |

It helps GHZ chain, where each pair of qubits meets exactly once and then has no reason to stay together. It hurts all pairs badly, which is the family that gains most from merging.

## As extra tries

The [mixed starts model](../models/mixed.md) keeps the best of many tries, so a bridging try costs nothing on the circuits it is bad for. Every try of that model was run with and without bridging:

| Mix | Suite | GHZ chain | Random | Held-out |
|---|---:|---:|---:|---:|
| No bridging (the model as it is) | 34,033 | 615 | 10,432 | 103,843 |
| Every 4th try bridges | 33,983 | 573 | 10,203 | 103,616 |
| Every 2nd try bridges | 34,217 | 562 | 10,195 | 103,390 |
| Every try bridges | 36,161 | 562 | 10,144 | 103,536 |
| Each try run both ways | **33,653** | 562 | 10,137 | **102,595** |

For the same number of tries, swapping some for bridging ones moves the suite total by half a percent or less in either direction, which is within the noise. Running each try both ways gains 1.1% on the suite and 1.2% on the held-out circuits, for 13 more final passes on a large circuit (42 routing passes instead of 29).

## Conclusion

The bridge is a real improvement for chain-shaped circuits and a real loss for densely connected ones, and averaged over the suite it comes to nothing. It stays in the router as an experimental setting, switched off, and no model uses it.

If it is picked up again, the place to look is GHZ chain on the heavy-hex chip. That is one of the few cases where Qiskit still uses clearly fewer gates than we do (185 against 238 at 64 qubits), and it is the family where bridging helps.

## Code

The `bridge` setting in [qubit_router.py](../../src/quebit/qubit_router.py). The experiments are [bridge.py](../../experiments/bridge.py) and [bridge_tries.py](../../experiments/bridge_tries.py).
