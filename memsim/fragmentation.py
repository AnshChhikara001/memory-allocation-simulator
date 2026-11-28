"""Fragmentation and utilisation metrics.

Definitions used throughout the project:

  internal fragmentation  = sum over allocated blocks of (block size - requested size)
                            (space wasted INSIDE allocated blocks)
  external fragmentation  = free memory that is not in the largest hole, as a %
                            of all free memory:  (1 - largest_hole / total_free) * 100
                            0 %  -> all free memory is one hole
                            ~100%-> free memory is split into many tiny holes
  utilisation             = requested KB in use / total KB * 100
"""

from __future__ import annotations

from dataclasses import dataclass, asdict
from typing import List

from .models import Block


@dataclass
class Snapshot:
    total: int
    used: int               # KB held by allocated blocks (incl. internal waste)
    requested: int          # KB actually asked for by live processes
    free: int
    holes: int
    largest_hole: int
    smallest_hole: int
    internal_frag: int
    external_frag_pct: float
    utilisation_pct: float
    processes: int

    def as_dict(self):
        return asdict(self)


def snapshot(blocks: List[Block], total: int) -> Snapshot:
    free_sizes = [b.size for b in blocks if b.is_free]
    alloc = [b for b in blocks if not b.is_free]
    free_total = sum(free_sizes)
    largest = max(free_sizes) if free_sizes else 0
    smallest = min(free_sizes) if free_sizes else 0
    requested = sum(b.requested for b in alloc)
    used = sum(b.size for b in alloc)
    ext = 0.0 if free_total == 0 else (1 - largest / free_total) * 100
    util = 0.0 if total == 0 else requested / total * 100
    return Snapshot(
        total=total,
        used=used,
        requested=requested,
        free=free_total,
        holes=len(free_sizes),
        largest_hole=largest,
        smallest_hole=smallest,
        internal_frag=sum(b.internal_waste for b in alloc),
        external_frag_pct=round(ext, 2),
        utilisation_pct=round(util, 2),
        processes=len(alloc),
    )


def is_external_frag_failure(blocks: List[Block], request: int) -> bool:
    """True when a request failed even though enough memory was free in total.

    This is the classic textbook symptom of external fragmentation."""
    free_total = sum(b.size for b in blocks if b.is_free)
    largest = max((b.size for b in blocks if b.is_free), default=0)
    return free_total >= request > largest
