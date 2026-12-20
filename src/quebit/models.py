"""The models: named compilers that can be compared side by side.

A model is one way of turning a circuit into a circuit that fits a chip. Most
models will share passes from `quebit.compiler` (cancel, route, expand_swaps)
and differ in which passes they run, in what order, and with which router.

To add a model, write a function that takes (circuit, chip) and returns a
`Compiled`, and put `@model(...)` on top of it:

    @model("chunk", "Chunk-based", "Merges runs of gates into chunks before routing.")
    def chunk(circuit: Circuit, chip: Chip) -> Compiled:
        ...

It then shows up in the web interface and in `quebit-bench --model chunk`.
Keys are what gets stored with every benchmark run, so never rename one.

List the models from a terminal:

    uv run python -m quebit.models
"""

import hashlib
import inspect
import json
import random
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from quebit.chunk_router import route_chunked
from quebit.circuit import Circuit, depth, two_qubit_count
from quebit.compiler import Chip, Compiled, Stage, cancel, compile_circuit, expand_swaps, merge_swaps, route
from quebit.placement import exact_fit, greedy, improve_by_exchange, pair_weights, round_trips
from quebit.qubit_router import route_per_qubit

DEFAULT_MODEL = "naive"
# The files whose contents decide what a model outputs. Add new router files here.
COMPILER_FILES = ["circuit.py", "compiler.py", "chunk_router.py", "qubit_router.py", "placement.py", "models.py"]


@dataclass(frozen=True)
class Model:
    key: str  # short, permanent id, stored with every benchmark run
    name: str  # what the interface shows
    description: str
    compile: Callable[[Circuit, Chip], Compiled]

    def code_hash(self) -> str:
        """Fingerprint of the compiler code: the passes, the routers and this file."""
        package = Path(__file__).parent
        files = [package / name for name in COMPILER_FILES] + [Path(inspect.getsourcefile(self.compile))]
        digest = hashlib.sha1()
        for path in sorted(set(files)):
            digest.update(path.read_bytes())
        return digest.hexdigest()[:8]


MODELS: dict[str, Model] = {}


def model(key: str, name: str, description: str):
    """Decorator that registers a compile function as a model."""

    def register(function: Callable[[Circuit, Chip], Compiled]):
        if key in MODELS:
            raise ValueError(f"two models are both called '{key}'")
        MODELS[key] = Model(key, name, description, function)
        return function

    return register


def get(key: str) -> Model:
    if key not in MODELS:
        raise ValueError(f"unknown model '{key}'. Known models: {', '.join(MODELS)}")
    return MODELS[key]


# --- the models -------------------------------------------------------------


@model(
    "naive",
    "Naive router",
    "Cancel, route one gate at a time along the shortest path, expand SWAPs, cancel again. "
    "Program qubit i starts on physical qubit i. The baseline every other model must beat.",
)
def naive(circuit: Circuit, chip: Chip) -> Compiled:
    return compile_circuit(circuit, chip)


@model(
    "chunk",
    "Chunk router",
    "Same passes as the naive model, but the router scores each SWAP against a chunk of the next "
    "20 two-qubit gates instead of serving one gate at a time. Program qubit i starts on physical qubit i.",
)
def chunk(circuit: Circuit, chip: Chip) -> Compiled:
    tidy = cancel(circuit)
    routed = route_chunked(tidy, chip)
    expanded = expand_swaps(routed.circuit)
    final = cancel(expanded)
    stages = [
        Stage("Original", circuit, "The circuit as written."),
        Stage("Cancelled", tidy, "Pairs of gates that undo each other have been removed."),
        Stage(
            "Routed in chunks",
            routed.circuit,
            "SWAPs (highlighted) were chosen by scoring each one against the next 20 two-qubit gates. "
            "Gates on separate qubits may have changed order.",
            physical=True,
        ),
        Stage(
            "SWAPs expanded",
            expanded,
            "Each SWAP is written out as the three CX gates it costs on real hardware.",
            physical=True,
        ),
        Stage("Final", final, "One more cancellation pass. This is what would run on the chip.", physical=True),
    ]
    return Compiled(final, routed.placement, stages, routed)


