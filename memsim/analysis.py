"""Analysis and reporting: comparison tables, CSV/JSON export and charts.

Charts need matplotlib. If it is not installed, tables and CSV files are
still produced and the user gets a one-line notice.
"""

from __future__ import annotations

import csv
import json
import logging
import os
from typing import List

from .logger import get_logger
from .simulator import SimulationResult

log = get_logger(__name__)

TABLE_COLS = [
    ("Strategy", "strategy", "{}"),
    ("Alloc", "allocated", "{}"),
    ("Fail", "failed", "{}"),
    ("ExtFail", "ext_frag_failures", "{}"),
    ("Success%", "success_rate_pct", "{:.1f}"),
    ("AvgUtil%", "avg_utilisation_pct", "{:.1f}"),
    ("AvgExt%", "avg_external_frag_pct", "{:.1f}"),
    ("IntFrag", "final_internal_frag_kb", "{}"),
    ("AvgHoles", "avg_holes", "{:.1f}"),
    ("Examined", "avg_holes_examined", "{:.2f}"),
]

# Colour-blind-safe palette (Okabe-Ito), one fixed colour per strategy.
COLORS = {"First Fit": "#0072B2", "Best Fit": "#009E73",
          "Worst Fit": "#D55E00", "Next Fit": "#CC79A7"}


def table(results: List[SimulationResult], title: str = "") -> str:
    rows = [r.summary() for r in results]
    cells = [[fmt.format(row[key]) for _, key, fmt in TABLE_COLS] for row in rows]
    heads = [h for h, _, _ in TABLE_COLS]
    widths = [max(len(heads[i]), *(len(c[i]) for c in cells)) for i in range(len(heads))]
    sep = "+" + "+".join("-" * (w + 2) for w in widths) + "+"

    def line(vals):
        return "| " + " | ".join(v.ljust(w) if i == 0 else v.rjust(w)
                                 for i, (v, w) in enumerate(zip(vals, widths))) + " |"

    out = []
    if title:
        out.append(title)
    out += [sep, line(heads), sep] + [line(c) for c in cells] + [sep]
    return "\n".join(out)


def best_by(results: List[SimulationResult]) -> dict:
    """Pick the winning strategy for each key metric (ties -> all names)."""
    def winners(key, high=True):
        vals = {r.strategy: r.summary()[key] for r in results}
        target = max(vals.values()) if high else min(vals.values())
        return ", ".join(k for k, v in vals.items() if v == target)
    return {
        "most allocations": winners("allocated"),
        "lowest avg external fragmentation": winners("avg_external_frag_pct", high=False),
        "highest avg utilisation": winners("avg_utilisation_pct"),
        "lowest internal fragmentation": winners("final_internal_frag_kb", high=False),
        "fewest holes examined": winners("avg_holes_examined", high=False),
    }


def write_csv(results: List[SimulationResult], path: str) -> None:
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    rows = [r.summary() for r in results]
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)


def write_json(results: List[SimulationResult], path: str) -> None:
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump([r.summary() for r in results], fh, indent=2)


def write_traces(results: List[SimulationResult], folder: str, suffix: str = "") -> List[str]:
    os.makedirs(folder, exist_ok=True)
    paths = []
    for r in results:
        p = os.path.join(folder, f"{_slug(r.workload)}{suffix}_{r.short}.txt")
        with open(p, "w", encoding="utf-8") as fh:
            fh.write(r.trace_text())
        paths.append(p)
    return paths


def _slug(text: str) -> str:
    s = "".join(c if c.isalnum() else "_" for c in text.lower())
    while "__" in s:
        s = s.replace("__", "_")
    return s.strip("_")


def _plt():
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        return plt
    except ImportError:
        return None


def charts_available() -> bool:
    return _plt() is not None


