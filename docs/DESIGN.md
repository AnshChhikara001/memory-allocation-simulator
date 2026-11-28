# Design and implementation plan (Phase 1)

## Problem
An operating system must place each process in a contiguous block of main memory.
When processes arrive and leave, free memory breaks into holes. The placement
strategy decides which hole a new process gets, and that choice controls how much
memory is wasted (fragmentation) and how many requests fail. The project builds
a simulator that makes these effects visible and measurable.

## Modules

| Layer | Module | Responsibility |
|---|---|---|
| Interface | `main.py`, `run.sh` | Menu, CLI sub-commands, Bash launcher |
| Bash integration | `scripts/system_memory.sh` | Reads real RAM (Linux/macOS), runs a simulation sized to it |
| Engine | `simulator.py` | Replays a workload against one strategy, records trace and summary |
| Memory | `memory.py` | `DynamicMemory` (split/coalesce/compact) and `FixedPartitionMemory` |
| Policy | `strategies.py` | First, Best, Worst, Next Fit – each returns the chosen hole and the search cost |
| Metrics | `fragmentation.py` | Snapshot of free KB, holes, largest hole, internal/external fragmentation, utilisation |
| Input | `workload.py`, `validation.py` | Parse `.txt`/`.json`, generate random workloads, validate every value |
| Reporting | `analysis.py` | Tables, CSV/JSON, charts, multi-seed benchmark |
| Reliability | `errors.py`, `logger.py` | Exception hierarchy, rotating activity log |

## Workflow

```
 input file / menu / random generator
            │
            ▼
   workload.py  ──validate──►  Workload(mode, memory|partitions, unit, events[])
            │
            ▼
   simulator.py  ── for each strategy ──►  memory.py  ◄──  strategies.py
            │            (ALLOC / FREE / COMPACT)          (choose hole)
            │                    │
            │                    ▼
            │            fragmentation.py  (snapshot after every event)
            ▼
   SimulationResult (trace rows + summary)
            │
            ▼
   analysis.py ──► console table, results/traces, results/tables, results/charts
                         logger.py ──► logs/memsim.log
```

## Data structures

- `Block(start, size, pid, requested)` – one region of memory. `pid=None` means a free hole. `size - requested` is internal fragmentation.
- `blocks: List[Block]` – the whole memory, sorted by address. Invariants: no gaps, no overlaps, sizes add up to total, one block per process. The strict mode checks them after every event.
- `Event(op, pid, size)` – `ALLOC`, `FREE` or `COMPACT`.
- `Workload(name, mode, memory, partitions, unit, events)` – one complete input.
- `Snapshot` – metrics at one moment. `SimulationResult` – trace rows plus aggregate metrics.

## Algorithms

| Strategy | Rule | Search cost |
|---|---|---|
| First Fit | first free hole with size ≥ request | stops at first fit |
| Best Fit | smallest free hole with size ≥ request (exact fit stops early) | scans all holes |
| Worst Fit | largest free hole | scans all holes |
| Next Fit | like First Fit, starting after the last placed block, wraps round | stops at first fit |

- **Allocate (dynamic):** round request up to the allocation unit, choose hole, split off the leftover as a new hole.
- **Free (dynamic):** mark block free, merge with free neighbour on the right, then on the left.
- **Compact:** slide all allocated blocks to address 0; one hole remains at the top.
- **Fixed partitions:** the whole partition is given to the process; nothing is split or merged.

## Implementation plan (as followed)

1. Data structures and strategies with unit tests on textbook examples.
2. Dynamic and fixed memory managers; invariants checked by tests.
3. Workload parser, validator and seeded random generator.
4. Simulation engine and metrics.
5. Analysis output: tables, CSV, charts, benchmark.
6. Menu, CLI, Bash launcher and system-memory script.
7. Logging, error handling, invalid/boundary test cases.
8. README, screenshots, report.
