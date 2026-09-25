"""Family 5: claim-registry closure.

Every claim the package makes is registered with a supporting artefact and,
crucially, with a statement of what the claim does not support. Closure means
that column is populated for every row without exception: the registry is the
place where a reader finds the boundary of each claim, so a blank there is a
claim with no declared boundary.
"""

from __future__ import annotations

import csv
import io
import os
from collections import Counter
from typing import Dict, List, Tuple

from ..digest import normalise_relpath, parse_sha256sums
from ..errors import PackageError
from ..result import FAIL, PASS
from ..util import preview, read_text


def run(root: str, gate, spec) -> Tuple[str, str, List[str]]:
    params = gate.params
    registry_rel = normalise_relpath(params["registry"])
    required_columns = [str(name) for name in params["required_columns"]]
    closure_column = str(params["closure_column"])
    artifact_column = str(params["artifact_column"])
    id_column = str(params.get("id_column", required_columns[0]))

    text = read_text(root, registry_rel, "claim registry")
    reader = csv.DictReader(io.StringIO(text, newline=""))
    header = list(reader.fieldnames or [])
    rows: List[Dict[str, str]] = [dict(row) for row in reader]

    missing_columns = [name for name in required_columns if name not in header]
    if missing_columns:
        detail = "%s is missing required column(s) %s" % (
            registry_rel,
            ", ".join(missing_columns),
        )
        return FAIL, detail, ["missing column: %s" % name for name in missing_columns]

    if not rows:
        return FAIL, "%s declares no claims" % registry_rel, ["empty registry"]

    declared_in_manifest = None
    manifest_rel = params.get("manifest")
    if manifest_rel:
        manifest_rel = normalise_relpath(str(manifest_rel))
        entries = parse_sha256sums(
            read_text(root, manifest_rel, "manifest"), source=manifest_rel
        )
        declared_in_manifest = {rel for _digest, rel in entries}

    unclosed: List[str] = []
    blank_ids: List[str] = []
    artefact_absent: List[str] = []
    artefact_undeclared: List[str] = []
    identifiers: List[str] = []

    for index, row in enumerate(rows, start=1):
        identifier = (row.get(id_column) or "").strip()
        label = identifier if identifier else "row %d" % index
        if not identifier:
            blank_ids.append("row %d" % index)
        else:
            identifiers.append(identifier)

        if not (row.get(closure_column) or "").strip():
            unclosed.append(label)

        artefact = (row.get(artifact_column) or "").strip()
        if not artefact:
            artefact_absent.append("%s (no artefact named)" % label)
            continue
        artefact_norm = normalise_relpath(artefact)
        if not os.path.isfile(os.path.join(root, artefact_norm)):
            artefact_absent.append("%s -> %s" % (label, artefact_norm))
        elif declared_in_manifest is not None and artefact_norm not in declared_in_manifest:
            artefact_undeclared.append("%s -> %s" % (label, artefact_norm))

    duplicate_ids = sorted(
        value for value, count in Counter(identifiers).items() if count > 1
    )

    evidence: List[str] = []
    problems: List[str] = []
    if unclosed:
        problems.append(
            "%d claim(s) have an empty %s (%s)"
            % (len(unclosed), closure_column, preview(unclosed))
        )
        evidence.extend("unclosed: %s" % item for item in unclosed)
    if blank_ids:
        problems.append("%d claim(s) have an empty %s (%s)" % (len(blank_ids), id_column, preview(blank_ids)))
        evidence.extend("blank id: %s" % item for item in blank_ids)
    if duplicate_ids:
        problems.append(
            "%d %s value(s) occur more than once (%s)"
            % (len(duplicate_ids), id_column, preview(duplicate_ids))
        )
        evidence.extend("duplicate id: %s" % item for item in duplicate_ids)
    if artefact_absent:
        problems.append(
            "%d claim(s) name a supporting artefact that is not present (%s)"
            % (len(artefact_absent), preview(artefact_absent))
        )
        evidence.extend("artefact absent: %s" % item for item in artefact_absent)
    if artefact_undeclared:
        problems.append(
            "%d claim(s) name a supporting artefact that is not declared in the "
            "manifest (%s)" % (len(artefact_undeclared), preview(artefact_undeclared))
        )
        evidence.extend("artefact undeclared: %s" % item for item in artefact_undeclared)

    if problems:
        return FAIL, "; ".join(problems), evidence

    classes = sorted(
        {
            (row.get("evidence_class") or "").strip()
            for row in rows
            if (row.get("evidence_class") or "").strip()
        }
    )
    class_clause = (
        "%d distinct evidence class(es)" % len(classes) if classes else "no evidence_class column in use"
    )
    manifest_clause = (
        "every supporting artefact is present and declared in %s" % manifest_rel
        if declared_in_manifest is not None
        else "every supporting artefact is present (manifest declaration not checked: no manifest declared)"
    )
    detail = "%d claim(s), each with a non-empty %s; %s; %s" % (
        len(rows),
        closure_column,
        manifest_clause,
        class_clause,
    )
    return PASS, detail, []
