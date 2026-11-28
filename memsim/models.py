"""Core data structures used by every module."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional

ALLOC = "ALLOC"
FREE = "FREE"
COMPACT = "COMPACT"
VALID_OPS = (ALLOC, FREE, COMPACT)

DYNAMIC = "dynamic"
FIXED = "fixed"
VALID_MODES = (DYNAMIC, FIXED)


@dataclass
class Block:
    """One contiguous region of memory (a hole or an allocated block).

    start     - first address of the block (in KB)
    size      - size of the block in KB
    pid       - owning process id, or None when the block is a free hole
    requested - KB the process actually asked for (<= size). The gap
                (size - requested) is internal fragmentation.
    """

    start: int
    size: int
    pid: Optional[str] = None
    requested: int = 0

    @property
    def end(self) -> int:
        return self.start + self.size

    @property
    def is_free(self) -> bool:
        return self.pid is None

    @property
    def internal_waste(self) -> int:
        return 0 if self.is_free else self.size - self.requested

    def __str__(self) -> str:
        owner = "free" if self.is_free else self.pid
        return f"[{self.start:>5}-{self.end:<5}) {owner:<8} {self.size:>6} KB"


@dataclass
class Event:
    """One request in a workload: ALLOC pid size | FREE pid | COMPACT."""

    op: str
    pid: Optional[str] = None
    size: int = 0
    line_no: Optional[int] = None

    def __str__(self) -> str:
        if self.op == ALLOC:
            return f"ALLOC {self.pid} {self.size}"
        if self.op == FREE:
            return f"FREE {self.pid}"
        return self.op


@dataclass
class Workload:
    """A complete simulation input: memory layout plus a list of events."""

    name: str
    mode: str = DYNAMIC
    memory: int = 0                      # total KB (dynamic mode)
    partitions: List[int] = field(default_factory=list)  # fixed mode
    unit: int = 1                        # allocation unit (dynamic mode)
    events: List[Event] = field(default_factory=list)
    description: str = ""

    @property
    def total_memory(self) -> int:
        return sum(self.partitions) if self.mode == FIXED else self.memory

    @property
    def alloc_count(self) -> int:
        return sum(1 for e in self.events if e.op == ALLOC)
