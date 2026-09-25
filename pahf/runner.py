"""Run the battery and build a report.

Two policies are enforced here.

*Fail closed.* A gate that raises is reported FAIL with the reason, never PASS
and never omitted. An integrity battery whose errors look like successes is
worse than no battery.

*Never sum across categories.* Format gates and numeric gates answer different
questions, and a combined "27 of 28 passed" invites the reader to average them.
Counts are reported per category only.
"""

from __future__ import annotations

from typing import Any, Dict, List

from . import __version__
from .errors import PahfError
from .gates import DISPATCH
from .result import CATEGORIES, FAIL, GateResult, PASS, SKIP
from .spec import Spec

REPORTING_POLICY = (
    "verdict counts are reported per category and are never summed across categories"
)


def run_battery(package_root: str, spec: Spec) -> List[GateResult]:
    """Run every gate in specification order and return the verdicts."""
    results: List[GateResult] = []
    for gate in spec.gates:
        if gate.skip_reason:
            results.append(
                GateResult(
                    gate_id=gate.gate_id,
                    category=gate.category,
                    family=gate.family,
                    status=SKIP,
                    detail="skipped by design: %s" % gate.skip_reason,
                    checks=gate.checks,
                    does_not_check=gate.does_not_check,
                    evidence=[],
                )
            )
            continue

        implementation = DISPATCH[gate.family]
        try:
            status, detail, evidence = implementation(package_root, gate, spec)
        except PahfError as exc:
            status, detail, evidence = FAIL, "gate could not complete: %s" % exc, []
        except Exception as exc:  # noqa: BLE001 - fail closed on any defect
            status, detail, evidence = (
                FAIL,
                "gate raised %s: %s" % (type(exc).__name__, exc),
                [],
            )

        results.append(
            GateResult(
                gate_id=gate.gate_id,
                category=gate.category,
                family=gate.family,
                status=status,
                detail=detail,
                checks=gate.checks,
                does_not_check=gate.does_not_check,
                evidence=list(evidence),
            )
        )
    return results


def _tally(results: List[GateResult], category: str) -> Dict[str, int]:
    subset = [item for item in results if item.category == category]
    return {
        "n_gates": len(subset),
        "n_pass": sum(1 for item in subset if item.status == PASS),
        "n_fail": sum(1 for item in subset if item.status == FAIL),
        "n_skip": sum(1 for item in subset if item.status == SKIP),
    }


def build_report(spec: Spec, results: List[GateResult]) -> Dict[str, Any]:
    """Assemble the report mapping.

    The mapping carries no timestamp, no absolute path, no interpreter version
    and no platform string, so that two runs of the same package on different
    machines produce the same bytes. Environment facts are available from
    ``python3 -m pahf environment`` and are deliberately kept out of here.
    """
    report: Dict[str, Any] = {
        "pahf_version": __version__,
        "spec_version": spec.spec_version,
        "package_name": spec.package_name,
        "reporting_policy": REPORTING_POLICY,
        "gates": [item.to_dict() for item in results],
    }
    for category in CATEGORIES:
        report[category] = _tally(results, category)
    return report


def any_failure(results: List[GateResult]) -> bool:
    """Return True if any gate reported FAIL."""
    return any(item.status == FAIL for item in results)