# Chunk sizes the adaptive model tries. None means no chunking: the naive router.
ADAPTIVE_CHUNK_SIZES = (None, 5, 10, 20, 40, 80)


@model(
    "adaptive",
    "Adaptive chunk",
    "Picks the chunk size per circuit. Routes the circuit once with no chunking and once each with "
    "chunks of 5, 10, 20, 40 and 80, then keeps whichever result has the fewest two-qubit gates. "
    "Costs about six times the compile time of a single router.",
)
def adaptive(circuit: Circuit, chip: Chip) -> Compiled:
    tidy = cancel(circuit)
    best = None
    for size in ADAPTIVE_CHUNK_SIZES:
        routed = route(tidy, chip) if size is None else route_chunked(tidy, chip, chunk_size=size)
        expanded = expand_swaps(routed.circuit)
        final = cancel(expanded)
        # Fewest two-qubit gates wins; on a tie the shallower circuit, then the smaller chunk.
        score = (two_qubit_count(final), depth(final, two_qubit_only=True))
        if best is None or score < best[0]:
            best = (score, size, routed, expanded, final)
    _, size, routed, expanded, final = best
    chosen = "no chunking (one gate at a time)" if size is None else f"a chunk of {size}"
    stages = [
        Stage("Original", circuit, "The circuit as written."),
        Stage("Cancelled", tidy, "Pairs of gates that undo each other have been removed."),
        Stage(
            "Routed, no chunking" if size is None else f"Routed, chunk of {size}",
            routed.circuit,
            f"Tried {len(ADAPTIVE_CHUNK_SIZES)} chunk sizes and kept {chosen}, which gave the fewest two-qubit gates. "
            "SWAPs are highlighted.",
            physical=True,
        ),
        Stage(
            "SWAPs expanded",
            expanded,
            "Each SWAP is written out as the three CX gates it costs on real hardware.",
            physical=True,
        ),
        Stage("Final", final, "One more cancellation pass. This is what would run on the chip.", physical=True),
    ]
    return Compiled(final, routed.placement, stages, routed)


# Settings of the per-qubit router, shared by the models that use it.
# experiments/chunk_experiments.py swept 1 to 6 gates and three weights; this was the best.
PER_QUBIT = {"gates_per_qubit": 1, "layers": None, "later_weight": 0.25}


@model(
    "perqubit",
    "Per-qubit router",
    "Scores each SWAP only against the gates it affects: the gates blocked now, plus the next gate "
    "of each of the two qubits the SWAP moves, at a quarter weight. One pass. Program qubit i starts on physical qubit i.",
)
def perqubit(circuit: Circuit, chip: Chip) -> Compiled:
    tidy = cancel(circuit)
    routed = route_per_qubit(tidy, chip, **PER_QUBIT)
    expanded = expand_swaps(routed.circuit)
    final = cancel(expanded)
    stages = [
        Stage("Original", circuit, "The circuit as written."),
        Stage("Cancelled", tidy, "Pairs of gates that undo each other have been removed."),
        Stage(
            "Routed per qubit",
            routed.circuit,
            "SWAPs (highlighted) were chosen by scoring each one against the next gate of the two qubits it moves. "
            "Gates on separate qubits may have changed order.",
            physical=True,
        ),
        Stage(
            "SWAPs expanded",
            expanded,
            "Each SWAP is written out as the three CX gates it costs on real hardware.",
            physical=True,
        ),
        Stage("Final", final, "One more cancellation pass. This is what would run on the chip.", physical=True),
    ]
    return Compiled(final, routed.placement, stages, routed)


