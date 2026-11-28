# Memory Allocation Simulator

**First Fit · Best Fit · Worst Fit · Next Fit · Fragmentation analysis**

Capstone project for **ENCS303 Operating Systems Lab (Section C)**.
An integrated Python + Bash application that simulates contiguous memory allocation in an operating system, measures internal and external fragmentation, and compares the placement strategies with tables and charts.

| Member | Roll no. | Role |
|---|---|---|
| Ansh (lead) | 2401010041 | Memory managers, strategies, integration |
| Rahul | 2401010003 | Fragmentation metrics, datasets, analysis and charts |
| Sagar | 2401010068 | Validation, logging, Bash scripts, tests, docs |

Instructor: Syed Naseer Ahmad Shah · Coordinator: Atisha Dahiya · Full split in [CONTRIBUTORS.md](CONTRIBUTORS.md).

📄 **Report:** [docs/Capstone_Report_Memory_Allocation_Simulator.pdf](docs/Capstone_Report_Memory_Allocation_Simulator.pdf)

---

## 1. What it does

- **Two memory models**
  - *Dynamic (variable) partitioning* – one contiguous memory; holes are split on allocation and merged (coalesced) on free. Optional **compaction**. Optional **allocation unit** (for example 16 KB) to show internal fragmentation in dynamic memory.
  - *Fixed partitioning* – partition sizes set at start-up; one process per partition; shows **internal fragmentation**.
- **Four placement strategies** – First Fit, Best Fit, Worst Fit, Next Fit.
- **Fragmentation metrics** after every event – free KB, number of holes, largest hole, external fragmentation %, internal fragmentation KB, utilisation %, and failures caused by external fragmentation.
- **Step-by-step traces** with an ASCII memory map after each event.
- **Analysis** – comparison tables, CSV/JSON export, bar charts, fragmentation-over-time charts, final memory-layout charts, and a **30-workload benchmark** (mean ± standard deviation).
- **Interactive menu**, a command-line interface, and a **Bash launcher** (`run.sh`). The Bash script `scripts/system_memory.sh` reads the real RAM of the machine (Linux `/proc/meminfo`, macOS `sysctl`/`vm_stat`) and simulates a memory of that size.
- **Reliability** – input validation, custom exceptions, clear error messages with file and line numbers, activity log in `logs/memsim.log`, and **69 unit tests**.

## 2. Requirements

- Python **3.8 or newer** (the simulator uses only the standard library).
- Bash (macOS, Linux, or Git Bash / WSL on Windows).
- *Optional:* `matplotlib` for PNG charts. Without it, tables, CSV files and traces still work.

```bash
pip install -r requirements.txt
```

## 3. How to run

```bash
git clone https://github.com/AnshChhikara001/memory-allocation-simulator.git
cd memory-allocation-simulator
chmod +x run.sh scripts/*.sh
./run.sh            # interactive menu
```

| Command | What it does |
|---|---|
| `./run.sh` or `./run.sh menu` | Interactive menu |
| `./run.sh classic` | Textbook fixed-partition exercise with all four strategies |
| `./run.sh run data/dynamic_basic.txt best` | One dataset, one strategy, full trace with memory maps |
| `./run.sh compare data/dynamic_mixed.txt` | All strategies on one dataset, saves tables and charts |
| `./run.sh analyze` | Every dataset (with and without compaction) plus the benchmark → `results/` |
| `./run.sh benchmark` | 30 random workloads, mean ± std per strategy |
| `./run.sh sysmem` | Simulates a memory the size of this machine's RAM |
| `./run.sh test` | Runs the unit tests and saves `results/test_report.txt` |
| `./run.sh check` | Checks Python and matplotlib |
| `./run.sh clean` | Deletes generated results and logs |

Python can also be called directly: `python3 main.py --help`, `python3 main.py run -f data/classic_dynamic.txt -s worst --compact`, `python3 main.py generate -n 200 --seed 5 -o data/my.txt`.

### Menu

```
 1. Classic textbook example (fixed partitions, all strategies)
 2. Run one dataset with one strategy (step-by-step trace)
 3. Compare all strategies on a dataset
 4. Compare with compaction enabled
 5. Manual mode (allocate / free / compact yourself)
 6. Generate a random workload
 7. Full analysis of all datasets (tables + charts)
 8. Benchmark: 30 random workloads, mean +/- std
 9. Show activity log
 0. Exit
```

Manual mode commands: `a <pid> <kb>` allocate, `f <pid>` free, `c` compact, `s` show, `r` reset, `q` back.

## 4. Input format (sample input)

Text file (`#` starts a comment):

```text
NAME   Dynamic basic
MEMORY 1024          # dynamic mode, total KB   (or: PARTITIONS 100 500 200 300 600)
UNIT   1             # optional allocation unit
ALLOC  P1 120
ALLOC  P2 200
FREE   P2
COMPACT              # dynamic mode only
```

JSON file:

```json
{"name": "Classic fixed partitions", "mode": "fixed",
 "partitions": [100, 500, 200, 300, 600],
 "processes": [{"pid": "P1", "size": 212}, {"pid": "P2", "size": 417}]}
```

### Datasets in `data/`

| File | Mode | Purpose |
|---|---|---|
| `classic_fixed.json` | fixed | Textbook: partitions 100/500/200/300/600 KB, processes 212/417/112/426 KB |
| `classic_dynamic.txt` | dynamic | Same exercise with variable partitions (holes are split) |
| `dynamic_basic.txt` | dynamic | Split, coalesce, external-fragmentation failure, explicit compaction |
| `dynamic_mixed.txt` | dynamic | Medium hand-made workload with scattered holes |
| `fixed_lab.json` | fixed | 8 fixed partitions with arrivals and departures |
| `random_small.txt` | dynamic | 60 random requests (seed 7) |
| `random_large.txt` | dynamic | 500 random requests, overloaded memory (seed 2024) |
| `random_small_requests.txt` | dynamic | 200 requests with a 16 KB allocation unit (seed 11) |

