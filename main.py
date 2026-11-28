#!/usr/bin/env python3
"""Memory Allocation Simulator - entry point.

Run without arguments for the interactive menu, or use a sub-command:

    python3 main.py                      # interactive menu
    python3 main.py classic              # textbook fixed-partition example
    python3 main.py run  -f data/dynamic_basic.txt -s best
    python3 main.py compare -f data/dynamic_basic.txt [--compact] [--charts]
    python3 main.py analyze              # all datasets -> results/
    python3 main.py benchmark --seeds 30 # many random workloads, mean +/- std
    python3 main.py generate -n 200 --seed 7 -o data/my_random.txt
    python3 main.py --help
"""

from __future__ import annotations

import argparse
import glob
import os
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)

from memsim import __version__  # noqa: E402
from memsim import analysis, workload as wlio  # noqa: E402
from memsim.errors import SimulatorError  # noqa: E402
from memsim.logger import LOG_FILE, get_logger  # noqa: E402
from memsim.memory import DynamicMemory, FixedPartitionMemory  # noqa: E402
from memsim.models import Workload, FIXED  # noqa: E402
from memsim.simulator import Simulator, compare  # noqa: E402
from memsim.strategies import STRATEGIES  # noqa: E402

log = get_logger("main")
DATA_DIR = os.path.join(ROOT, "data")
RESULTS_DIR = os.path.join(ROOT, "results")

BANNER_LINES = ["MEMORY ALLOCATION SIMULATOR  v{ver}",
                "First Fit | Best Fit | Worst Fit | Next Fit | Fragmentation",
                "ENCS303 Operating Systems Lab - Capstone - Section C"]


def banner(ver):
    width = 64
    rows = ["+" + "-" * width + "+"]
    rows += ["|" + line.format(ver=ver).center(width) + "|" for line in BANNER_LINES]
    return "\n" + "\n".join(rows + rows[:1])

STRATEGY_HELP = "first | best | worst | next   (or FF, BF, WF, NF)"


# ----------------------------------------------------------------------
# Shared actions (used by both the menu and the CLI)
# ----------------------------------------------------------------------
def classic_workload() -> Workload:
    """Silberschatz textbook exercise: partitions 100,500,200,300,600 KB and
    processes 212, 417, 112, 426 KB arriving in that order."""
    return wlio.load(os.path.join(DATA_DIR, "classic_fixed.json"))


def action_classic(show_maps=True):
    wl = classic_workload()
    print(f"\nWorkload : {wl.name}\nPartitions (KB): {wl.partitions}")
    print("Processes (KB): " + ", ".join(f"{e.pid}={e.size}" for e in wl.events))
    results = compare(wl)
    for r in results:
        print(f"\n== {r.strategy} ==")
        for row in r.rows:
            print(f"  {row.event:<14} -> {row.outcome:<8} partition at {row.address:>5}")
        mem = FixedPartitionMemory(wl.partitions, r.short.lower())
        for e in wl.events:
            mem.allocate(e.pid, e.size)
        print("  final layout:\n    " + mem.table().replace("\n", "\n    "))
        if show_maps:
            print("    " + mem.memory_map().replace("\n", "\n    "))
    print()
    print(analysis.table(results, "Summary - classic fixed partitions"))
    return results


def action_run(path, strategy, compact=False, maps=True, save=True):
    wl = wlio.load(path)
    r = Simulator(wl, strategy, compact_on_fail=compact, record_maps=maps).run()
    print(r.trace_text(with_maps=maps))
    if save:
        out = analysis.write_traces([r], os.path.join(RESULTS_DIR, "traces"))
        print(f"trace saved to {os.path.relpath(out[0], ROOT)}")
    return r


def action_compare(path, compact=False, charts=False, quiet=False):
    wl = wlio.load(path)
    results = compare(wl, compact_on_fail=compact)
    title = f"{wl.name}  ({wl.mode}, {wl.total_memory} KB, {wl.alloc_count} requests" + \
            (", compaction on" if compact else "") + ")"
    print(analysis.table(results, title))
    print("Best strategy per metric:")
    for k, v in analysis.best_by(results).items():
        print(f"  - {k:<36}: {v}")
    if charts:
        _save_outputs(wl, results, suffix="_compact" if compact else "")
    return results


