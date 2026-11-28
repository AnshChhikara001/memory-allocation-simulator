"""Workload input/output: load .txt and .json files, and generate random
workloads with a fixed seed so every run can be repeated exactly.

Text format (one command per line, '#' starts a comment):

    NAME     Small dynamic demo          (optional)
    MEMORY   1024                        dynamic mode, total KB
    UNIT     4                           optional allocation unit (dynamic)
    PARTITIONS 100 500 200 300 600       fixed mode instead of MEMORY
    ALLOC P1 212
    FREE  P1
    COMPACT                              dynamic mode only

JSON format:

    {"name": "...", "mode": "fixed", "partitions": [100, 500],
     "processes": [{"pid": "P1", "size": 212}]}
    {"name": "...", "mode": "dynamic", "memory": 1024, "unit": 1,
     "events": [["ALLOC", "P1", 100], ["FREE", "P1"], ["COMPACT"]]}
"""

from __future__ import annotations

import json
import os
import random
from typing import List

from .errors import InvalidInputError, SimulatorError, TraceParseError
from .models import ALLOC, COMPACT, DYNAMIC, FIXED, FREE, Event, Workload
from .validation import (validate_partitions, validate_pid, validate_size,
                         validate_unit)

MAX_FILE_BYTES = 5 * 1024 * 1024


def _check_events(events: List[Event], mode: str, source: str) -> None:
    """Semantic checks across the whole event list."""
    live = set()
    for e in events:
        if e.op == ALLOC:
            if e.pid in live:
                raise TraceParseError(f"process {e.pid} allocated twice without FREE",
                                      e.line_no, source)
            live.add(e.pid)
        elif e.op == FREE:
            if e.pid not in live:
                raise TraceParseError(f"FREE {e.pid} before ALLOC {e.pid}", e.line_no, source)
            live.discard(e.pid)
        elif e.op == COMPACT and mode == FIXED:
            raise TraceParseError("COMPACT is not allowed with fixed partitions",
                                  e.line_no, source)


def _finish(wl: Workload, source: str) -> Workload:
    if wl.mode == FIXED:
        if not wl.partitions:
            raise TraceParseError("fixed mode needs a PARTITIONS line", source=source)
    else:
        if not wl.memory:
            raise TraceParseError("dynamic mode needs a MEMORY line", source=source)
        wl.unit = validate_unit(wl.unit, wl.memory)
    if not wl.events:
        raise TraceParseError("workload contains no events", source=source)
    _check_events(wl.events, wl.mode, source)
    return wl


def parse_text(text: str, source: str = "<text>") -> Workload:
    name = os.path.splitext(os.path.basename(source))[0] if source != "<text>" else "workload"
    wl = Workload(name=name)
    seen_memory = seen_parts = False
    for no, raw in enumerate(text.splitlines(), start=1):
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        parts = line.split()
        cmd = parts[0].upper()
        try:
            if cmd == "NAME":
                wl.name = " ".join(parts[1:]) or wl.name
            elif cmd == "DESCRIPTION":
                wl.description = " ".join(parts[1:])
            elif cmd == "MEMORY":
                if len(parts) != 2:
                    raise InvalidInputError("usage: MEMORY <size_kb>")
                wl.memory = validate_size(parts[1], "memory size")
                wl.mode, seen_memory = DYNAMIC, True
            elif cmd == "UNIT":
                if len(parts) != 2:
                    raise InvalidInputError("usage: UNIT <size_kb>")
                wl.unit = validate_size(parts[1], "allocation unit")
            elif cmd == "PARTITIONS":
                wl.partitions = validate_partitions(parts[1:])
                wl.mode, seen_parts = FIXED, True
            elif cmd == ALLOC:
                if len(parts) != 3:
                    raise InvalidInputError("usage: ALLOC <pid> <size_kb>")
                wl.events.append(Event(ALLOC, validate_pid(parts[1]),
                                       validate_size(parts[2], f"size of {parts[1]}"), no))
            elif cmd == FREE:
                if len(parts) != 2:
                    raise InvalidInputError("usage: FREE <pid>")
                wl.events.append(Event(FREE, validate_pid(parts[1]), 0, no))
            elif cmd == COMPACT:
                if len(parts) != 1:
                    raise InvalidInputError("COMPACT takes no arguments")
                wl.events.append(Event(COMPACT, line_no=no))
            else:
                raise InvalidInputError(f"unknown command '{parts[0]}'")
        except InvalidInputError as exc:
            raise TraceParseError(str(exc), no, source) from None
        if seen_memory and seen_parts:
            raise TraceParseError("use either MEMORY or PARTITIONS, not both", no, source)
    return _finish(wl, source)


