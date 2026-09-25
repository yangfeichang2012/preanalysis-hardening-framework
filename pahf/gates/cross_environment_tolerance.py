"""Family 6: cross-environment comparison against a declared tolerance.

A re-run under different library versions is compared column by column against
the deposited tables. The gate passes when every difference sits at or below a
tolerance that was declared in advance, when the only columns that differ are
the ones already known to drift, and when no missing-value pattern changed.

Two boundaries are structural and are reported in the detail string rather
than buried. First, items in ``not_compared`` are outside the verdict: a
coverage gap is not evidence of agreement. Second, agreement across the
declared environments is not environment-independence.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Tuple

from ..digest import normalise_relpath
from ..errors import PackageError
from ..result import FAIL, PASS, float_str
from ..util import preview, read_json


def _as_float(value: Any, where: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise PackageError("%s must be a number" % where)
    number = float(value)
    if math.isnan(number) or math.isinf(number):
        raise PackageError("%s must be finite" % where)
    return number


def run(root: str, gate, spec) -> Tuple[str, str, List[str]]:
    params = gate.params
    report_rel = normalise_relpath(params["report"])
    tolerance = float(params["abs_tolerance"])
    expected = {str(name) for name in params["expected_drifting_columns"]}
    require_nan_match = bool(params.get("require_nan_pattern_match", True))

    report = read_json(root, report_rel, "cross-environment report")
    if not isinstance(report, dict):
        raise PackageError("%s must contain a JSON object" % report_rel)

    environments = report.get("environments")
    if not isinstance(environments, dict) or len(environments) < 2:
        raise PackageError(
            "%s must declare at least two environments under 'environments'" % report_rel
        )

    comparisons = report.get("chunk_comparisons")
    if not isinstance(comparisons, list) or not comparisons:
        raise PackageError(
            "%s must declare a non-empty 'chunk_comparisons' list" % report_rel
        )

    not_compared = report.get("not_compared", [])
    if not isinstance(not_compared, list):
        raise PackageError("%s: 'not_compared' must be a list" % report_rel)

    over_tolerance: List[str] = []
    unexpected_columns: List[str] = []
    nan_mismatches: List[str] = []
    partial_schema: List[str] = []
    worst = -1.0
    worst_chunk = ""
    n_column_comparisons = 0

    for index, chunk in enumerate(comparisons):
        if not isinstance(chunk, dict):
            raise PackageError("%s: chunk_comparisons[%d] must be an object" % (report_rel, index))
        name = str(chunk.get("chunk", "chunk_%d" % index))
        if bool(chunk.get("schema_is_partial", False)):
            partial_schema.append(name)

        differing = chunk.get("columns_differing", {})
        if not isinstance(differing, dict):
            raise PackageError(
                "%s: chunk %s 'columns_differing' must be an object" % (report_rel, name)
            )

        for column in sorted(differing):
            record = differing[column]
            if not isinstance(record, dict):
                raise PackageError(
                    "%s: chunk %s column %s must map to an object" % (report_rel, name, column)
                )
            n_column_comparisons += 1
            if column not in expected:
                unexpected_columns.append("%s:%s" % (name, column))
            magnitude = _as_float(
                record.get("max_abs_diff"),
                "%s chunk %s column %s max_abs_diff" % (report_rel, name, column),
            )
            if magnitude < 0.0:
                raise PackageError(
                    "%s: chunk %s column %s max_abs_diff is negative" % (report_rel, name, column)
                )
            if magnitude > worst:
                worst = magnitude
                worst_chunk = name
            if magnitude > tolerance:
                over_tolerance.append(
                    "%s:%s=%s" % (name, column, float_str(magnitude))
                )
            if require_nan_match and bool(record.get("nan_mismatch", False)):
                nan_mismatches.append("%s:%s" % (name, column))

    evidence: List[str] = []
    problems: List[str] = []
    if over_tolerance:
        problems.append(
            "%d comparison(s) exceed the declared absolute tolerance %s (%s)"
            % (len(over_tolerance), float_str(tolerance), preview(over_tolerance))
        )
        evidence.extend("over tolerance: %s" % item for item in over_tolerance)
    if unexpected_columns:
        problems.append(
            "%d column(s) differ that were not declared as drifting (%s)"
            % (len(unexpected_columns), preview(unexpected_columns))
        )
        evidence.extend("undeclared drift: %s" % item for item in unexpected_columns)
    if nan_mismatches:
        problems.append(
            "%d comparison(s) report a missing-value pattern mismatch (%s)"
            % (len(nan_mismatches), preview(nan_mismatches))
        )
        evidence.extend("nan pattern mismatch: %s" % item for item in nan_mismatches)

    if problems:
        return FAIL, "; ".join(problems), evidence

    worst_clause = (
        "largest absolute difference %s, in chunk %s" % (float_str(worst), worst_chunk)
        if n_column_comparisons
        else "no column differed in any compared chunk"
    )
    detail = (
        "%d chunk(s) compared across %d declared environments; %s; that is at or "
        "below the declared tolerance %s; %d chunk(s) compared under a partial "
        "schema; %d item(s) listed as not compared and therefore outside this verdict"
        % (
            len(comparisons),
            len(environments),
            worst_clause,
            float_str(tolerance),
            len(partial_schema),
            len(not_compared),
        )
    )
    return PASS, detail, []