def chart_comparison(results: List[SimulationResult], path: str, title: str) -> bool:
    """2x2 bar charts: success rate, avg external frag, avg utilisation, search cost."""
    plt = _plt()
    if plt is None:
        return False
    names = [r.strategy for r in results]
    colors = [COLORS.get(n, "#777777") for n in names]
    panels = [
        ("Allocation success rate (%)", [r.success_rate for r in results], "{:.1f}"),
        ("Avg external fragmentation (%)", [r.avg_external_frag for r in results], "{:.1f}"),
        ("Avg memory utilisation (%)", [r.avg_utilisation for r in results], "{:.1f}"),
        ("Avg holes examined per request", [r.avg_examined for r in results], "{:.2f}"),
    ]
    fig, axes = plt.subplots(2, 2, figsize=(10, 7))
    for ax, (label, vals, fmt) in zip(axes.flat, panels):
        bars = ax.bar(names, vals, color=colors, width=0.6)
        ax.set_title(label, fontsize=11)
        ax.spines[["top", "right"]].set_visible(False)
        ax.grid(axis="y", alpha=0.3)
        ax.set_axisbelow(True)
        top = max(vals) if vals and max(vals) > 0 else 1
        ax.set_ylim(0, top * 1.18)
        for b, v in zip(bars, vals):
            ax.text(b.get_x() + b.get_width() / 2, b.get_height() + top * 0.02,
                    fmt.format(v), ha="center", fontsize=9)
    fig.suptitle(title, fontsize=13, fontweight="bold")
    fig.tight_layout()
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    fig.savefig(path, dpi=150)
    plt.close(fig)
    log.info("chart written %s", path)
    return True


def chart_timeline(results: List[SimulationResult], path: str, title: str) -> bool:
    """External fragmentation % after every event, one line per strategy."""
    plt = _plt()
    if plt is None:
        return False
    fig, ax = plt.subplots(figsize=(10, 4.2))
    for r in results:
        ax.plot([row.step for row in r.rows], [row.snap.external_frag_pct for row in r.rows],
                label=r.strategy, color=COLORS.get(r.strategy), linewidth=1.6)
    ax.set_xlabel("Event number")
    ax.set_ylabel("External fragmentation (%)")
    ax.set_title(title, fontsize=12, fontweight="bold")
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(alpha=0.3)
    ax.legend(frameon=False, ncol=4, loc="upper left")
    ax.set_ylim(0, 105)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return True


def chart_memory_maps(results: List[SimulationResult], path: str, title: str) -> bool:
    """Final memory layout of each strategy as a horizontal stacked bar."""
    plt = _plt()
    if plt is None:
        return False
    import matplotlib.patches as mpatches
    fig, ax = plt.subplots(figsize=(10, 0.8 + 0.75 * len(results)))
    for y, r in enumerate(results):
        for b in r.final_blocks:
            if b.is_free:
                ax.barh(y, b.size, left=b.start, color="#E8E8E8", edgecolor="#999999",
                        linewidth=0.6, hatch="///")
            else:
                col = COLORS.get(r.strategy, "#777")
                ax.barh(y, b.requested, left=b.start, color=col, edgecolor="white", linewidth=0.8)
                if b.internal_waste:
                    ax.barh(y, b.internal_waste, left=b.start + b.requested, color=col,
                            alpha=0.35, edgecolor="white", linewidth=0.8)
                if b.size / r.total > 0.045:
                    ax.text(b.start + b.size / 2, y, b.pid, ha="center", va="center",
                            fontsize=7, color="white")
    ax.set_yticks(range(len(results)))
    ax.set_yticklabels([r.strategy for r in results])
    ax.invert_yaxis()
    ax.set_xlim(0, results[0].total if results else 1)
    ax.set_xlabel("Address (KB)")
    ax.set_title(title, fontsize=12, fontweight="bold")
    ax.spines[["top", "right"]].set_visible(False)
    handles = [mpatches.Patch(facecolor="#E8E8E8", edgecolor="#999", hatch="///",
                              label="free hole (external fragmentation)")]
    if any(b.internal_waste for r in results for b in r.final_blocks):
        handles.append(mpatches.Patch(facecolor="#888888", alpha=0.35,
                                      label="unused part of block (internal fragmentation)"))
    ax.legend(handles=handles, frameon=False, loc="lower right", bbox_to_anchor=(1, 1.0),
              ncol=2, fontsize=8)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return True


# ----------------------------------------------------------------------
# Multi-seed benchmark: many random workloads, mean and spread per strategy
# ----------------------------------------------------------------------
BENCH_METRICS = [
    ("success_rate_pct", "Success %"),
    ("avg_utilisation_pct", "Avg util %"),
    ("avg_external_frag_pct", "Avg ext frag %"),
    ("ext_frag_failures", "Ext-frag fails"),
    ("avg_holes_examined", "Holes examined"),
    ("compactions", "Compactions"),
]


