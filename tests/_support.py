"""Shared fixtures.

The fixture built here is a synthetic package that exercises all six gate
families and nothing else. It is deliberately not the shipped toy protocol:
the toy protocol is the reviewer-facing example and is pinned by committed
expected outputs, so mutating it inside a test would couple the unit tests to
a file whose bytes are part of the published artefact.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import os
import sys
from typing import Any, Dict, Tuple

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from pahf import spec as spec_module  # noqa: E402
from pahf.digest import sha256_file  # noqa: E402
from pahf.runner import run_battery  # noqa: E402

TOY_ROOT = os.path.join(REPO_ROOT, "examples", "toy_protocol")

BODY_FROZEN = """# Toy body

## Frozen prefix

This prefix is pinned by line count and by digest. Text may be appended
after it; these lines may not change.

The value of the configuration key alpha is zero point zero five.
"""

BODY_APPENDED = """
## Appended after the freeze

A correction recorded after the freeze, retained rather than edited in place.
"""

BANLIST = """# One phrase per line. Blank lines and comments are ignored.
proves that
definitively establishes
"""

CLAIMS_HEADER = [
    "claim_id",
    "claim_text",
    "quantity_or_estimand",
    "supporting_artifact",
    "supporting_value",
    "does_NOT_support",
    "evidence_class",
]

CLAIMS_ROWS = [
    [
        "CL-01",
        "The measurement table records eight specimens.",
        "row count",
        "data.csv",
        "8",
        "It does not support any statement about the population the specimens came from.",
        "descriptive count",
    ],
    [
        "CL-02",
        "The configuration key alpha is recorded as zero point zero five.",
        "configuration value",
        "contract.json",
        "0.05",
        "It does not support the choice of that value being appropriate for any particular design.",
        "recorded configuration",
    ],
]

CONTRACT = {"alpha": 0.05, "n_specimens": 8, "estimand": "mean_difference"}

MEASUREMENTS = """specimen,arm,value
S01,a,1.0
S02,a,1.5
S03,a,2.0
S04,a,2.5
S05,b,3.0
S06,b,3.5
S07,b,4.0
S08,b,4.5
"""

CROSS_ENVIRONMENT: Dict[str, Any] = {
    "environments": {
        "production": {"python": "3.11.13"},
        "older_interpreter": {"python": "3.9.18"},
    },
    "chunk_comparisons": [
        {
            "chunk": "C1",
            "schema_is_partial": False,
            "columns_differing": {
                "mean_difference_ci_halfwidth": {
                    "max_abs_diff": 3.469446951953614e-17,
                    "nan_mismatch": False,
                }
            },
        },
        {
            "chunk": "C2",
            "schema_is_partial": True,
            "columns_differing": {
                "mean_difference_ci_halfwidth": {
                    "max_abs_diff": 1.1102230246251565e-16,
                    "nan_mismatch": False,
                }
            },
        },
    ],
    "not_compared": ["a_rung_that_was_not_re_run"],
    "what_this_does_not_establish": [
        "Agreement across the two declared interpreters is not independence of the environment.",
    ],
}

_REQUIRED_PATHS = [
    "BODY.md",
    "WORDS.txt",
    "CLAIMS.csv",
    "contract.json",
    "data.csv",
    "env.json",
    "gates/gate_spec.json",
]


def _write(root: str, rel: str, text: str) -> None:
    full = os.path.join(root, rel)
    os.makedirs(os.path.dirname(os.path.abspath(full)), exist_ok=True)
    with open(full, "w", encoding="utf-8", newline="") as handle:
        handle.write(text)


def _frozen_prefix_digest(text: str) -> Tuple[int, str]:
    lines = text.encode("utf-8").splitlines(True)
    return len(lines), hashlib.sha256(b"".join(lines)).hexdigest()


def _claims_csv() -> str:
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(CLAIMS_HEADER)
    writer.writerows(CLAIMS_ROWS)
    return buffer.getvalue()


def gate_spec(frozen_lines: int, frozen_digest: str) -> Dict[str, Any]:
    """Return a specification with exactly one gate per family."""
    return {
        "spec_version": "test-0",
        "package_name": "synthetic_fixture",
        "exclude": {
            "dirs": [".git", "__pycache__", ".pytest_cache"],
            "suffixes": [".pyc", ".pyo"],
            "paths": ["SEAL.json"],
        },
        "gates": [
            {
                "gate_id": "G1_manifest",
                "category": "format",
                "family": "file-manifest completeness",
                "checks": "Every declared path is present, non-empty and declared once.",
                "does_not_check": "It does not read file contents.",
                "params": {
                    "manifest": "SHA256SUMS.manifest",
                    "required_paths": list(_REQUIRED_PATHS),
                    "allow_empty_files": False,
                },
            },
            {
                "gate_id": "G2_digests",
                "category": "format",
                "family": "digest and checksum agreement",
                "checks": "Every recorded digest is recomputed and the seal matches.",
                "does_not_check": "It does not establish when the seal was written.",
                "params": {
                    "manifest": "SHA256SUMS.manifest",
                    "seal": "SEAL.json",
                    "seal_digest_key": "manifest_sha256",
                },
            },
            {
                "gate_id": "G3_wording",
                "category": "format",
                "family": "wording banlist",
                "checks": "No listed phrasing occurs in the scanned files.",
                "does_not_check": "It does not check wording that is not on the list.",
                "params": {
                    "banlist": "WORDS.txt",
                    "scan_paths": ["BODY.md", "CLAIMS.csv"],
                    "case_sensitive": False,
                },
            },
            {
                "gate_id": "G4_append_only",
                "category": "format",
                "family": "append-only body enforcement",
                "checks": "The frozen prefix still hashes to the digest recorded at freeze time.",
                "does_not_check": "It does not check the appended text.",
                "params": {
                    "file": "BODY.md",
                    "frozen_prefix_lines": frozen_lines,
                    "frozen_prefix_sha256": frozen_digest,
                },
            },
            {
                "gate_id": "G5_claims",
                "category": "numeric",
                "family": "claim-registry closure",
                "checks": "Every claim carries a non-empty boundary and a declared artefact.",
                "does_not_check": "It does not recompute any supporting value.",
                "params": {
                    "registry": "CLAIMS.csv",
                    "required_columns": list(CLAIMS_HEADER),
                    "closure_column": "does_NOT_support",
                    "artifact_column": "supporting_artifact",
                    "id_column": "claim_id",
                    "manifest": "SHA256SUMS.manifest",
                },
            },
            {
                "gate_id": "G6_cross_environment",
                "category": "numeric",
                "family": "cross-environment comparison against a declared tolerance",
                "checks": "Every per-chunk difference sits at or below the declared tolerance.",
                "does_not_check": "It does not compare anything listed as not compared.",
                "params": {
                    "report": "env.json",
                    "abs_tolerance": 5e-05,
                    "expected_drifting_columns": ["mean_difference_ci_halfwidth"],
                    "require_nan_pattern_match": True,
                },
            },
        ],
    }


def build_package(root: str) -> str:
    """Materialise the synthetic package under ``root`` and return ``root``."""
    os.makedirs(root, exist_ok=True)
    _write(root, "BODY.md", BODY_FROZEN + BODY_APPENDED)
    _write(root, "WORDS.txt", BANLIST)
    _write(root, "CLAIMS.csv", _claims_csv())
    _write(root, "contract.json", json.dumps(CONTRACT, indent=2, sort_keys=True) + "\n")
    _write(root, "data.csv", MEASUREMENTS)
    _write(
        root,
        "env.json",
        json.dumps(CROSS_ENVIRONMENT, indent=2, sort_keys=True, ensure_ascii=False) + "\n",
    )

    frozen_lines, frozen_digest = _frozen_prefix_digest(BODY_FROZEN)
    _write(
        root,
        os.path.join("gates", "gate_spec.json"),
        json.dumps(gate_spec(frozen_lines, frozen_digest), indent=2, sort_keys=True) + "\n",
    )

    seal_package(root)
    return root


def seal_package(root: str) -> str:
    """Rewrite the manifest and the seal from the current tree; return the manifest digest."""
    from pahf.digest import walk_tracked

    tracked = walk_tracked(
        root,
        (".git", "__pycache__", ".pytest_cache"),
        (".pyc", ".pyo"),
        ("SEAL.json", "SHA256SUMS.manifest"),
    )
    lines = ["%s  %s\n" % (sha256_file(os.path.join(root, rel)), rel) for rel in tracked]
    manifest = "".join(lines)
    _write(root, "SHA256SUMS.manifest", manifest)
    manifest_digest = hashlib.sha256(manifest.encode("utf-8")).hexdigest()
    _write(
        root,
        "SEAL.json",
        json.dumps(
            {"manifest_sha256": manifest_digest, "n_declared_paths": len(tracked)},
            indent=2,
            sort_keys=True,
        )
        + "\n",
    )
    return manifest_digest


def load_spec(root: str):
    """Load the specification that ``build_package`` wrote."""
    return spec_module.load(spec_module.default_spec_path(root))


def verdicts(root: str) -> Dict[str, Any]:
    """Return ``{gate_id: GateResult}`` for the package at ``root``."""
    loaded = load_spec(root)
    return {item.gate_id: item for item in run_battery(root, loaded)}


def toy_protocol_available() -> bool:
    """Return True when the shipped toy protocol is present in this checkout."""
    return os.path.isfile(os.path.join(TOY_ROOT, "gates", "gate_spec.json"))
