---
summary: Lets gates that give the same result in either order run nearest first, instead of in the order they were written.
order: 7
---

# Commuting gates

**Key:** `commute` · **Result:** 38,000 two-qubit gates, depth 12,025, 11.8 s

Every earlier router keeps two gates in their written order whenever they share a qubit. Often that order does not matter, and this model uses the freedom.

It is the [SWAP merging model](swapmerge.md) with one change to the final routing pass.

## The idea

Two gates **commute** when applying them in either order gives the same result. Gates on separate qubits always commute, and every router here already uses that. But many gates that share a qubit commute too:

| Gates | Why they commute |
|---|---|
| Any two CZ gates | A CZ only adjusts a phase, and phases can be applied in any order |
| Two CX gates with the same control | Both only read the control; neither changes it |
| Two CX gates with the same target | Both flip the target, and two flips can go in either order |
| A CZ and the control of a CX, or `z`, `s`, `t` | All of them only read the qubit or adjust its phase |

What does not commute: a CX that reads a qubit and a CX that flips the same qubit, or anything either side of an `h`.

This matters for routing because of how the benchmark circuits are written:

```text
GHZ fan-out:   cx 0,1   cx 0,2   cx 0,3   cx 0,4   ...

Written order says: do q1 first, then q2, then q3.
But every gate has the same control, so they all commute.
The router can do whichever qubit is closest to q0 right now.
```

The same holds for Bernstein-Vazirani (every CX shares a target), and for all pairs and QAOA (all CZ gates).

## How it works

### Which gates are ready

On each qubit, the gates are split into groups, in order. Neighbouring gates that act on that qubit in the same way share a group:

```text
Gates on q2, as written:    cz 0,2   cz 1,2   h 2   cz 2,3   cz 2,4

Groups on q2:               [ cz 0,2   cz 1,2 ]   [ h 2 ]   [ cz 2,3   cz 2,4 ]
```

A gate has to wait for every earlier group on both of its qubits, but not for the other gates in its own group. So `cz 0,2` and `cz 1,2` are ready at the same time, and `cz 2,3` waits for the `h`.

Without this rule every gate is a group of its own, which is plain circuit order.

### Focus on the nearest

A first version simply treated every ready gate as blocked and scored SWAPs against all of them. That made the result much worse (63,985 against 46,558). The hub qubit of a fan-out circuit has dozens of gates ready at once, and trying to get closer to all of its partners at the same time leaves it sitting in the middle of them, moving towards none.

The fix is a **focus** of 1. The ready gates are taken closest first, and a gate counts as blocked now only if neither of its qubits already has one. So each qubit works on one gate at a time: its nearest. The other ready gates are treated like later gates, at the usual quarter weight.

Everything else is unchanged from the SWAP merging model: the same placement search, the same merge bonus, the same merge pass.

## Results

18% fewer two-qubit gates than the SWAP merging model and 18% less depth, in the same compile time.

| Family | SWAP merging | Commuting gates | Change | Qiskit |
|---|---:|---:|---:|---:|
| GHZ, chain | 654 | 654 | 0% | 532 |
| GHZ, fan-out | 1,158 | **872** | −25% | 948 |
| Bernstein-Vazirani | 1,454 | 1,070 | −26% | 957 |
| All pairs (QFT pattern) | 26,386 | 21,131 | −20% | 19,401 |
| QAOA, 3-regular | 2,482 | **1,947** | −22% | 2,237 |
| Random | 14,424 | 12,326 | −15% | 11,557 |
| **Total** | **46,558** | **38,000** | **−18%** | **35,632** |

**Where it helps.** Every family except GHZ chain, where each gate depends on the one before and nothing can be reordered.

**Against Qiskit.** The gap is down to 7% (it was 31% for the SWAP merging model, and 66% for the round-trip model). The model now beats Qiskit in two families, GHZ fan-out and QAOA. Case by case over the 66 circuits it wins 27, ties 11 and loses 28.

**Against TKET.** 45% fewer gates. It wins 54 cases, ties 7 and loses 5.

**A few cases got worse.** 7 of the 66 cases have more gates than under the SWAP merging model. Five are fan-out circuits that are one gate worse; the largest is all pairs on the 32-qubit heavy-hex chip, 1,679 against 1,430.

## On circuits it was not tuned on

220 new random circuits, 20 per size and chip, none of them used for choosing any setting:

| 220 held-out random circuits | Two-qubit gates | Circuits where it beats Qiskit |
|---|---:|---:|
| Round-trip model | 276,072 | 0 |
| SWAP merging | 270,732 | 0 |
| **Commuting gates** | **235,475** | 27 |
| TKET | 341,092 | |
| Qiskit | 218,730 | |

SWAP merging barely moved random circuits. This change does: 13% fewer gates than SWAP merging, which leaves the model 8% behind Qiskit and 31% ahead of TKET. The gap to Qiskit shrinks with size, from 18% at 8 qubits to 7% at 64.

## Choosing the settings

Two choices were measured: how strong the focus is, and whether commuting is used only in the final pass or also in the round trips that search for a placement.

| Focus | Final pass only | Every pass |
|---|---:|---:|
| Commuting off | 46,558 | |
| No focus, all ready gates count | 63,985 | 78,108 |
| 1 | **38,000** | 47,084 |
| 2 | 45,371 | 45,785 |
| 3 | 41,770 | 48,594 |

- **The focus is what makes it work.** Without it, commuting is worse than not commuting at all.
- **A focus of 1 is best.** A qubit can only take part in one gate at a time, so steering by one is the honest picture.
- **The placement search should stay in written order.** As with the merge bonus, changing how the round trips route gives a worse starting placement for all pairs (30,740 against 21,131), even though it helps some other families.

## An option not taken

Running both the "final pass only" and "every pass" versions and keeping the better one per circuit scores 36,756 on the suite, about 3% behind Qiskit. It costs about two and a half times the compile time, so it was left out, but it is the cheapest known way to get closer.

## Checking it is right

Reordering gates is only safe if the commuting rule is right, so the rule itself is tested.

- Every pair of gates the rule calls commuting, on up to three qubits, was checked against the exact matrices: both orders give the same matrix.
- The router with commuting switched on was compared against the exact matrix of the original on 600 random small circuits, with no differences.
- The model's output was simulated for every benchmark and held-out circuit of up to 16 qubits, 130 in all, and each gave the same result as its input.

## What came next

The [best-of-8-tries model](tries.md) runs this model several times with ties broken at random and keeps the best result.

## Code

`commuting_kind` and the `commute` and `focus` settings in [qubit_router.py](../../src/quebit/qubit_router.py). The model is `commute` in [models.py](../../src/quebit/models.py), and the experiment is [commute.py](../../experiments/commute.py).
