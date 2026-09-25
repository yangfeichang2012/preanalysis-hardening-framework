"""Gate verdicts.

A verdict carries its own boundary. ``does_not_check`` is not optional
metadata: it is copied from the specification into every result so that a
report can never state what a gate found without also stating what the gate
was silent about.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List

PASS = "PASS"
FAIL = "FAIL"
SKIP = "SKIP"

FORMAT = "format"
NUMERIC = "numeric"

CATEGORIES = (FORMAT, NUMERIC)
STATUSES = (PASS, FAIL, SKIP)


@dataclass
class GateResult:
    """The outcome of one gate."""

    gate_id: str
    category: str
    family: str
    status: str
    detail: str
    checks: str
    does_not_check: str
    evidence: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-ready mapping with a stable set of keys."""
        return {
            "gate_id": self.gate_id,
            "category": self.category,
            "family": self.family,
            "status": self.status,
            "detail": self.detail,
            "checks": self.checks,
            "does_not_check": self.does_not_check,
            "evidence": list(self.evidence),
        }


def float_str(value: float) -> str:
    """Format a float reproducibly.

    ``repr`` of a Python float is the shortest string that round-trips, and is
    stable across CPython 3.x, which is what byte-for-byte comparison of
    reports requires.
    """
    return repr(float(value))
