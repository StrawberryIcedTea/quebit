# QueBit

A quantum circuit compiler built from the ground up. It takes a circuit and a chip layout, and inserts the SWAPs needed so every two-qubit gate runs on connected qubits, using as few extra gates as possible.

![two-qubit gates](https://img.shields.io/badge/two--qubit_gates-33%2C882-a8c7fa?style=flat&labelColor=374151)
![two-qubit depth](https://img.shields.io/badge/two--qubit_depth-10%2C765-c9b8fb?style=flat&labelColor=374151)
![compile time](https://img.shields.io/badge/compile_time-91.6_s-a3e4d1?style=flat&labelColor=374151)

Stats are for the main model, Fitted starts, totalled over the 66-case benchmark suite. Lower is better.

## Quick Start

**API** (the compiler, in Python):
```bash
uv sync
uv run quebit-web
```

**Interface** (separate terminal):
```bash
cd src/frontend
npm install
npm run dev
```

Services will be available at:
- Interface: http://localhost:3000
- API: http://localhost:8642

## Core Features

- **Models**: Named compilers that can be compared side by side
- **Pipeline view**: See what each pass of a model does to a circuit
- **Routing view**: Step through every SWAP on a drawing of the chip
- **Iterations**: Record a benchmark run each time a model changes
- **Industry baselines**: Qiskit and TKET measured on the same cases
- **Benchmark suite**: Browse every benchmark circuit and see which of its qubits have to meet
- **Held-out suite**: A second set of circuits nothing was tuned on, to check a gain is real
- **Accuracy estimate**: What gate counts and depth would mean on a real chip
- **Docs**: Every model and experiment written up, readable in the interface
- **Chips**: Line, ring, grid, star, fully connected and heavy-hex layouts

## Models

Totals over the 66-case suite (6 circuit families, 8 to 64 qubits, line, grid and heavy-hex chips).

| Model | Two-qubit gates | Two-qubit depth | Compile time |
|---|---|---|---|
| Naive router | 126,975 | 50,059 | 0.5 s |
| Chunk router | 106,360 | 28,902 | 6.0 s |
| Adaptive chunk | 83,698 | 29,308 | 40.9 s |
| Per-qubit router | 70,550 | 20,492 | 3.1 s |
| Round-trip placement | 59,324 | 17,379 | 12.2 s |
| SWAP merging | 46,558 | 14,653 | 11.8 s |
| Commuting gates | 38,000 | 12,025 | 11.8 s |
| Best of 8 tries | 35,282 | 10,688 | 42.9 s |
| Mixed starts | 34,033 | 10,828 | 84.4 s |
| Depth-aware tries | 34,553 | 9,551 | 88.3 s |
| **Fitted starts** | **33,882** | **10,765** | **91.6 s** |
| TKET 2.18.5 | 68,723 | 19,667 | 381.6 s |
| Qiskit 2.6.3 | 35,632 | 9,645 | 5.9 s |

How each model works, and the experiments behind them, are in [docs/](docs/index.md).

## Benchmarks

```bash
uv run quebit-bench --model roundtrip --label "r1: what changed"   # record a run
uv run --group baselines quebit-baselines                         # re-measure Qiskit and TKET
uv run quebit-bench --model mixed --held-out                      # check a model on circuits nothing was tuned on
```

Runs are saved to `benchmarks/runs.json` and shown on the Iterations page. Held-out results are saved to `benchmarks/held_out.json` and shown on the Industry baselines page; see [docs/held-out.md](docs/held-out.md).

## Project Structure

```
├── src/quebit/
│   ├── circuit.py        # Gates, circuits and the text parser
│   ├── compiler.py       # Chip layouts and the shared passes
│   ├── chunk_router.py   # Chunk router
│   ├── qubit_router.py   # Per-qubit router
│   ├── placement.py      # Starting placement
│   ├── models.py         # The registered models
│   ├── bench.py          # Benchmark suite and run recorder
│   ├── baselines.py      # Qiskit and TKET measurements
│   ├── sim.py            # State-vector simulator
│   ├── fidelity.py       # Estimated accuracy on a real chip
│   ├── verify.py         # Checks a compiled circuit is still correct
│   └── web/              # The API the interface calls
├── src/frontend/         # Next.js interface
│   └── src/
│       ├── app/          # The pages (App Router)
│       ├── components/   # Charts, compiler views, docs viewer, shadcn/ui
│       └── lib/          # API client, types and the docs loader
├── docs/                 # Models and experiments, in markdown
├── experiments/          # One-off experiments and their data
├── benchmarks/           # Recorded runs and baselines
└── tests/
```

## Tests

```bash
uv run pytest
```

The tests that compile a circuit also simulate it before and after, to check the result is unchanged.
