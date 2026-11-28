"""memsim - Memory Allocation Simulator.

Simulates contiguous memory allocation in an operating system using the
First Fit, Best Fit, Worst Fit and Next Fit placement strategies, and
measures internal and external fragmentation.

ENCS303 Operating Systems Lab - Capstone Project (Section C)
Team: Ansh (2401010041), Rahul (2401010003), Sagar (2401010068)
"""

__version__ = "1.0.0"

from .errors import (  # noqa: F401
    SimulatorError,
    InvalidInputError,
    TraceParseError,
    DuplicateProcessError,
    UnknownProcessError,
)
from .models import Block, Event, Workload  # noqa: F401
from .strategies import STRATEGIES, get_strategy  # noqa: F401
from .memory import DynamicMemory, FixedPartitionMemory, AllocationResult  # noqa: F401
from .simulator import Simulator, SimulationResult  # noqa: F401