@model(
    "roundtrip",
    "Round-trip placement",
    "Chooses where the qubits start before routing: improves the default layout by exchanging qubits, "
    "then routes the circuit forwards and backwards twice and starts from where that ends. "
    "Routing is the per-qubit router. Five routing passes in all.",
)
def roundtrip(circuit: Circuit, chip: Chip) -> Compiled:
    tidy = cancel(circuit)

    def router(gates: Circuit, on: Chip, placement: list[int]):
        return route_per_qubit(gates, on, placement, **PER_QUBIT)

    start = improve_by_exchange(pair_weights(tidy), chip, list(range(chip.num_qubits)))
    start = round_trips(router, tidy, chip, start, trips=2)
    routed = router(tidy, chip, start)
    expanded = expand_swaps(routed.circuit)
    final = cancel(expanded)
    moved = sum(1 for q, p in enumerate(start) if q != p)
    stages = [
        Stage("Original", circuit, "The circuit as written."),
        Stage("Cancelled", tidy, "Pairs of gates that undo each other have been removed."),
        Stage(
            "Placed and routed",
            routed.circuit,
            f"A starting placement was chosen first ({moved} of {chip.num_qubits} qubits start somewhere other than "
            "their own number), then SWAPs (highlighted) were added by the per-qubit router.",
            physical=True,
        ),
        Stage(
            "SWAPs expanded",
            expanded,
            "Each SWAP is written out as the three CX gates it costs on real hardware.",
            physical=True,
        ),
        Stage("Final", final, "One more cancellation pass. This is what would run on the chip.", physical=True),
    ]
    return Compiled(final, routed.placement, stages, routed)


# How much a SWAP that can merge is preferred, in the same units as the router's score
# (qubit distance). experiments/swap_merge.py swept 0 to 3; values from 0.5 to 1.25 were
# close, and using it while searching for a placement made things worse.
MERGE_BONUS = 0.5


@model(
    "swapmerge",
    "SWAP merging",
    "The round-trip model, plus merging: a SWAP directly after a CX or CZ on the same two qubits is "
    "written together with it as two CX instead of four. The final routing pass prefers SWAPs that can merge.",
)
def swapmerge(circuit: Circuit, chip: Chip) -> Compiled:
    tidy = cancel(circuit)

    def router(gates: Circuit, on: Chip, placement: list[int]):
        return route_per_qubit(gates, on, placement, **PER_QUBIT)

    # The placement search is the round-trip model's, without the bonus.
    start = improve_by_exchange(pair_weights(tidy), chip, list(range(chip.num_qubits)))
    start = round_trips(router, tidy, chip, start, trips=2)
    routed = route_per_qubit(tidy, chip, start, **PER_QUBIT, merge_bonus=MERGE_BONUS)
    merged = merge_swaps(routed.circuit)
    final = cancel(merged)
    swaps = sum(routed.inserted)
    # A SWAP on its own costs three two-qubit gates; a merged one costs one more than the gate alone.
    paired = (two_qubit_count(routed.circuit) + 2 * swaps - two_qubit_count(merged)) // 2
    stages = [
        Stage("Original", circuit, "The circuit as written."),
        Stage("Cancelled", tidy, "Pairs of gates that undo each other have been removed."),
        Stage(
            "Placed and routed",
            routed.circuit,
            "A starting placement was chosen first, then SWAPs (highlighted) were added by the per-qubit router, "
            "which prefers a SWAP that directly follows a gate on the same two qubits.",
            physical=True,
        ),
        Stage(
            "SWAPs merged",
            merged,
            f"{paired} of {swaps} SWAPs were merged with the gate next to them: the pair is written as two CX "
            "instead of four. The other SWAPs are written out as three CX each.",
            physical=True,
        ),
        Stage("Final", final, "One more cancellation pass. This is what would run on the chip.", physical=True),
    ]
    return Compiled(final, routed.placement, stages, routed)


# Settings for running commuting gates in any order. experiments/commute.py compared no focus
# with a focus of 1, 2 and 3, in the final pass only or in every pass; this was the best.
COMMUTE = {"commute": True, "focus": 1}


