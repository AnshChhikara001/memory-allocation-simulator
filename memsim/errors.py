"""Custom exception hierarchy.

Every error raised on purpose by the simulator derives from SimulatorError,
so the menu and CLI can catch one type, show a clean message and keep going.
"""


class SimulatorError(Exception):
    """Base class for all simulator errors."""


class InvalidInputError(SimulatorError):
    """A value given by the user or a file is out of range or malformed."""


class TraceParseError(SimulatorError):
    """A workload file could not be parsed."""

    def __init__(self, message, line_no=None, source=None):
        self.line_no = line_no
        self.source = source
        where = ""
        if source:
            where += f"{source}"
        if line_no is not None:
            where += f":{line_no}"
        super().__init__(f"{where}: {message}" if where else message)


class DuplicateProcessError(SimulatorError):
    """A process id that already holds memory asked for more memory."""


class UnknownProcessError(SimulatorError):
    """A FREE request named a process that holds no memory."""
