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
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from quebit import compiler
from quebit.circuit import Circuit
from quebit.compiler import Chip, Compiled, compile_circuit

DEFAULT_MODEL = "naive"


@dataclass(frozen=True)
class Model:
    key: str  # short, permanent id, stored with every benchmark run
    name: str  # what the interface shows
    description: str
    compile: Callable[[Circuit, Chip], Compiled]

    def code_hash(self) -> str:
        """Fingerprint of the code this model runs: the shared passes plus its own file."""
        files = {Path(compiler.__file__), Path(inspect.getsourcefile(self.compile))}
        digest = hashlib.sha1()
        for path in sorted(files):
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