@model(
    "commute",
    "Commuting gates",
    "The SWAP merging model, with one more freedom in the final routing pass: gates that give the same "
    "result in either order (such as CZ gates, or CX gates sharing a control) may run in any order, "
    "so the router does whichever is nearest first.",
)
def commute(circuit: Circuit, chip: Chip) -> Compiled:
    tidy = cancel(circuit)

    def router(gates: Circuit, on: Chip, placement: list[int]):
        return route_per_qubit(gates, on, placement, **PER_QUBIT)

    # The placement search is the round-trip model's: written order, no bonus.
    start = improve_by_exchange(pair_weights(tidy), chip, list(range(chip.num_qubits)))
    start = round_trips(router, tidy, chip, start, trips=2)
    routed = route_per_qubit(tidy, chip, start, **PER_QUBIT, merge_bonus=MERGE_BONUS, **COMMUTE)
    merged = merge_swaps(routed.circuit)
    final = cancel(merged)
    swaps = sum(routed.inserted)
    paired = (two_qubit_count(routed.circuit) + 2 * swaps - two_qubit_count(merged)) // 2
    stages = [
        Stage("Original", circuit, "The circuit as written."),
        Stage("Cancelled", tidy, "Pairs of gates that undo each other have been removed."),
        Stage(
            "Placed and routed",
            routed.circuit,
            "A starting placement was chosen first, then SWAPs (highlighted) were added. Gates that commute "
            "were run nearest first, so gates that share a qubit may be in a different order than written.",
            physical=True,
        ),
        Stage(
            "SWAPs merged",
            merged,
            f"{paired} of {swaps} SWAPs were merged with the gate next to them: the pair is written as two CX "
            "instead of four. The other SWAPs are written out as three CX each.",
            physical=True,
        ),
        Stage("Final", final, "One more cancellation pass. This is what would run on the chip.", physical=True),
    ]
    return Compiled(final, routed.placement, stages, routed)


# How many attempts the best-of-tries model makes. A placement search is four routing passes and
# a final pass is one, so this is 2 x (4 + 4) = 16 passes. experiments/tries_split.py measured
# every split up to 4 searches x 8 final passes; this one gave the most for its compile time.
TRIES = {"searches": 2, "finals": 4}


@model(
    "tries",
    "Best of 8 tries",
    "The commuting gates model run 8 times, keeping the result with the fewest two-qubit gates. The first try "
    "is that model unchanged. In the others, when several SWAPs score the same, one is picked at random instead "
    "of always taking the first. Two placement searches, four final routing passes from each. The seeds are fixed, "
    "so the answer never changes.",
)
def tries(circuit: Circuit, chip: Chip) -> Compiled:
    tidy = cancel(circuit)
    exchanged = improve_by_exchange(pair_weights(tidy), chip, list(range(chip.num_qubits)))
    best = None
    for search in range(TRIES["searches"]):
        # The first search and its first final pass break ties the fixed way, which makes try
        # number one exactly the commuting gates model. The result can then never be worse than it.
        rng = random.Random(search) if search else None

        def router(gates: Circuit, on: Chip, placement: list[int]):
            return route_per_qubit(gates, on, placement, **PER_QUBIT, rng=rng)

        start = round_trips(router, tidy, chip, exchanged, trips=2)
        for attempt in range(TRIES["finals"]):
            ties = random.Random(1000 * search + attempt) if search or attempt else None
            routed = route_per_qubit(tidy, chip, start, **PER_QUBIT, merge_bonus=MERGE_BONUS, **COMMUTE, rng=ties)
            merged = merge_swaps(routed.circuit)
            final = cancel(merged)
            # Fewest two-qubit gates wins; on a tie the shallower circuit, then the earlier try.
            score = (two_qubit_count(final), depth(final, two_qubit_only=True))
            if best is None or score < best[0]:
                best = (score, routed, merged, final)
    (gates, _), routed, merged, final = best
    total = TRIES["searches"] * TRIES["finals"]
    stages = [
        Stage("Original", circuit, "The circuit as written."),
        Stage("Cancelled", tidy, "Pairs of gates that undo each other have been removed."),
        Stage(
            "Placed and routed",
            routed.circuit,
            f"The best of {total} tries, which ended with {gates} two-qubit gates. All but the first chose at random "
            "between SWAPs that scored the same. SWAPs are highlighted.",
            physical=True,
        ),
        Stage(
            "SWAPs merged",
            merged,
            "A SWAP beside a gate on the same two qubits is written together with it as two CX instead of four. "
            "The other SWAPs are written out as three CX each.",
            physical=True,
        ),
        Stage("Final", final, "One more cancellation pass. This is what would run on the chip.", physical=True),
    ]
    return Compiled(final, routed.placement, stages, routed)