def parse_json(text: str, source: str = "<json>") -> Workload:
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise TraceParseError(f"invalid JSON: {exc.msg}", exc.lineno, source) from None
    if not isinstance(data, dict):
        raise TraceParseError("top level of JSON must be an object", source=source)
    try:
        mode = str(data.get("mode", DYNAMIC)).lower()
        if mode not in (DYNAMIC, FIXED):
            raise InvalidInputError(f"mode must be 'dynamic' or 'fixed', got '{mode}'")
        wl = Workload(name=str(data.get("name") or os.path.splitext(os.path.basename(source))[0]),
                      mode=mode, description=str(data.get("description", "")))
        if mode == FIXED:
            wl.partitions = validate_partitions(data.get("partitions"))
        else:
            wl.memory = validate_size(data.get("memory"), "memory size")
            wl.unit = validate_size(data.get("unit", 1), "allocation unit")
        if "processes" in data:          # shorthand: allocate each process once
            procs = data["processes"]
            if not isinstance(procs, list):
                raise InvalidInputError("'processes' must be a list")
            for p in procs:
                if not isinstance(p, dict):
                    raise InvalidInputError("each process must be an object with pid and size")
                wl.events.append(Event(ALLOC, validate_pid(p.get("pid")),
                                       validate_size(p.get("size"), f"size of {p.get('pid')}")))
        for i, ev in enumerate(data.get("events", []), start=1):
            if not isinstance(ev, list) or not ev:
                raise InvalidInputError(f"event {i} must be a non-empty list")
            op = str(ev[0]).upper()
            if op == ALLOC and len(ev) == 3:
                wl.events.append(Event(ALLOC, validate_pid(ev[1]),
                                       validate_size(ev[2], f"size of {ev[1]}"), i))
            elif op == FREE and len(ev) == 2:
                wl.events.append(Event(FREE, validate_pid(ev[1]), 0, i))
            elif op == COMPACT and len(ev) == 1:
                wl.events.append(Event(COMPACT, line_no=i))
            else:
                raise InvalidInputError(f"event {i} is malformed: {ev}")
    except InvalidInputError as exc:
        raise TraceParseError(str(exc), source=source) from None
    return _finish(wl, source)


def load(path: str) -> Workload:
    """Load a workload file (.txt/.trace or .json)."""
    if not os.path.isfile(path):
        raise SimulatorError(f"file not found: {path}")
    if os.path.getsize(path) > MAX_FILE_BYTES:
        raise SimulatorError(f"file is larger than {MAX_FILE_BYTES // (1024 * 1024)} MB: {path}")
    try:
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
    except UnicodeDecodeError:
        raise TraceParseError("file is not valid UTF-8 text", source=path) from None
    if path.lower().endswith(".json"):
        return parse_json(text, path)
    return parse_text(text, path)


def generate(n_alloc: int = 50, memory: int = 1024, min_size: int = 10,
             max_size: int = 200, free_prob: float = 0.45, seed: int = 42,
             unit: int = 1, name: str = "", target_load: float = None) -> Workload:
    """Random dynamic workload. Each step either allocates a new process or
    frees a random live one (with probability free_prob).

    target_load (optional, 0-1): when the KB requested by live processes is
    above target_load * memory, the next step frees a process with
    probability 0.9. This keeps memory near a steady load, which is how real
    systems behave, instead of letting demand grow without limit."""
    n_alloc = validate_size(n_alloc, "number of allocations", maximum=100_000)
    memory = validate_size(memory, "memory size")
    min_size = validate_size(min_size, "minimum size", maximum=memory)
    max_size = validate_size(max_size, "maximum size", maximum=memory)
    if min_size > max_size:
        raise InvalidInputError("minimum size cannot be larger than maximum size")
    if not 0 <= free_prob < 1:
        raise InvalidInputError("free probability must be in [0, 1)")
    if target_load is not None and not 0 < target_load <= 1:
        raise InvalidInputError("target load must be in (0, 1]")
    rng = random.Random(seed)
    events, live, sizes, made, load = [], [], {}, 0, 0
    while made < n_alloc:
        p = free_prob
        if target_load is not None and load > target_load * memory:
            p = 0.9
        if live and rng.random() < p:
            pid = live.pop(rng.randrange(len(live)))
            load -= sizes.pop(pid)
            events.append(Event(FREE, pid))
        else:
            made += 1
            pid = f"P{made}"
            sizes[pid] = rng.randint(min_size, max_size)
            load += sizes[pid]
            events.append(Event(ALLOC, pid, sizes[pid]))
            live.append(pid)
    return Workload(name=name or f"random_s{seed}_n{n_alloc}", mode=DYNAMIC, memory=memory,
                    unit=validate_unit(unit, memory), events=events,
                    description=f"Random workload: {n_alloc} allocations, sizes "
                                f"{min_size}-{max_size} KB, free prob {free_prob}, seed {seed}"
                                + (f", target load {target_load}" if target_load else ""))


def to_text(wl: Workload) -> str:
    out = [f"# {wl.description}" if wl.description else "# generated workload",
           f"NAME {wl.name}"]
    if wl.mode == FIXED:
        out.append("PARTITIONS " + " ".join(map(str, wl.partitions)))
    else:
        out.append(f"MEMORY {wl.memory}")
        if wl.unit != 1:
            out.append(f"UNIT {wl.unit}")
    out += [str(e) for e in wl.events]
    return "\n".join(out) + "\n"


def save(wl: Workload, path: str) -> None:
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(to_text(wl))
