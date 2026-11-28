"""Memory managers.

DynamicMemory         - variable partitioning: one contiguous memory that is
                        split on allocation and merged (coalesced) on free.
                        Produces EXTERNAL fragmentation (and internal
                        fragmentation only when an allocation unit > 1 is used).
FixedPartitionMemory  - fixed partitioning: partition sizes are set at boot,
                        one process per partition, never split.
                        Produces INTERNAL fragmentation.

Both keep `self.blocks`, a list of Block objects sorted by start address.
That list is the single data structure every strategy and metric works on.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional

from .errors import DuplicateProcessError, InvalidInputError, UnknownProcessError
from .fragmentation import Snapshot, is_external_frag_failure, snapshot
from .logger import get_logger
from .models import Block
from .strategies import Strategy, get_strategy
from .validation import validate_partitions, validate_pid, validate_size, validate_unit

log = get_logger(__name__)


@dataclass
class AllocationResult:
    success: bool
    pid: str
    requested: int
    allocated: int = 0              # KB actually reserved (after rounding)
    start: Optional[int] = None
    examined: int = 0               # holes inspected by the strategy
    reason: str = ""
    external_frag_failure: bool = False

    def __str__(self):
        if self.success:
            return (f"{self.pid} <- {self.requested} KB at address {self.start} "
                    f"(block {self.allocated} KB, holes examined {self.examined})")
        return f"{self.pid} ({self.requested} KB) NOT allocated: {self.reason}"


class BaseMemory:
    mode = "base"

    def __init__(self, strategy):
        self.strategy: Strategy = get_strategy(strategy) if isinstance(strategy, str) else strategy
        self.blocks: List[Block] = []
        self.total = 0

    # ---- queries -------------------------------------------------------
    def owner_index(self, pid: str) -> Optional[int]:
        for i, b in enumerate(self.blocks):
            if b.pid == pid:
                return i
        return None

    def processes(self) -> Dict[str, Block]:
        return {b.pid: b for b in self.blocks if not b.is_free}

    def stats(self) -> Snapshot:
        return snapshot(self.blocks, self.total)

    def check_invariants(self) -> None:
        """Raise AssertionError if the block list is inconsistent.
        Used by the tests and by --strict runs."""
        addr = self.blocks[0].start if self.blocks else 0
        seen = set()
        for b in self.blocks:
            assert b.size > 0, f"block with non-positive size: {b}"
            assert b.start == addr, f"gap or overlap at address {addr}: {b}"
            if not b.is_free:
                assert b.pid not in seen, f"pid {b.pid} owns two blocks"
                assert 0 < b.requested <= b.size, f"bad requested size in {b}"
                seen.add(b.pid)
            addr = b.end
        assert sum(b.size for b in self.blocks) == self.total, "sizes do not add up to total"

    def memory_map(self, width: int = 64) -> str:
        """ASCII bar of memory: letters = processes, '.' = free."""
        if self.total == 0:
            return ""
        chars = []
        legend = {}
        symbols = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789"
        for b in self.blocks:
            n = max(1, round(b.size / self.total * width))
            if b.is_free:
                chars.append("." * n)
            else:
                sym = legend.setdefault(b.pid, symbols[len(legend) % len(symbols)])
                chars.append(sym * n)
        bar = "|" + "".join(chars)[:width].ljust(width, ".") + "|"
        keys = "  ".join(f"{s}={p}" for p, s in legend.items())
        return bar + ("\n " + keys if keys else "")

    def table(self) -> str:
        lines = [f"{'start':>6} {'end':>6}  {'owner':<8} {'size':>6} {'used':>6} {'waste':>6}"]
        for b in self.blocks:
            owner = "free" if b.is_free else b.pid
            used = "-" if b.is_free else str(b.requested)
            waste = "-" if b.is_free else str(b.internal_waste)
            lines.append(f"{b.start:>6} {b.end:>6}  {owner:<8} {b.size:>6} {used:>6} {waste:>6}")
        return "\n".join(lines)

    # ---- operations ----------------------------------------------------
    def allocate(self, pid: str, size) -> AllocationResult:
        pid = validate_pid(pid)
        size = validate_size(size, f"request size for {pid}")
        if self.owner_index(pid) is not None:
            raise DuplicateProcessError(f"process {pid} already holds memory")
        need = self._round(size)
        idx, examined = self.strategy.choose(self.blocks, need)
        if idx is None:
            ext = is_external_frag_failure(self.blocks, need)
            reason = ("external fragmentation: enough total free memory but no single hole fits"
                      if ext else "not enough free memory")
            log.info("%s ALLOC %s %d KB failed (%s)", self.strategy.short, pid, size, reason)
            return AllocationResult(False, pid, size, examined=examined, reason=reason,
                                    external_frag_failure=ext)
        block = self._place(idx, pid, size, need)
        self.strategy.notify_allocated(block)
        log.info("%s ALLOC %s %d KB -> addr %d (block %d KB)",
                 self.strategy.short, pid, size, block.start, block.size)
        return AllocationResult(True, pid, size, block.size, block.start, examined)

    def free(self, pid: str) -> Block:
        pid = validate_pid(pid)
        idx = self.owner_index(pid)
        if idx is None:
            raise UnknownProcessError(f"process {pid} does not hold any memory")
        freed = Block(self.blocks[idx].start, self.blocks[idx].size, pid,
                      self.blocks[idx].requested)
        self._release(idx)
        log.info("%s FREE %s (%d KB at %d)", self.strategy.short, pid, freed.size, freed.start)
        return freed

    def compact(self) -> int:
        raise InvalidInputError(f"compaction is not supported in {self.mode} mode")

    def reset(self) -> None:
        raise NotImplementedError

    # ---- hooks for subclasses -----------------------------------------
    def _round(self, size: int) -> int:
        return size

    def _place(self, idx: int, pid: str, size: int, need: int) -> Block:
        raise NotImplementedError

    def _release(self, idx: int) -> None:
        raise NotImplementedError


class DynamicMemory(BaseMemory):
    """Variable-size partitions carved out of one contiguous region."""

    mode = "dynamic"

    def __init__(self, total, strategy="first", unit=1):
        super().__init__(strategy)
        self.total = validate_size(total, "memory size")
        self.unit = validate_unit(unit, self.total)
        self.reset()

    def reset(self):
        self.blocks = [Block(0, self.total)]
        self.strategy.reset()

    def _round(self, size):
        # Round the request up to a multiple of the allocation unit.
        # The extra space becomes internal fragmentation.
        return -(-size // self.unit) * self.unit

    def _place(self, idx, pid, size, need):
        hole = self.blocks[idx]
        block = Block(hole.start, need, pid, size)
        leftover = hole.size - need
        if leftover > 0:
            self.blocks[idx:idx + 1] = [block, Block(hole.start + need, leftover)]
        else:
            self.blocks[idx] = block
        return block

    def _release(self, idx):
        b = self.blocks[idx]
        b.pid, b.requested = None, 0
        # Coalesce with the next hole, then with the previous hole.
        if idx + 1 < len(self.blocks) and self.blocks[idx + 1].is_free:
            b.size += self.blocks[idx + 1].size
            del self.blocks[idx + 1]
        if idx > 0 and self.blocks[idx - 1].is_free:
            self.blocks[idx - 1].size += b.size
            del self.blocks[idx]

    def compact(self) -> int:
        """Slide every allocated block down to address 0 so that all free
        memory becomes one hole at the top. Returns KB moved."""
        moved, addr, new_blocks = 0, 0, []
        for b in self.blocks:
            if b.is_free:
                continue
            if b.start != addr:
                moved += b.size
            new_blocks.append(Block(addr, b.size, b.pid, b.requested))
            addr += b.size
        if addr < self.total:
            new_blocks.append(Block(addr, self.total - addr))
        self.blocks = new_blocks
        self.strategy.reset()
        log.info("%s COMPACT moved %d KB", self.strategy.short, moved)
        return moved


class FixedPartitionMemory(BaseMemory):
    """Fixed partitions set at start-up; one process per partition."""

    mode = "fixed"

    def __init__(self, partitions, strategy="first"):
        super().__init__(strategy)
        self.partition_sizes = validate_partitions(list(partitions))
        self.total = sum(self.partition_sizes)
        self.reset()

    def reset(self):
        self.blocks, addr = [], 0
        for s in self.partition_sizes:
            self.blocks.append(Block(addr, s))
            addr += s
        self.strategy.reset()

    def _place(self, idx, pid, size, need):
        part = self.blocks[idx]
        part.pid, part.requested = pid, size   # whole partition is given away
        return part

    def _release(self, idx):
        self.blocks[idx].pid = None
        self.blocks[idx].requested = 0


def build_memory(workload, strategy) -> BaseMemory:
    """Create the right memory manager for a Workload."""
    if workload.mode == "fixed":
        return FixedPartitionMemory(workload.partitions, strategy)
    return DynamicMemory(workload.memory, strategy, workload.unit)
