"""Family 4: append-only body enforcement.

A frozen prefix is pinned by line count and digest. Text may be appended after
that prefix; the prefix itself may not change. This is what makes a correction
history a history rather than an edit.

The prefix digest is taken over the original bytes of the first N lines,
terminators included, so a change of line ending inside the prefix is a change.
"""

from __future__ import annotations

from typing import List, Tuple

from ..digest import normalise_relpath, sha256_bytes
from ..result import FAIL, PASS
from ..util import read_bytes


def run(root: str, gate, spec) -> Tuple[str, str, List[str]]:
    params = gate.params
    rel = normalise_relpath(params["file"])
    frozen_lines = int(params["frozen_prefix_lines"])
    declared = str(params["frozen_prefix_sha256"]).lower()

    data = read_bytes(root, rel, "protocol body")
    lines = data.splitlines(True)
    total = len(lines)

    if total < frozen_lines:
        detail = (
            "%s has %d line(s) but the frozen prefix is %d line(s): the prefix "
            "has been truncated" % (rel, total, frozen_lines)
        )
        return FAIL, detail, ["truncated: %s" % rel]

    prefix = b"".join(lines[:frozen_lines])
    actual = sha256_bytes(prefix)
    if actual != declared:
        detail = (
            "the first %d line(s) of %s no longer match the digest recorded at "
            "freeze time" % (frozen_lines, rel)
        )
        return FAIL, detail, ["prefix modified: %s" % rel]

    appended = total - frozen_lines
    detail = (
        "the first %d line(s) of %s are unchanged since freeze; %d line(s) have "
        "been appended after the frozen prefix" % (frozen_lines, rel, appended)
    )
    return PASS, detail, []
