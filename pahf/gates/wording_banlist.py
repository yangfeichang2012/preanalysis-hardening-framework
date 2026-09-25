"""Family 3: wording banlist.

Phrasings that overstate what a protocol establishes fail a gate instead of
surviving review. Matching is case-insensitive substring matching, which is
crude on purpose: a banlist that needs a parser is a banlist nobody maintains.

The gate is silent about wording that is not on the list, and about files that
are not in ``scan_paths``. Both boundaries are real and are reported.
"""

from __future__ import annotations

from typing import List, Tuple

from ..digest import normalise_relpath
from ..errors import PackageError
from ..result import FAIL, PASS
from ..util import preview, read_text, strip_comments


def run(root: str, gate, spec) -> Tuple[str, str, List[str]]:
    params = gate.params
    banlist_rel = normalise_relpath(params["banlist"])
    phrases = strip_comments(read_text(root, banlist_rel, "banlist"))
    if not phrases:
        raise PackageError("banlist %s declares no phrases" % banlist_rel)

    case_sensitive = bool(params.get("case_sensitive", False))
    scan_paths = [normalise_relpath(path) for path in params["scan_paths"]]

    hits: List[str] = []
    scanned = 0
    for rel in scan_paths:
        text = read_text(root, rel, "scanned file")
        scanned += 1
        for lineno, raw in enumerate(text.splitlines(), start=1):
            haystack = raw if case_sensitive else raw.lower()
            for phrase in phrases:
                needle = phrase if case_sensitive else phrase.lower()
                if needle in haystack:
                    hits.append("%s:%d: %s" % (rel, lineno, phrase))

    if hits:
        detail = "%d banned phrasing occurrence(s) found (%s)" % (
            len(hits),
            preview(hits),
        )
        return FAIL, detail, sorted(hits)

    detail = (
        "%d banned phrasings absent from %d scanned file(s); matching was "
        "case-%s substring matching"
        % (len(phrases), scanned, "sensitive" if case_sensitive else "insensitive")
    )
    return PASS, detail, []
