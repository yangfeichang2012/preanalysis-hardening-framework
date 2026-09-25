"""Digest helpers and tracked-tree enumeration.

Two conventions are load-bearing elsewhere in the package:

* Relative paths are always normalised to POSIX form with no ``./`` prefix, so
  that a manifest written as ``./a/b`` and a walked path ``a/b`` compare equal.
* ``walk_tracked`` returns a sorted list, so every report built from it is
  independent of filesystem enumeration order.
"""

from __future__ import annotations

import hashlib
import os
from typing import Dict, Iterable, List, Sequence, Tuple

from .errors import PackageError

_READ_CHUNK = 1 << 16
_HEX = frozenset("0123456789abcdef")


def sha256_bytes(data: bytes) -> str:
    """Return the lowercase hex SHA-256 of ``data``."""
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: str) -> str:
    """Return the lowercase hex SHA-256 of the file at ``path``."""
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        while True:
            block = handle.read(_READ_CHUNK)
            if not block:
                break
            digest.update(block)
    return digest.hexdigest()


def normalise_relpath(name: str) -> str:
    """Normalise a manifest or filesystem path to a POSIX relative path."""
    text = str(name).strip().replace("\\", "/")
    text = os.path.normpath(text).replace(os.sep, "/")
    while text.startswith("./"):
        text = text[2:]
    return text


def is_sha256_hex(text: str) -> bool:
    """Return True if ``text`` looks like a lowercase hex SHA-256 digest."""
    return len(text) == 64 and all(char in _HEX for char in text)


def parse_sha256sums(text: str, source: str = "manifest") -> List[Tuple[str, str]]:
    """Parse ``sha256sum`` output into ``(digest, relpath)`` pairs.

    Blank lines and lines beginning with ``#`` are ignored. The ``*`` binary
    marker that ``sha256sum -b`` emits is stripped. File order is preserved so
    that duplicate detection can report the offending path.
    """
    entries: List[Tuple[str, str]] = []
    for lineno, raw in enumerate(text.splitlines(), start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split(None, 1)
        if len(parts) != 2:
            raise PackageError(
                "%s line %d is not '<sha256>  <path>'" % (source, lineno)
            )
        digest = parts[0].lower()
        name = parts[1].strip()
        if name.startswith("*"):
            name = name[1:]
        if not is_sha256_hex(digest):
            raise PackageError(
                "%s line %d does not begin with a hex SHA-256 digest" % (source, lineno)
            )
        if not name:
            raise PackageError("%s line %d has an empty path" % (source, lineno))
        entries.append((digest, normalise_relpath(name)))
    return entries


def walk_tracked(
    root: str,
    exclude_dirs: Sequence[str] = (),
    exclude_suffixes: Sequence[str] = (),
    exclude_paths: Iterable[str] = (),
) -> List[str]:
    """Return the sorted POSIX relative paths of every tracked regular file.

    Directory names in ``exclude_dirs`` are pruned at any depth. This is the
    single definition of "the file set of this package"; every gate that needs
    it calls this function rather than walking the tree itself.
    """
    pruned = set(exclude_dirs)
    suffixes = tuple(exclude_suffixes)
    skipped = {normalise_relpath(path) for path in exclude_paths}
    found: List[str] = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(name for name in dirnames if name not in pruned)
        for filename in sorted(filenames):
            full = os.path.join(dirpath, filename)
            if not os.path.isfile(full) or os.path.islink(full):
                continue
            rel = normalise_relpath(os.path.relpath(full, root))
            if rel in skipped:
                continue
            if suffixes and rel.endswith(suffixes):
                continue
            found.append(rel)
    return sorted(found)


def tree_digest(root: str, **walk_kwargs: object) -> str:
    """Return one digest over the (path, content-digest) pairs of a tree.

    Used to demonstrate that the mutation harness left the source tree
    untouched: the harness records this value before and after the suite.
    """
    accumulator = hashlib.sha256()
    for rel in walk_tracked(root, **walk_kwargs):  # type: ignore[arg-type]
        accumulator.update(rel.encode("utf-8"))
        accumulator.update(b"\0")
        accumulator.update(sha256_file(os.path.join(root, rel)).encode("ascii"))
        accumulator.update(b"\n")
    return accumulator.hexdigest()


def digest_map(root: str, relpaths: Iterable[str]) -> Dict[str, str]:
    """Return ``{relpath: digest}`` for paths that exist as regular files."""
    result: Dict[str, str] = {}
    for rel in relpaths:
        full = os.path.join(root, rel)
        if os.path.isfile(full):
            result[rel] = sha256_file(full)
    return result
