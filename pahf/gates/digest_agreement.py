"""Family 2: digest and checksum agreement.

Every digest recorded in the manifest is recomputed from the file it names. If
the specification also names a seal file carrying the manifest's own digest,
that is checked too. The seal is deliberately outside the manifest: a manifest
cannot record its own digest, and pretending otherwise produces a circular
declaration that verifies nothing.
"""

from __future__ import annotations

import os
from typing import List, Tuple

from ..digest import (
    is_sha256_hex,
    normalise_relpath,
    parse_sha256sums,
    sha256_bytes,
    sha256_file,
)
from ..errors import PackageError
from ..result import FAIL, PASS
from ..util import dotted_get, preview, read_bytes, read_json, read_text


def run(root: str, gate, spec) -> Tuple[str, str, List[str]]:
    params = gate.params
    manifest_rel = normalise_relpath(params["manifest"])
    manifest_bytes = read_bytes(root, manifest_rel, "manifest")
    entries = parse_sha256sums(
        read_text(root, manifest_rel, "manifest"), source=manifest_rel
    )

    absent: List[str] = []
    mismatched: List[str] = []
    verified = 0
    for recorded, rel in entries:
        full = os.path.join(root, rel)
        if not os.path.isfile(full):
            absent.append(rel)
            continue
        if sha256_file(full) != recorded:
            mismatched.append(rel)
            continue
        verified += 1

    evidence: List[str] = []
    problems: List[str] = []
    if absent:
        problems.append(
            "%d recorded path(s) absent, so their digests could not be checked (%s)"
            % (len(absent), preview(absent))
        )
        evidence.extend("absent: %s" % path for path in absent)
    if mismatched:
        problems.append(
            "%d file(s) do not match their recorded digest (%s)"
            % (len(mismatched), preview(sorted(mismatched)))
        )
        evidence.extend("digest mismatch: %s" % path for path in sorted(mismatched))

    seal_clause = "no seal file declared"
    seal_rel = params.get("seal")
    if seal_rel:
        seal_rel = normalise_relpath(str(seal_rel))
        seal_key = str(params.get("seal_digest_key", "manifest_sha256"))
        seal = read_json(root, seal_rel, "seal")
        recorded_manifest_digest = dotted_get(seal, seal_key)
        if not isinstance(recorded_manifest_digest, str) or not is_sha256_hex(
            recorded_manifest_digest.lower()
        ):
            raise PackageError(
                "seal %s key %s is not a hex SHA-256 digest" % (seal_rel, seal_key)
            )
        actual = sha256_bytes(manifest_bytes)
        if actual != recorded_manifest_digest.lower():
            problems.append(
                "the manifest digest sealed in %s does not match %s"
                % (seal_rel, manifest_rel)
            )
            evidence.append("seal mismatch: %s" % seal_rel)
            seal_clause = "seal %s does not match" % seal_rel
        else:
            seal_clause = "the manifest digest sealed in %s matches" % seal_rel

    if problems:
        return FAIL, "; ".join(problems), evidence

    detail = "%d of %d recorded digests recomputed and in agreement; %s" % (
        verified,
        len(entries),
        seal_clause,
    )
    return PASS, detail, evidence
