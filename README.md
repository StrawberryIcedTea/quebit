# QueBit

A quantum circuit compiler built from the ground up. It takes a circuit and a chip layout, and inserts the SWAPs needed so every two-qubit gate runs on connected qubits, using as few extra gates as possible.

![two-qubit gates](https://img.shields.io/badge/two--qubit_gates-34%2C033-a8c7fa?style=flat&labelColor=374151)
![two-qubit depth](https://img.shields.io/badge/two--qubit_depth-10%2C828-c9b8fb?style=flat&labelColor=374151)
![compile time](https://img.shields.io/badge/compile_time-118.7_s-a3e4d1?style=flat&labelColor=374151)

Stats are for the main model, Mixed starts, totalled over the 66-case benchmark suite. Lower is better.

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
| Best of 8 tries | 35,282 | 10,688 | 44.5 s |
| **Mixed starts** | **34,033** | **10,828** | **118.7 s** |
| Depth-aware tries | 34,553 | 9,551 | 120.7 s |
| TKET 2.18.5 | 68,723 | 19,667 | 381.6 s |
| Qiskit 2.6.3 | 35,632 | 9,645 | 5.9 s |

How each model works, and the experiments behind them, are in [docs/](docs/index.md).

## Benchmarks

```bash
uv run quebit-bench --model roundtrip --label "r1: what changed"   # record a run
uv run --group baselines quebit-baselines                         # re-measure Qiskit and TKET
```

Runs are saved to `benchmarks/runs.json` and shown on the Iterations page.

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

The simulator's `apply_gate` and `probabilities` are not written yet, so the tests in `tests/test_sim.py` fail and the tests that simulate are skipped.
