"""Deterministic report serialisation.

Byte-for-byte comparability is a design requirement, not a nicety: it is what
lets a reviewer diff a fresh run against the committed expected outputs instead
of reading two reports side by side. The rules are:

* JSON with ``sort_keys=True`` and two-space indentation, UTF-8, one trailing
  newline, LF line endings.
* No timestamps, no absolute paths, no interpreter or platform strings.
* Every list that comes from a filesystem walk or a set is sorted upstream.
"""

from __future__ import annotations

import json
import os
import platform
import sys
from typing import Any, Dict, List

from . import __version__
from .result import CATEGORIES


def to_json_bytes(report: Dict[str, Any]) -> bytes:
    """Serialise a report mapping to deterministic UTF-8 JSON bytes."""
    text = json.dumps(report, indent=2, sort_keys=True, ensure_ascii=False)
    return (text + "\n").encode("utf-8")


def _wrap(label: str, text: str, width: int = 78, indent: str = " " * 9) -> List[str]:
    words = text.split()
    lines: List[str] = []
    current = label
    for word in words:
        candidate = current + (" " if current.strip() else "") + word
        if len(candidate) > width and current.strip():
            lines.append(current)
            current = indent + word
        else:
            current = candidate
    if current.strip():
        lines.append(current)
    return lines


def gate_report_to_text(report: Dict[str, Any]) -> bytes:
    """Render a gate report as deterministic plain text."""
    out: List[str] = []
    out.append("PAHF %s -- gate battery" % report["pahf_version"])
    out.append("package:      %s" % report["package_name"])
    out.append("spec version: %s" % report["spec_version"])
    out.append("")
    for category in CATEGORIES:
        tally = report[category]
        out.append(
            "%-8s gates=%d  PASS=%d  FAIL=%d  SKIP=%d"
            % (
                category.upper(),
                tally["n_gates"],
                tally["n_pass"],
                tally["n_fail"],
                tally["n_skip"],
            )
        )
    out.append("(%s)" % report["reporting_policy"])
    out.append("")
    for gate in report["gates"]:
        out.append("[%s] %s (%s)" % (gate["status"], gate["gate_id"], gate["category"]))
        out.extend(_wrap("  family:  ", gate["family"]))
        out.extend(_wrap("  detail:  ", gate["detail"]))
        out.extend(_wrap("  checks:  ", gate["checks"]))
        out.extend(_wrap("  silent:  ", gate["does_not_check"]))
        for item in gate["evidence"]:
            out.extend(_wrap("  ->       ", item))
        out.append("")
    return ("\n".join(out).rstrip("\n") + "\n").encode("utf-8")


def mutation_report_to_text(report: Dict[str, Any]) -> bytes:
    """Render a mutation report as deterministic plain text."""
    out: List[str] = []
    out.append("PAHF %s -- mutation validation of the gates" % report["pahf_version"])
    out.append("package:      %s" % report["package_name"])
    out.append("spec version: %s" % report["spec_version"])
    out.append("")
    out.append(
        "cases=%d  sensitivity=%d  specificity=%d  as_specified=%d  not_as_specified=%d  not_applicable=%d"
        % (
            report["n_cases"],
            report["n_sensitivity"],
            report["n_specificity"],
            report["n_as_specified"],
            report["n_not_as_specified"],
            report["n_not_applicable"],
        )
    )
    out.append("source tree unmodified: %s" % str(report["source_tree_unmodified"]).lower())
    out.append("")
    out.append("gates covered by at least one case: %d of %d" % (
        report["n_gates_covered"], report["n_gates_in_spec"]))
    out.append("")
    header = "%-34s %-12s %-9s %-9s %s" % ("case", "class", "expected", "observed", "as specified")
    out.append(header)
    out.append("-" * len(header))
    for case in report["cases"]:
        out.append(
            "%-34s %-12s %-9s %-9s %s"
            % (
                case["case_id"],
                case["class"],
                case["expected"],
                case["observed"],
                str(case["as_specified"]).lower(),
            )
        )
    out.append("")
    out.append("mutation catalogue")
    out.append("-" * 18)
    for case in report["cases"]:
        out.extend(_wrap("%-34s " % case["case_id"], case["mutation"], indent=" " * 35))
    return ("\n".join(out).rstrip("\n") + "\n").encode("utf-8")


def environment_report() -> Dict[str, Any]:
    """Return interpreter and platform facts.

    Kept out of the gate and mutation reports on purpose: these values differ
    between machines, and mixing them into a report would make byte-for-byte
    comparison impossible for exactly the fields that do not matter.
    """
    return {
        "pahf_version": __version__,
        "python_version": platform.python_version(),
        "python_implementation": platform.python_implementation(),
        "platform": platform.platform(),
        "executable_basename": os.path.basename(sys.executable),
        "third_party_runtime_dependencies": "none",
        "note": (
            "these values are environment facts and are deliberately absent from "
            "gate_report.json and mutation_report.json, which are byte-for-byte "
            "comparable across machines"
        ),
    }


def write_bytes(path: str, payload: bytes) -> None:
    """Write ``payload`` to ``path``, creating parent directories."""
    parent = os.path.dirname(os.path.abspath(path))
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(path, "wb") as handle:
        handle.write(payload)
