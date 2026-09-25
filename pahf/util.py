"""Small helpers shared by the gate implementations."""

from __future__ import annotations

import json
import os
from typing import Any, List, Sequence

from .errors import PackageError


def read_text(root: str, relpath: str, what: str) -> str:
    """Read a UTF-8 text file from the package, or raise :class:`PackageError`.

    Encoding is always explicit. A gate that reads text under the platform
    default encoding is a gate whose verdict depends on the machine.
    """
    full = os.path.join(root, relpath)
    if not os.path.isfile(full):
        raise PackageError("%s %s is missing" % (what, relpath))
    with open(full, "r", encoding="utf-8", newline="") as handle:
        return handle.read()


def read_bytes(root: str, relpath: str, what: str) -> bytes:
    """Read a file from the package as bytes, or raise :class:`PackageError`."""
    full = os.path.join(root, relpath)
    if not os.path.isfile(full):
        raise PackageError("%s %s is missing" % (what, relpath))
    with open(full, "rb") as handle:
        return handle.read()


def read_json(root: str, relpath: str, what: str) -> Any:
    """Read and parse a JSON file from the package."""
    text = read_text(root, relpath, what)
    try:
        return json.loads(text)
    except ValueError as exc:
        raise PackageError("%s %s is not valid JSON: %s" % (what, relpath, exc))


def dotted_get(obj: Any, path: str) -> Any:
    """Look up ``a.b.c`` in nested mappings, raising if the path is absent."""
    current = obj
    walked: List[str] = []
    for key in path.split("."):
        walked.append(key)
        if not isinstance(current, dict) or key not in current:
            raise PackageError("key %s is absent" % ".".join(walked))
        current = current[key]
    return current


def read_lines(text: str) -> List[str]:
    """Split text into lines without keeping terminators."""
    return text.splitlines()


def strip_comments(text: str) -> List[str]:
    """Return non-blank, non-comment lines, stripped."""
    out: List[str] = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        out.append(line)
    return out


def preview(items: Sequence[str], limit: int = 3) -> str:
    """Render up to ``limit`` sorted items for a detail string."""
    ordered = sorted(items)
    shown = ordered[:limit]
    text = ", ".join(shown)
    if len(ordered) > limit:
        text += ", and %d more" % (len(ordered) - limit)
    return text