def mixed_rounds(chip: Chip) -> int:
    """How many rounds of random tries the mixed starts model makes: more on small chips, where a try is cheap."""
    return 1 if chip.num_qubits > 40 else 2 if chip.num_qubits > 20 else 4 if chip.num_qubits > 10 else 8


def mixed_plans(tidy: Circuit, chip: Chip) -> list[tuple[list[int], list[random.Random | None]]]:
    """The tries of the mixed starts model: each a starting placement, and how the final
    passes from it break ties (None = the fixed way, otherwise a seeded random choice)."""
    default = list(range(chip.num_qubits))
    exchanged = improve_by_exchange(pair_weights(tidy), chip, default)
    rounds = mixed_rounds(chip)

    def search(start: list[int], rng: random.Random | None = None, **settings) -> list[int]:
        """Two round trips from `start`. `settings` are extra router settings for the search."""

        def router(gates: Circuit, on: Chip, placement: list[int]):
            return route_per_qubit(gates, on, placement, **PER_QUBIT, **settings, rng=rng)

        return round_trips(router, tidy, chip, start, trips=2)

    def seeds(name: str, count: int) -> list[random.Random]:
        return [random.Random(f"{name}/{i}") for i in range(count)]

    plans: list[tuple[list[int], list[random.Random | None]]] = []
    # The eight tries of the best-of-8 model, seeded exactly as it seeds them.
    plans.append((search(exchanged), [None] + [random.Random(a) for a in range(1, TRIES["finals"])]))
    plans.append((search(exchanged, random.Random(1)), [random.Random(1000 + a) for a in range(TRIES["finals"])]))
    # The default layout as it is: no search, one pass.
    plans.append((default, [None]))
    # A search from the default layout back to front.
    plans.append((search(default[::-1]), [None, *seeds("mirrored", 1)]))
    # More searches with random ties: one that reorders commuting gates per round, and from the second round an ordinary one too.
    for r in range(1, rounds + 1):
        plans.append((search(exchanged, random.Random(f"commuting search/{r}"), **COMMUTE), seeds(f"commuting/{r}", 2)))
        if r > 1:
            plans.append((search(exchanged, random.Random(r)), [random.Random(1000 * r + a) for a in range(TRIES["finals"])]))
    return plans


def _fewest_gates(circuit: Circuit, tidy: Circuit, chip: Chip, plans: list[tuple[list[int], list[random.Random | None]]]) -> Compiled:
    """Make every try in `plans` and keep the one with the fewest two-qubit gates."""
    best, total = None, 0
    for start, finals in plans:
        for ties in finals:
            total += 1
            routed = route_per_qubit(tidy, chip, start, **PER_QUBIT, merge_bonus=MERGE_BONUS, **COMMUTE, rng=ties)
            merged = merge_swaps(routed.circuit)
            final = cancel(merged)
            # Fewest two-qubit gates wins; on a tie the shallower circuit, then the earlier try.
            score = (two_qubit_count(final), depth(final, two_qubit_only=True))
            if best is None or score < best[0]:
                best = (score, routed, merged, final)
    (gates, _), routed, merged, final = best
    stages = [
        Stage("Original", circuit, "The circuit as written."),
        Stage("Cancelled", tidy, "Pairs of gates that undo each other have been removed."),
        Stage(
            "Placed and routed",
            routed.circuit,
            f"The best of {total} tries from {len(plans)} starting placements, which ended with {gates} two-qubit gates. "
            "SWAPs are highlighted.",
            physical=True,
        ),
        Stage(
            "SWAPs merged",
            merged,
            "A SWAP beside a gate on the same two qubits is written together with it as two CX instead of four. "
            "The other SWAPs are written out as three CX each.",
            physical=True,
        ),
        Stage("Final", final, "One more cancellation pass. This is what would run on the chip.", physical=True),
    ]
    return Compiled(final, routed.placement, stages, routed)


@model(
    "mixed",
    "Mixed starts",
    "Best of many tries, like the model before it, but the tries start from different kinds of placement: "
    "the usual search, the plain default layout, a search from the mirrored layout, and a search that reorders "
    "commuting gates. Small circuits get more tries, because each one is cheap. Contains every try of the "
    "best-of-8 model, so it is never worse than it.",
)
def mixed(circuit: Circuit, chip: Chip) -> Compiled:
    tidy = cancel(circuit)
    return _fewest_gates(circuit, tidy, chip, mixed_plans(tidy, chip))


