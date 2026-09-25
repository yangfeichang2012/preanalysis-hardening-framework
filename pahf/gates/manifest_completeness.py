"""Family 1: file-manifest completeness.

The shipped file set is declared once. This gate checks the declaration against
the tree in both directions, so that neither a missing file nor an
undeclared extra file can pass unnoticed. The manifest is excluded from its own
tracked set, which is the usual convention and is stated in the detail string
rather than left implicit.
"""

from __future__ import annotations

import os
from collections import Counter
from typing import List, Tuple

from ..digest import normalise_relpath, parse_sha256sums, walk_tracked
from ..result import FAIL, PASS
from ..util import preview, read_text


def run(root: str, gate, spec) -> Tuple[str, str, List[str]]:
    params = gate.params
    manifest_rel = normalise_relpath(params["manifest"])
    manifest_text = read_text(root, manifest_rel, "manifest")
    entries = parse_sha256sums(manifest_text, source=manifest_rel)

    declared = [rel for _digest, rel in entries]
    counts = Counter(declared)
    duplicates = sorted(path for path, count in counts.items() if count > 1)
    declared_set = set(declared)

    tracked = walk_tracked(
        root,
        spec.exclude_dirs,
        spec.exclude_suffixes,
        tuple(spec.exclude_paths) + (manifest_rel,),
    )
    tracked_set = set(tracked)

    missing = sorted(declared_set - tracked_set)
    undeclared = sorted(tracked_set - declared_set)

    required = [normalise_relpath(path) for path in params["required_paths"]]
    required_absent = sorted(
        path for path in required if not os.path.isfile(os.path.join(root, path))
    )
    required_undeclared = sorted(set(required) - declared_set)

    allow_empty = bool(params.get("allow_empty_files", False))
    empty: List[str] = []
    if not allow_empty:
        for rel in sorted(declared_set & tracked_set):
            if os.path.getsize(os.path.join(root, rel)) == 0:
                empty.append(rel)

    evidence: List[str] = []
    problems: List[str] = []
    if missing:
        problems.append("%d declared path(s) absent from the tree (%s)" % (len(missing), preview(missing)))
        evidence.extend("missing: %s" % path for path in missing)
    if undeclared:
        problems.append(
            "%d tracked file(s) not declared in the manifest (%s)"
            % (len(undeclared), preview(undeclared))
        )
        evidence.extend("undeclared: %s" % path for path in undeclared)
    if duplicates:
        problems.append(
            "%d path(s) declared more than once (%s)" % (len(duplicates), preview(duplicates))
        )
        evidence.extend("duplicate: %s" % path for path in duplicates)
    if required_absent:
        problems.append(
            "%d required path(s) absent (%s)" % (len(required_absent), preview(required_absent))
        )
        evidence.extend("required absent: %s" % path for path in required_absent)
    if required_undeclared:
        problems.append(
            "%d required path(s) not declared in the manifest (%s)"
            % (len(required_undeclared), preview(required_undeclared))
        )
        evidence.extend("required undeclared: %s" % path for path in required_undeclared)
    if empty:
        problems.append("%d declared file(s) are empty (%s)" % (len(empty), preview(empty)))
        evidence.extend("empty: %s" % path for path in empty)

    if problems:
        return FAIL, "; ".join(problems), evidence

    detail = (
        "%d declared paths present and non-empty, no duplicates, no undeclared "
        "tracked files; %d of them are required by the specification; the "
        "manifest %s is excluded from its own tracked set"
        % (len(declared), len(required), manifest_rel)
    )
    return PASS, detail, evidence
