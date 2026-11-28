"""Input validation helpers. All raise InvalidInputError with a clear message."""

from __future__ import annotations

import re

from .errors import InvalidInputError

MAX_MEMORY_KB = 16 * 1024 * 1024     # 16 GB expressed in KB - sane upper bound
MAX_PARTITIONS = 4096
PID_RE = re.compile(r"^[A-Za-z0-9_\-]{1,16}$")


def parse_int(value, what: str) -> int:
    """Convert value to int, rejecting floats, bools and junk strings."""
    if isinstance(value, bool):
        raise InvalidInputError(f"{what} must be an integer, got a boolean")
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        if value.is_integer():
            return int(value)
        raise InvalidInputError(f"{what} must be a whole number, got {value}")
    if isinstance(value, str):
        text = value.strip()
        if re.fullmatch(r"[+-]?\d+", text):
            return int(text)
    raise InvalidInputError(f"{what} must be an integer, got '{value}'")


def validate_size(value, what: str = "size", maximum: int = MAX_MEMORY_KB) -> int:
    """A request or memory size: integer, 1..maximum."""
    n = parse_int(value, what)
    if n <= 0:
        raise InvalidInputError(f"{what} must be greater than 0, got {n}")
    if n > maximum:
        raise InvalidInputError(f"{what} must be at most {maximum} KB, got {n}")
    return n


def validate_pid(value) -> str:
    """A process id: 1-16 letters, digits, '_' or '-'."""
    if not isinstance(value, str) or not PID_RE.match(value.strip()):
        raise InvalidInputError(
            f"process id '{value}' is invalid (use 1-16 letters, digits, '_' or '-')"
        )
    return value.strip()


def validate_partitions(values) -> list:
    if not isinstance(values, (list, tuple)) or not values:
        raise InvalidInputError("partition list must contain at least one partition")
    if len(values) > MAX_PARTITIONS:
        raise InvalidInputError(f"at most {MAX_PARTITIONS} partitions are allowed")
    parts = [validate_size(v, f"partition {i + 1}") for i, v in enumerate(values)]
    if sum(parts) > MAX_MEMORY_KB:
        raise InvalidInputError("total partition size is larger than the 16 GB limit")
    return parts


def validate_unit(value, memory: int) -> int:
    unit = validate_size(value, "allocation unit")
    if unit > memory:
        raise InvalidInputError(f"allocation unit ({unit}) cannot exceed memory size ({memory})")
    return unit