def _save_outputs(wl, results, suffix=""):
    slug = analysis._slug(wl.name) + suffix
    analysis.write_csv(results, os.path.join(RESULTS_DIR, "tables", f"{slug}.csv"))
    analysis.write_json(results, os.path.join(RESULTS_DIR, "tables", f"{slug}.json"))
    analysis.write_traces(results, os.path.join(RESULTS_DIR, "traces"), suffix)
    if analysis.charts_available():
        cdir = os.path.join(RESULTS_DIR, "charts")
        analysis.chart_comparison(results, os.path.join(cdir, f"{slug}_comparison.png"),
                                  f"Strategy comparison - {wl.name}")
        if wl.mode != FIXED:
            analysis.chart_timeline(results, os.path.join(cdir, f"{slug}_timeline.png"),
                                    f"External fragmentation over time - {wl.name}")
        analysis.chart_memory_maps(results, os.path.join(cdir, f"{slug}_memory_map.png"),
                                   f"Final memory layout - {wl.name}")
    else:
        print("  (matplotlib not installed: charts skipped, tables and traces saved)")
    print(f"  outputs saved under results/ for '{wl.name}'")


def action_analyze():
    files = sorted(glob.glob(os.path.join(DATA_DIR, "*.txt")) +
                   glob.glob(os.path.join(DATA_DIR, "*.json")))
    all_rows = []
    for f in files:
        try:
            wl = wlio.load(f)
        except SimulatorError as exc:
            print(f"skip {os.path.basename(f)}: {exc}")
            continue
        print(f"\n### {os.path.basename(f)}")
        results = action_compare(f, charts=True)
        all_rows += results
        if wl.mode != FIXED:
            print()
            results_c = action_compare(f, compact=True, charts=True)
            all_rows += results_c
    if all_rows:
        analysis.write_csv(all_rows, os.path.join(RESULTS_DIR, "tables", "all_results.csv"))
        print(f"\ncombined table: results/tables/all_results.csv ({len(all_rows)} rows)")


def action_benchmark(seeds=30, n=400, memory=2048, min_size=10, max_size=250,
                     free_prob=0.45, load=0.85, charts=True):
    """Run every strategy on many random workloads and report mean +/- std."""
    seed_list = list(range(1, int(seeds) + 1))
    rows = []
    for compact in (False, True):
        stats = analysis.benchmark(seed_list, n, memory, min_size, max_size, free_prob,
                                   compact=compact, target_load=load)
        tag = "with compaction" if compact else "no compaction"
        title = (f"Benchmark: {len(seed_list)} random workloads x {n} requests, "
                 f"{memory} KB, sizes {min_size}-{max_size} KB, load {load} ({tag})")
        print(analysis.benchmark_table(stats, title))
        print()
        suffix = "_compact" if compact else ""
        analysis.benchmark_csv(stats, os.path.join(RESULTS_DIR, "tables", f"benchmark{suffix}.csv"))
        if charts and analysis.charts_available():
            analysis.chart_benchmark(stats, os.path.join(RESULTS_DIR, "charts",
                                                         f"benchmark{suffix}.png"),
                                     f"Mean of {len(seed_list)} random workloads "
                                     f"(error bar = 1 std dev, {tag})")
        rows.append(stats)
    return rows


def action_generate(n, memory, min_size, max_size, free_prob, seed, out):
    wl = wlio.generate(n, memory, min_size, max_size, free_prob, seed)
    wlio.save(wl, out)
    print(f"generated {len(wl.events)} events ({wl.alloc_count} allocations) -> "
          f"{os.path.relpath(out, os.getcwd())}")
    return wl


# ----------------------------------------------------------------------
# Interactive menu
# ----------------------------------------------------------------------
def ask(prompt, default=None):
    suffix = f" [{default}]" if default is not None else ""
    try:
        val = input(f"{prompt}{suffix}: ").strip()
    except EOFError:
        raise KeyboardInterrupt from None
    return val if val else ("" if default is None else str(default))