Invalid and boundary inputs used by the tests are in `tests/fixtures/`.

## 5. Project structure

```
memory-allocation-simulator/
├── main.py                 # menu + CLI (entry point)
├── run.sh                  # Bash launcher
├── scripts/system_memory.sh# Bash: read real RAM, run simulation
├── memsim/
│   ├── models.py           # Block, Event, Workload data structures
│   ├── strategies.py       # First/Best/Worst/Next Fit
│   ├── memory.py           # DynamicMemory, FixedPartitionMemory
│   ├── fragmentation.py    # metrics (internal/external fragmentation)
│   ├── simulator.py        # replays a workload, builds traces + summary
│   ├── workload.py         # file parser, random generator
│   ├── analysis.py         # tables, CSV/JSON, charts, benchmark
│   ├── validation.py       # input checks
│   ├── errors.py           # exception hierarchy
│   └── logger.py           # activity log (logs/memsim.log)
├── data/                   # sample inputs
├── tests/                  # 69 unit tests + fixtures
├── results/                # output traces, tables, charts, test report
└── docs/                   # report PDF, design notes, screenshots
```

Architecture, data structures and workflow: [docs/DESIGN.md](docs/DESIGN.md).

## 6. Metrics

| Metric | Definition |
|---|---|
| Success % | allocated requests / all requests × 100 |
| Utilisation % | KB requested by live processes / total KB × 100 (average over all events) |
| External fragmentation % | (1 − largest hole / total free) × 100 (average over all events) |
| ExtFail | requests that failed although total free memory was enough |
| Internal fragmentation | Σ (block size − requested size) over allocated blocks |
| Holes examined | free holes checked per request (search cost) |

## 7. Key results

Benchmark: 30 random workloads × 400 requests, 2048 KB memory, request sizes 10–250 KB, target load 85 %, no compaction (`./run.sh benchmark`):

| Strategy | Success % | Avg util % | Avg ext. frag % | Ext-frag failures | Holes examined |
|---|---|---|---|---|---|
| First Fit | 95.07 ± 1.10 | 54.62 ± 4.02 | 43.33 ± 4.05 | 19.67 ± 4.40 | 2.94 ± 0.25 |
| **Best Fit** | **95.62 ± 1.07** | **55.62 ± 4.13** | **40.54 ± 3.63** | **17.30 ± 4.31** | 4.79 ± 0.44 |
| Worst Fit | 92.64 ± 1.55 | 52.04 ± 3.52 | 57.91 ± 4.12 | 29.40 ± 6.21 | 4.73 ± 0.44 |
| Next Fit | 94.47 ± 1.01 | 53.87 ± 3.79 | 50.85 ± 4.01 | 22.03 ± 4.04 | **1.85 ± 0.14** |

- **Best Fit** gives the lowest external fragmentation and the most successful allocations; it is also the only strategy that places all four processes in the textbook exercise.
- **First Fit** is almost as good as Best Fit and searches fewer holes.
- **Worst Fit** is the worst on every fragmentation metric: it breaks up the large holes that big requests need.
- **Next Fit** is the fastest search but spreads small holes over the whole memory.
- **Compaction** removes all external-fragmentation failures (success 95 % → 99.6 %), at the cost of about 20–33 compactions per workload.

![benchmark](results/charts/benchmark.png)
![timeline](results/charts/dynamic_mixed_timeline.png)
![layout](results/charts/classic_fixed_partitions_memory_map.png)

## 8. Output evidence

- `results/traces/` – step-by-step trace for every dataset and strategy
- `results/tables/` – CSV/JSON summaries, `all_results.csv`, `benchmark.csv`
- `results/charts/` – all PNG charts
- `results/test_report.txt` – unit-test output (69 tests, all pass)
- `results/analysis_output.txt`, `classic_output.txt`, `sysmem_output.txt` – console output
- `results/sample_activity_log.txt` – extract of the activity log
- `docs/screenshots/` – terminal screenshots of each feature

| | |
|---|---|
| ![menu](docs/screenshots/01_menu.png) | ![manual](docs/screenshots/05_manual.png) |
| ![compare](docs/screenshots/04_compare.png) | ![tests](docs/screenshots/07_tests.png) |

## 9. Testing

```bash
./run.sh test                         # or: python3 -m unittest discover -s tests -v
```

The tests cover **valid** inputs (textbook answers for every strategy, split, coalesce, compaction), **invalid** inputs (negative, zero, float and text sizes, bad process ids, unknown commands, malformed JSON, FREE before ALLOC, duplicate ALLOC, COMPACT in fixed mode) and **boundary** inputs (request of exactly all memory, 1 KB requests, memory + 1 KB, exact-fit holes, allocation unit larger than memory). A strict mode checks the block-list invariants (no gaps, no overlaps, sizes add up) after every event in 60 random runs (15 seeds × 4 strategies).

## 10. References

1. A. Silberschatz, P. B. Galvin, G. Gagne, *Operating System Concepts*, 10th ed., Wiley, 2018 – Ch. 9, Main Memory.
2. A. S. Tanenbaum, H. Bos, *Modern Operating Systems*, 4th ed., Pearson, 2015 – Ch. 3, Memory Management.
3. D. E. Knuth, *The Art of Computer Programming, Vol. 1*, 3rd ed., Addison-Wesley, 1997 – §2.5, Dynamic Storage Allocation.
4. P. R. Wilson et al., "Dynamic Storage Allocation: A Survey and Critical Review", IWMM 1995.

License: MIT.