# The depth-aware model's final passes take turns between these router settings, and it keeps
# the try with the lowest  gates + DEPTH_TRADE x depth.  experiments/depth_tries.py compared
# the mixes and weights; this one matched Qiskit's depth for about 1.5% more gates than "mixed".
DEPTH_WAYS = [{}, {"depth_weight": 0.01, "depth_cap": 12}, {"depth_weight": 0.01, "depth_cap": 30}]
DEPTH_TRADE = 0.5


@model(
    "shallow",
    "Depth-aware tries",
    "The mixed starts model with depth taken into account. Two of every three tries use a router that prefers "
    "SWAPs on qubits that have been idle, so SWAPs run side by side, and the try that is kept is the one with "
    "the lowest gates plus half its depth. Same number of tries as mixed starts: a little more gates, clearly less depth.",
)
def shallow(circuit: Circuit, chip: Chip) -> Compiled:
    tidy = cancel(circuit)
    plans = mixed_plans(tidy, chip)
    best, total = None, 0
    for start, finals in plans:
        for ties in finals:
            way = DEPTH_WAYS[total % len(DEPTH_WAYS)]
            total += 1
            routed = route_per_qubit(tidy, chip, start, **PER_QUBIT, merge_bonus=MERGE_BONUS, **COMMUTE, rng=ties, **way)
            merged = merge_swaps(routed.circuit)
            final = cancel(merged)
            gates, layers = two_qubit_count(final), depth(final, two_qubit_only=True)
            score = (gates + DEPTH_TRADE * layers, gates)
            if best is None or score < best[0]:
                best = (score, routed, merged, final, gates, layers)
    _, routed, merged, final, gates, layers = best
    stages = [
        Stage("Original", circuit, "The circuit as written."),
        Stage("Cancelled", tidy, "Pairs of gates that undo each other have been removed."),
        Stage(
            "Placed and routed",
            routed.circuit,
            f"The best of {total} tries from {len(plans)} starting placements, judged on gates and depth together. "
            f"It ended with {gates} two-qubit gates in {layers} layers. SWAPs are highlighted.",
            physical=True,
        ),
        Stage(
            "SWAPs merged",
            merged,
            "A SWAP beside a gate on the same two qubits is written together with it as two CX instead of four. "
            "The other SWAPs are written out as three CX each.",
            physical=True,
        ),
        Stage("Final", final, "One more cancellation pass. This is what would run on the chip.", physical=True),
    ]
    return Compiled(final, routed.placement, stages, routed)


def fitted_plans(tidy: Circuit, chip: Chip) -> list[tuple[list[int], list[random.Random | None]]]:
    """The mixed starts model's tries, plus two that start from a layout built from the circuit."""
    plans = mixed_plans(tidy, chip)
    weights = pair_weights(tidy)
    fit = exact_fit(weights, chip)
    if fit is not None:  # every pair already on a connection: one pass, and it adds no SWAPs
        plans.append((fit, [None]))
    plans.append((greedy(weights, chip), [None]))
    return plans


@model(
    "fitted",
    "Fitted starts",
    "The mixed starts model plus two tries that start from a layout built from the circuit: one where every "
    "pair of interacting qubits already sits on a connection, when such a layout exists, and one that places "
    "qubits one at a time next to their partners. It no longer depends on how the circuit's qubits are numbered.",
)
def fitted(circuit: Circuit, chip: Chip) -> Compiled:
    tidy = cancel(circuit)
    return _fewest_gates(circuit, tidy, chip, fitted_plans(tidy, chip))


# --- listing ----------------------------------------------------------------


def listing() -> list[dict]:
    return [{"key": m.key, "name": m.name, "description": m.description} for m in MODELS.values()]


def main() -> None:
    if "--json" in sys.argv:
        json.dump({"models": listing(), "default": DEFAULT_MODEL}, sys.stdout)
        return
    for m in MODELS.values():
        print(f"{m.key:12} {m.name}\n{'':12} {m.description}")


if __name__ == "__main__":
    main()
