"""Simulation engine: replays a Workload against one strategy and records a
step-by-step trace plus summary metrics."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Dict, List

from .errors import UnknownProcessError
from .fragmentation import Snapshot
from .logger import get_logger
from .memory import BaseMemory, build_memory
from .models import ALLOC, COMPACT, FREE, Block, Workload
from .strategies import get_strategy

log = get_logger(__name__)


@dataclass
class TraceRow:
    step: int
    event: str
    outcome: str
    address: str
    examined: int
    snap: Snapshot
    memory_map: str = ""


@dataclass
class SimulationResult:
    workload: str
    strategy: str
    short: str
    mode: str
    total: int
    rows: List[TraceRow] = field(default_factory=list)
    requests: int = 0
    allocated: int = 0
    failed: int = 0
    ext_frag_failures: int = 0
    skipped_frees: int = 0
    compactions: int = 0
    kb_moved: int = 0
    holes_examined: int = 0
    runtime_ms: float = 0.0
    final: Snapshot = None
    failed_pids: List[str] = field(default_factory=list)
    placements: Dict[str, int] = field(default_factory=dict)
    final_blocks: list = field(default_factory=list)

    # ---- derived metrics ----------------------------------------------
    @property
    def success_rate(self) -> float:
        return 100.0 * self.allocated / self.requests if self.requests else 0.0

    def _avg(self, attr) -> float:
        vals = [getattr(r.snap, attr) for r in self.rows]
        return sum(vals) / len(vals) if vals else 0.0

    @property
    def avg_utilisation(self) -> float:
        return self._avg("utilisation_pct")

    @property
    def peak_utilisation(self) -> float:
        return max((r.snap.utilisation_pct for r in self.rows), default=0.0)

    @property
    def avg_external_frag(self) -> float:
        return self._avg("external_frag_pct")

    @property
    def max_external_frag(self) -> float:
        return max((r.snap.external_frag_pct for r in self.rows), default=0.0)

    @property
    def avg_holes(self) -> float:
        return self._avg("holes")

    @property
    def avg_internal_frag(self) -> float:
        return self._avg("internal_frag")

    @property
    def avg_examined(self) -> float:
        return self.holes_examined / self.requests if self.requests else 0.0

    def summary(self) -> Dict[str, object]:
        return {
            "workload": self.workload,
            "strategy": self.strategy,
            "requests": self.requests,
            "allocated": self.allocated,
            "failed": self.failed,
            "ext_frag_failures": self.ext_frag_failures,
            "success_rate_pct": round(self.success_rate, 2),
            "avg_utilisation_pct": round(self.avg_utilisation, 2),
            "peak_utilisation_pct": round(self.peak_utilisation, 2),
            "avg_external_frag_pct": round(self.avg_external_frag, 2),
            "max_external_frag_pct": round(self.max_external_frag, 2),
            "final_internal_frag_kb": self.final.internal_frag if self.final else 0,
            "avg_internal_frag_kb": round(self.avg_internal_frag, 2),
            "avg_holes": round(self.avg_holes, 2),
            "final_holes": self.final.holes if self.final else 0,
            "final_largest_hole_kb": self.final.largest_hole if self.final else 0,
            "avg_holes_examined": round(self.avg_examined, 2),
            "compactions": self.compactions,
            "kb_moved": self.kb_moved,
            "runtime_ms": round(self.runtime_ms, 3),
        }

    def trace_text(self, with_maps: bool = True) -> str:
        head = (f"Workload : {self.workload}\nStrategy : {self.strategy}\n"
                f"Mode     : {self.mode}   Total memory: {self.total} KB\n")
        cols = (f"{'step':>4}  {'event':<18} {'result':<9} {'addr':>6} {'exam':>4} "
                f"{'free':>6} {'holes':>5} {'largest':>7} {'ext%':>6} {'util%':>6} {'int':>5}")
        out = [head, cols, "-" * len(cols)]
        for r in self.rows:
            s = r.snap
            out.append(f"{r.step:>4}  {r.event:<18} {r.outcome:<9} {r.address:>6} {r.examined:>4} "
                       f"{s.free:>6} {s.holes:>5} {s.largest_hole:>7} {s.external_frag_pct:>6.2f} "
                       f"{s.utilisation_pct:>6.2f} {s.internal_frag:>5}")
            if with_maps and r.memory_map:
                out.append("      " + r.memory_map.replace("\n", "\n      "))
        out.append("-" * len(cols))
        for k, v in self.summary().items():
            out.append(f"{k:<24}: {v}")
        if self.failed_pids:
            out.append(f"{'failed processes':<24}: {', '.join(self.failed_pids)}")
        return "\n".join(out) + "\n"


class Simulator:
    """Replays a workload. compact_on_fail=True makes the simulator try one
    compaction when an allocation fails because of external fragmentation."""

    def __init__(self, workload: Workload, strategy: str, compact_on_fail: bool = False,
                 record_maps: bool = True, strict: bool = False):
        self.workload = workload
        self.strategy_name = strategy
        self.compact_on_fail = compact_on_fail and workload.mode == "dynamic"
        self.record_maps = record_maps
        self.strict = strict

    def run(self) -> SimulationResult:
        strategy = get_strategy(self.strategy_name)
        mem: BaseMemory = build_memory(self.workload, strategy)
        res = SimulationResult(self.workload.name, strategy.name, strategy.short,
                               mem.mode, mem.total)
        log.info("RUN start workload=%s strategy=%s events=%d",
                 self.workload.name, strategy.name, len(self.workload.events))
        t0 = time.perf_counter()
        for step, ev in enumerate(self.workload.events, start=1):
            outcome, address, examined = "ok", "-", 0
            if ev.op == ALLOC:
                res.requests += 1
                r = mem.allocate(ev.pid, ev.size)
                examined = r.examined
                if not r.success and r.external_frag_failure and self.compact_on_fail:
                    res.compactions += 1
                    res.kb_moved += mem.compact()
                    r = mem.allocate(ev.pid, ev.size)
                    examined += r.examined
                    outcome = "ok+cmp" if r.success else "FAIL"
                res.holes_examined += examined
                if r.success:
                    res.allocated += 1
                    address = str(r.start)
                    res.placements[ev.pid] = r.start
                else:
                    res.failed += 1
                    res.failed_pids.append(ev.pid)
                    if r.external_frag_failure:
                        res.ext_frag_failures += 1
                        outcome = "FAIL-ext"
                    else:
                        outcome = "FAIL"
            elif ev.op == FREE:
                try:
                    b = mem.free(ev.pid)
                    address = str(b.start)
                    outcome = "freed"
                except UnknownProcessError:
                    # The matching ALLOC failed earlier, so there is nothing to free.
                    res.skipped_frees += 1
                    outcome = "skip"
            elif ev.op == COMPACT:
                res.compactions += 1
                res.kb_moved += mem.compact()
                outcome = "compact"
            if self.strict:
                mem.check_invariants()
            res.rows.append(TraceRow(step, str(ev), outcome, address, examined, mem.stats(),
                                     mem.memory_map() if self.record_maps else ""))
        res.runtime_ms = (time.perf_counter() - t0) * 1000
        res.final = mem.stats()
        res.final_blocks = [Block(b.start, b.size, b.pid, b.requested) for b in mem.blocks]
        log.info("RUN end workload=%s strategy=%s allocated=%d/%d ext_frag_avg=%.2f%%",
                 self.workload.name, strategy.name, res.allocated, res.requests,
                 res.avg_external_frag)
        self.memory = mem
        return res


def compare(workload: Workload, strategies=("first", "best", "worst", "next"),
            compact_on_fail: bool = False, record_maps: bool = True) -> List[SimulationResult]:
    """Run the same workload under every strategy."""
    return [Simulator(workload, s, compact_on_fail, record_maps).run() for s in strategies]
