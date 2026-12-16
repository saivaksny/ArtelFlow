from __future__ import annotations

import secrets
import time

from ..errors import GitTaskError


# Crockford base32 alphabet (excludes I, L, O, U), as used by ULID.
_CROCKFORD = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"


def _encode(value: int, length: int) -> str:
    chars = [_CROCKFORD[(value >> (i * 5)) & 0x1F] for i in range(length - 1, -1, -1)]
    return "".join(chars)


def new_ulid(timestamp_ms: int | None = None) -> str:
    """Generate a 26-char ULID: 48-bit millisecond timestamp + 80-bit randomness."""
    if timestamp_ms is None:
        timestamp_ms = int(time.time() * 1000)
    randomness = secrets.randbits(80)
    return _encode(timestamp_ms, 10) + _encode(randomness, 16)


def make_key(board: str, number: int) -> str:
    """Build a task key <BOARD>-N for a new task."""
    if not isinstance(board, str) or not board.strip():
        raise GitTaskError("Board name is required to build a task key.")
    if type(number) is not int or number < 1:
        raise GitTaskError("Task number must be a positive integer.")
    return f"{board.strip()}-{number}"


def make_child_key(parent: str, number: int) -> str:
    """Build a child key <parent>.M for a step of a parent task."""
    if not isinstance(parent, str) or not parent.strip() or "." in parent:
        raise GitTaskError("Child key needs a top-level parent key.")
    if type(number) is not int or number < 1:
        raise GitTaskError("Child number must be a positive integer.")
    return f"{parent.strip()}.{number}"