def benchmark(seeds, n_alloc, memory, min_size, max_size, free_prob,
              strategies=("first", "best", "worst", "next"), compact=False, target_load=None):
    """Return {strategy name: {metric: [value per seed]}}."""
    from .simulator import compare
    from . import workload as wlio
    out = {}
    # Hundreds of thousands of per-request lines would bury the useful log
    # entries, so the benchmark logs one summary line instead.
    root = get_logger()
    old_level = root.level
    root.setLevel(logging.WARNING)
    try:
        _bench_loop(out, seeds, n_alloc, memory, min_size, max_size, free_prob,
                    strategies, compact, target_load, wlio, compare)
    finally:
        root.setLevel(old_level)
    log.info("BENCHMARK seeds=%d requests=%d memory=%d compact=%s load=%s",
             len(seeds), n_alloc, memory, compact, target_load)
    return out


def _bench_loop(out, seeds, n_alloc, memory, min_size, max_size, free_prob,
                strategies, compact, target_load, wlio, compare):
    for seed in seeds:
        wl = wlio.generate(n_alloc, memory, min_size, max_size, free_prob, seed,
                           target_load=target_load)
        for r in compare(wl, strategies, compact_on_fail=compact, record_maps=False):
            d = out.setdefault(r.strategy, {k: [] for k, _ in BENCH_METRICS})
            s = r.summary()
            for k, _ in BENCH_METRICS:
                d[k].append(s[k])


def benchmark_table(stats, title=""):
    from statistics import mean, pstdev
    heads = ["Strategy"] + [label for _, label in BENCH_METRICS]
    rows = []
    for name, d in stats.items():
        rows.append([name] + [f"{mean(d[k]):.2f} +/- {pstdev(d[k]):.2f}" for k, _ in BENCH_METRICS])
    widths = [max(len(h), *(len(r[i]) for r in rows)) for i, h in enumerate(heads)]
    sep = "+" + "+".join("-" * (w + 2) for w in widths) + "+"
    fmt = lambda vals: "| " + " | ".join(v.ljust(w) if i == 0 else v.rjust(w)  # noqa: E731
                                         for i, (v, w) in enumerate(zip(vals, widths))) + " |"
    return "\n".join(([title] if title else []) + [sep, fmt(heads), sep] +
                     [fmt(r) for r in rows] + [sep])


def benchmark_csv(stats, path):
    from statistics import mean, pstdev
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["strategy"] + [f"{k}_{x}" for k, _ in BENCH_METRICS for x in ("mean", "std")])
        for name, d in stats.items():
            w.writerow([name] + [f"{f(d[k]):.4f}" for k, _ in BENCH_METRICS
                                 for f in (mean, pstdev)])


def chart_benchmark(stats, path, title):
    plt = _plt()
    if plt is None:
        return False
    from statistics import mean, pstdev
    names = list(stats)
    colors = [COLORS.get(n, "#777") for n in names]
    keys = [m for m in BENCH_METRICS if m[0] not in ("ext_frag_failures", "compactions")]
    fig, axes = plt.subplots(1, len(keys), figsize=(13, 3.9))
    for ax, (k, label) in zip(axes, keys):
        means = [mean(stats[n][k]) for n in names]
        sds = [pstdev(stats[n][k]) for n in names]
        bars = ax.bar(range(len(names)), means, yerr=sds, capsize=4, color=colors, width=0.62,
                      error_kw={"elinewidth": 1, "ecolor": "#333"})
        ax.set_xticks(range(len(names)))
        ax.set_xticklabels([n.replace(" Fit", "\nFit") for n in names], fontsize=9)
        ax.set_title(label, fontsize=10.5)
        ax.spines[["top", "right"]].set_visible(False)
        ax.grid(axis="y", alpha=0.3)
        ax.set_axisbelow(True)
        lo = min(m - s for m, s in zip(means, sds))
        hi = max(m + s for m, s in zip(means, sds))
        pad = (hi - lo) * 0.35 or 1
        ax.set_ylim(max(0, lo - pad), hi + pad)
        for b, m in zip(bars, means):
            ax.text(b.get_x() + b.get_width() / 2, ax.get_ylim()[0] + (hi + pad - ax.get_ylim()[0]) * 0.03,
                    f"{m:.1f}" if m >= 10 else f"{m:.2f}", ha="center", fontsize=8.5,
                    color="white", fontweight="bold")
    fig.suptitle(title, fontsize=12, fontweight="bold")
    fig.tight_layout()
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return True