def pick_dataset():
    files = sorted(os.path.basename(p) for p in glob.glob(os.path.join(DATA_DIR, "*.*"))
                   if p.endswith((".txt", ".json")))
    for i, f in enumerate(files, 1):
        print(f"  {i:>2}. {f}")
    choice = ask("Dataset number or path", 1)
    if choice.isdigit() and 1 <= int(choice) <= len(files):
        return os.path.join(DATA_DIR, files[int(choice) - 1])
    return choice


def manual_mode():
    print("\nManual mode: build memory yourself.")
    kind = ask("Mode (d = dynamic, f = fixed)", "d").lower()
    strategy = ask(f"Strategy ({STRATEGY_HELP})", "first")
    if kind.startswith("f"):
        parts = ask("Partition sizes in KB, space separated", "100 500 200 300 600").split()
        mem = FixedPartitionMemory(parts, strategy)
    else:
        mem = DynamicMemory(ask("Total memory (KB)", 1024), strategy,
                            ask("Allocation unit (KB)", 1))
    print("Commands: a <pid> <kb> | f <pid> | c (compact) | s (show) | r (reset) | q (back)")
    while True:
        try:
            cmd = ask(f"memsim[{mem.strategy.short}]").split()
        except KeyboardInterrupt:
            print()
            return
        if not cmd:
            continue
        op = cmd[0].lower()
        try:
            if op in ("q", "quit", "exit"):
                return
            elif op in ("a", "alloc") and len(cmd) == 3:
                print("  " + str(mem.allocate(cmd[1], cmd[2])))
            elif op in ("f", "free") and len(cmd) == 2:
                b = mem.free(cmd[1])
                print(f"  freed {b.pid}: {b.size} KB at {b.start}")
            elif op in ("c", "compact"):
                print(f"  compaction moved {mem.compact()} KB")
            elif op in ("r", "reset"):
                mem.reset()
                print("  memory reset")
            elif op not in ("s", "show"):
                print("  unknown command")
                continue
            s = mem.stats()
            print(mem.memory_map())
            print(f"  free={s.free} KB holes={s.holes} largest={s.largest_hole} KB "
                  f"ext.frag={s.external_frag_pct}% int.frag={s.internal_frag} KB "
                  f"util={s.utilisation_pct}%")
        except SimulatorError as exc:
            print(f"  error: {exc}")
            log.warning("manual mode error: %s", exc)


def show_log(lines=25):
    if not os.path.exists(LOG_FILE):
        print("no log yet")
        return
    with open(LOG_FILE, encoding="utf-8") as fh:
        tail = fh.readlines()[-lines:]
    print("".join(tail))


MENU = """
 1. Classic textbook example (fixed partitions, all strategies)
 2. Run one dataset with one strategy (step-by-step trace)
 3. Compare all strategies on a dataset
 4. Compare with compaction enabled
 5. Manual mode (allocate / free / compact yourself)
 6. Generate a random workload
 7. Full analysis of all datasets (tables + charts)
 8. Benchmark: 30 random workloads, mean +/- std
 9. Show activity log
 0. Exit"""


def menu():
    print(banner(__version__))
    while True:
        print(MENU)
        try:
            choice = ask("Choose an option")
        except KeyboardInterrupt:
            print("\nbye")
            return 0
        try:
            if choice == "1":
                action_classic()
            elif choice == "2":
                path = pick_dataset()
                action_run(path, ask(f"Strategy ({STRATEGY_HELP})", "first"),
                           compact=ask("Compact on failure? (y/n)", "n").lower() == "y")
            elif choice == "3":
                action_compare(pick_dataset(), charts=ask("Save charts? (y/n)", "y") == "y")
            elif choice == "4":
                action_compare(pick_dataset(), compact=True,
                               charts=ask("Save charts? (y/n)", "y") == "y")
            elif choice == "5":
                manual_mode()
            elif choice == "6":
                out = ask("Output file", "data/random_custom.txt")
                action_generate(ask("Number of allocations", 100), ask("Memory (KB)", 1024),
                                ask("Min request (KB)", 10), ask("Max request (KB)", 200),
                                float(ask("Probability of FREE per step", 0.45)),
                                int(ask("Random seed", 42)),
                                out if os.path.isabs(out) else os.path.join(ROOT, out))
            elif choice == "7":
                action_analyze()
            elif choice == "8":
                action_benchmark(int(ask("Number of seeds", 30)))
            elif choice == "9":
                show_log()
            elif choice in ("0", "q", "quit", "exit"):
                print("bye")
                return 0
            else:
                print("Invalid option. Enter a number from 0 to 9.")
        except SimulatorError as exc:
            print(f"error: {exc}")
            log.warning("menu error: %s", exc)
        except ValueError as exc:
            print(f"error: invalid number ({exc})")
        except KeyboardInterrupt:
            print("\n(cancelled)")


