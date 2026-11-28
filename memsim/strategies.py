"""Placement strategies: First Fit, Best Fit, Worst Fit and Next Fit.

Each strategy looks at the block list (sorted by address) and returns the
index of the free block to use, or None when no hole is large enough.
It also returns how many free holes it examined. That count is the
"search cost" we compare in the analysis phase.
"""

from __future__ import annotations

from typing import List, Optional, Tuple

from .models import Block
from .errors import InvalidInputError

Choice = Tuple[Optional[int], int]   # (block index or None, holes examined)


class Strategy:
    """Base class. Subclasses implement choose()."""

    name = "base"
    short = "BASE"

    def choose(self, blocks: List[Block], size: int) -> Choice:
        raise NotImplementedError

    def reset(self) -> None:
        """Clear any internal state (only Next Fit has state)."""

    def notify_allocated(self, block: Block) -> None:
        """Called after a block was placed (Next Fit uses it)."""


class FirstFit(Strategy):
    """Take the first hole (lowest address) that is big enough."""

    name = "First Fit"
    short = "FF"

    def choose(self, blocks, size):
        examined = 0
        for i, b in enumerate(blocks):
            if not b.is_free:
                continue
            examined += 1
            if b.size >= size:
                return i, examined
        return None, examined


class BestFit(Strategy):
    """Take the smallest hole that is big enough (least leftover)."""

    name = "Best Fit"
    short = "BF"

    def choose(self, blocks, size):
        best, examined = None, 0
        for i, b in enumerate(blocks):
            if not b.is_free:
                continue
            examined += 1
            if b.size >= size and (best is None or b.size < blocks[best].size):
                best = i
                if b.size == size:          # exact fit cannot be beaten
                    break
        return best, examined


class WorstFit(Strategy):
    """Take the largest hole (leaves the biggest leftover hole)."""

    name = "Worst Fit"
    short = "WF"

    def choose(self, blocks, size):
        worst, examined = None, 0
        for i, b in enumerate(blocks):
            if not b.is_free:
                continue
            examined += 1
            if b.size >= size and (worst is None or b.size > blocks[worst].size):
                worst = i
        return worst, examined


class NextFit(Strategy):
    """Like First Fit, but start searching where the last search stopped."""

    name = "Next Fit"
    short = "NF"

    def __init__(self):
        self.last_addr = 0

    def reset(self):
        self.last_addr = 0

    def notify_allocated(self, block):
        self.last_addr = block.start

    def choose(self, blocks, size):
        n = len(blocks)
        if n == 0:
            return None, 0
        # first block whose start is at or after the remembered address
        start_i = next((i for i, b in enumerate(blocks) if b.start >= self.last_addr), 0)
        examined = 0
        for k in range(n):
            i = (start_i + k) % n
            b = blocks[i]
            if not b.is_free:
                continue
            examined += 1
            if b.size >= size:
                return i, examined
        return None, examined


STRATEGIES = {
    "first": FirstFit,
    "best": BestFit,
    "worst": WorstFit,
    "next": NextFit,
}

ALIASES = {
    "ff": "first", "first-fit": "first", "firstfit": "first", "first_fit": "first",
    "bf": "best", "best-fit": "best", "bestfit": "best", "best_fit": "best",
    "wf": "worst", "worst-fit": "worst", "worstfit": "worst", "worst_fit": "worst",
    "nf": "next", "next-fit": "next", "nextfit": "next", "next_fit": "next",
}


def get_strategy(name: str) -> Strategy:
    """Return a new strategy object from a name such as 'best' or 'BF'."""
    if not isinstance(name, str) or not name.strip():
        raise InvalidInputError("strategy name must be a non-empty string")
    key = name.strip().lower()
    key = ALIASES.get(key, key)
    if key not in STRATEGIES:
        valid = ", ".join(STRATEGIES)
        raise InvalidInputError(f"unknown strategy '{name}' (choose from: {valid})")
    return STRATEGIES[key]()
