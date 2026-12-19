---
summary: The handful of ideas every model page relies on, in plain terms.
order: 2
---

# The basics

Every model page uses the same few ideas. This page explains each one once.

## Program qubits and physical qubits

A circuit is written in terms of **program qubits**: `q0`, `q1`, `q2` and so on. They are just names, like variables.

A chip has **physical qubits**: the actual devices. They are numbered too, but the number means a place on the chip.

Compiling decides which program qubit sits on which physical qubit, and that can change while the circuit runs.

## The coupling map

Physical qubits are not all connected to each other. Each one is wired to a few neighbours, and a two-qubit gate only works across a wire. The list of wires is the **coupling map**.

QueBit's benchmark uses three chip shapes:

| Shape | Wiring | Neighbours per qubit |
|---|---|---|
| Line | Each qubit to the next, in a row | Up to 2 |
| Grid | Rows and columns, like graph paper | Up to 4 |
| Heavy-hex | Hexagons with an extra qubit on every edge, as on IBM chips | Up to 3 |

The **distance** between two physical qubits is the number of wires on the shortest path between them. Neighbours are at distance 1.

## SWAP gates

A SWAP exchanges the contents of two neighbouring physical qubits. It is how a program qubit moves across the chip: one wire at a time.

A SWAP is not free. On real hardware it is built from three CX gates, so every SWAP adds three two-qubit gates to the circuit.

```text
Line chip:   0 - 1 - 2 - 3

The circuit wants CX between q0 and q3. They are 3 wires apart.

  SWAP 0,1    q0 is now on physical qubit 1
  SWAP 1,2    q0 is now on physical qubit 2
  CX   2,3    q0 and q3 are neighbours, so the gate can run

One gate became seven: two SWAPs at three CX each, plus the gate itself.
```

## Routing

**Routing** is choosing which SWAPs to add, and when, so that every two-qubit gate ends up on two connected qubits. Every model is a different answer to that one question.

A good router adds few SWAPs. The best SWAPs help more than one gate: they bring a pair together now and leave the other qubits in a useful position for the gates that follow.

## Placement

The **placement** says where each program qubit starts. The simplest placement puts program qubit `i` on physical qubit `i`.

A good starting placement can save most of the routing work. If two qubits share many gates and start next to each other, those gates need no SWAPs at all.

## Blocked gates and layers

A gate has to wait for the earlier gates on its own qubits. Gates on separate qubits do not wait for each other.

- A gate is **ready** when nothing is in front of it on either of its qubits.
- A ready gate is **blocked** when its two qubits are not neighbours. It needs SWAPs before it can run.
- A **layer** is a set of gates that can all run at the same moment. Layer 0 is every gate that is ready at the start, layer 1 is what becomes ready after that, and so on.

Routers work on the blocked gates. What differs between models is how far past the blocked gates they look when choosing a SWAP.

## What we measure

| Measure | Meaning | Why it matters |
|---|---|---|
| Two-qubit gates | Count after compiling, SWAPs written out as three CX | Each one adds error. The main score. |
| Two-qubit depth | Number of layers of two-qubit gates | Qubits lose their state while they wait |
| Compile time | How long the compiler takes | A slow compiler is hard to use on large circuits |

The real goal is **fidelity**: the chance that the chip gives the right answer. Gate count and depth are stand-ins for it that can be measured without a chip.

## The pipeline

Every model runs the same four passes and differs mainly in the routing step.

1. **Cancel.** Remove pairs of gates that undo each other.
2. **Place and route.** Choose a placement and add SWAPs. This is the part each model does differently.
3. **Expand SWAPs.** Write each SWAP as three CX gates. The newest model [merges](models/swapmerge.md) a SWAP with the gate beside it here instead, which is cheaper.
4. **Cancel again.** The expanded SWAPs sometimes sit next to a gate they cancel with.

The passes are in [compiler.py](../src/quebit/compiler.py) and the models are registered in [models.py](../src/quebit/models.py).