# ----------------------------------------------------------------------
# CLI
# ----------------------------------------------------------------------
def build_parser():
    p = argparse.ArgumentParser(description="Memory Allocation Simulator (FF/BF/WF/NF)")
    p.add_argument("--version", action="version", version=f"memsim {__version__}")
    sub = p.add_subparsers(dest="cmd")
    sub.add_parser("menu", help="interactive menu (default)")
    sub.add_parser("classic", help="textbook fixed-partition example")
    r = sub.add_parser("run", help="run one dataset with one strategy")
    r.add_argument("-f", "--file", required=True)
    r.add_argument("-s", "--strategy", default="first", help=STRATEGY_HELP)
    r.add_argument("--compact", action="store_true", help="compact on external-frag failure")
    r.add_argument("--no-maps", action="store_true", help="hide ASCII memory maps")
    c = sub.add_parser("compare", help="compare all strategies on a dataset")
    c.add_argument("-f", "--file", required=True)
    c.add_argument("--compact", action="store_true")
    c.add_argument("--charts", action="store_true", help="save CSV/JSON/charts in results/")
    sub.add_parser("analyze", help="compare all strategies on every dataset in data/")
    b = sub.add_parser("benchmark", help="mean/std over many random workloads")
    b.add_argument("--seeds", type=int, default=30)
    b.add_argument("-n", "--allocations", type=int, default=400)
    b.add_argument("-m", "--memory", type=int, default=2048)
    b.add_argument("--min", type=int, default=10)
    b.add_argument("--max", type=int, default=250)
    b.add_argument("-p", "--free-prob", type=float, default=0.45)
    b.add_argument("--load", type=float, default=0.85,
                   help="target memory load 0-1 (default 0.85)")
    g = sub.add_parser("generate", help="create a random dynamic workload")
    g.add_argument("-n", "--allocations", type=int, default=100)
    g.add_argument("-m", "--memory", type=int, default=1024)
    g.add_argument("--min", type=int, default=10)
    g.add_argument("--max", type=int, default=200)
    g.add_argument("-p", "--free-prob", type=float, default=0.45)
    g.add_argument("--seed", type=int, default=42)
    g.add_argument("-o", "--out", default=os.path.join("data", "random_custom.txt"))
    sub.add_parser("strategies", help="list available strategies")
    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    try:
        if args.cmd in (None, "menu"):
            return menu()
        if args.cmd == "classic":
            action_classic()
        elif args.cmd == "run":
            action_run(args.file, args.strategy, args.compact, not args.no_maps)
        elif args.cmd == "compare":
            action_compare(args.file, args.compact, args.charts)
        elif args.cmd == "analyze":
            action_analyze()
        elif args.cmd == "benchmark":
            action_benchmark(args.seeds, args.allocations, args.memory, args.min, args.max,
                             args.free_prob, args.load)
        elif args.cmd == "generate":
            action_generate(args.allocations, args.memory, args.min, args.max,
                            args.free_prob, args.seed, args.out)
        elif args.cmd == "strategies":
            for k, cls in STRATEGIES.items():
                print(f"{k:<6} {cls.short}  {cls.name:<10} {cls.__doc__.strip()}")
        return 0
    except SimulatorError as exc:
        print(f"error: {exc}", file=sys.stderr)
        log.error("cli error: %s", exc)
        return 2


if __name__ == "__main__":
    sys.exit(main())
