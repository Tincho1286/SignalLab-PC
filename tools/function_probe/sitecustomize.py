"""Activate function monitoring only in the engineering coverage subprocesses."""

import atexit
import json
import os
from pathlib import Path
import sys

from function_inventory import identifier
from inspect import CO_OPTIMIZED


def observe(package, output):
    from sys import monitoring

    # A Windows runner can expose TEMP through a short path while resolve()
    # expands it. Imported code retains the spelling from the search path.
    prefixes = tuple(os.path.normcase(str(path) + os.sep)
                     for path in (package.absolute(), package.resolve()))
    names = {}
    hits = {}

    def start(code, _offset):
        name = code.co_filename
        if name not in names:
            path = os.path.normcase(os.path.abspath(name))
            prefix = next((base for base in prefixes if path.startswith(base)), None)
            names[name] = Path(path[len(prefix):]).as_posix() if prefix else None
        file = names[name]
        if file and code.co_flags & CO_OPTIMIZED:
            hits.setdefault(file, set()).add(identifier(code))
        return monitoring.DISABLE

    def save():
        monitoring.set_events(tool, 0)
        if hits:
            path = output / f'{os.getpid()}.json'
            temporary = path.with_suffix('.partial')
            temporary.write_text(json.dumps({file: sorted(ids) for file, ids in hits.items()}),
                                 encoding='utf-8')
            temporary.replace(path)

    tool = 4
    monitoring.use_tool_id(tool, 'SignalLab function coverage')
    monitoring.register_callback(tool, monitoring.events.PY_START, start)
    monitoring.set_events(tool, monitoring.events.PY_START)
    atexit.register(save)


if 'SIGNALLAB_FUNCTION_OBSERVATIONS' in os.environ:
    observe(Path(os.environ['SIGNALLAB_FUNCTION_PACKAGE']),
            Path(os.environ['SIGNALLAB_FUNCTION_OBSERVATIONS']))
