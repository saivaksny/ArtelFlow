"""Git-native task backend (phase 2): file format, store, validation, index.

Additive and self-contained: this package is not wired into the MCP tool contract yet
(that is phase 3) and does not touch the existing Tracker / AI_CONTEXT flow.
"""

from __future__ import annotations

from .format import (
    BoardMeta,
    ContextFile,
    TaskFile,
    TaskLink,
    normalize_key,
    parse_meta,
    parse_task,
    serialize_meta,
    serialize_task,
)
from .ids import make_key, new_ulid
from .index import build_index, write_index
from .inspect import inspect_task
from .store import GitTaskStore

__all__ = [
    "BoardMeta",
    "ContextFile",
    "TaskFile",
    "TaskLink",
    "GitTaskStore",
    "normalize_key",
    "parse_meta",
    "parse_task",
    "serialize_meta",
    "serialize_task",
    "make_key",
    "new_ulid",
    "build_index",
    "write_index",
    "inspect_task",
]
