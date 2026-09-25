"""Mutation validation of the gates themselves.

A battery that reports PASS is uninformative until someone has shown that it
can report FAIL. This harness does that. For each gate it applies two classes
of change to a throwaway copy of the package:

*Sensitivity* cases inject a defect the gate is specified to catch. The case
passes only if that gate reports FAIL.

*Specificity* cases apply a change the gate is specified to tolerate. The case
passes only if that gate still reports PASS. Without them a battery that fails
on everything would look perfect, which is equally uninformative.

Only the target gate's verdict is asserted. A single defect often trips several
gates at once -- deleting a file breaks both the manifest and its digest -- and
requiring the others to stay green would test coupling rather than the gate.

The source tree is never written to. The harness records a digest over the tree
before and after the suite and reports whether it changed.
"""

from __future__ import annotations

import csv
import io
import json
import os
import shutil
import tempfile
from typing import Any, Callable, Dict, List, Optional, Tuple

from . import __version__
from .digest import normalise_relpath, parse_sha256sums, tree_digest
from .errors import MutationNotApplicable, PahfError
from .result import FAIL, PASS
from .runner import build_report, run_battery
from .spec import GateSpec, Spec

SENSITIVITY = "sensitivity"
SPECIFICITY = "specificity"
NOT_APPLICABLE = "NOT_APPLICABLE"

RecipeFn = Callable[[str, Dict[str, Any]], str]
Recipe = Tuple[str, str, RecipeFn]


# --------------------------------------------------------------------------
# file helpers -- all operate on the throwaway copy
# --------------------------------------------------------------------------


def _path(root: str, rel: str) -> str:
    return os.path.join(root, normalise_relpath(rel))


def _read_bytes(root: str, rel: str) -> bytes:
    target = _path(root, rel)
    if not os.path.isfile(target):
        raise MutationNotApplicable("%s is not present" % rel)
    with open(target, "rb") as handle:
        return handle.read()


def _write_bytes(root: str, rel: str, payload: bytes) -> None:
    target = _path(root, rel)
    os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
    with open(target, "wb") as handle:
        handle.write(payload)


def _read_text(root: str, rel: str) -> str:
    return _read_bytes(root, rel).decode("utf-8")


def _write_text(root: str, rel: str, text: str) -> None:
    _write_bytes(root, rel, text.encode("utf-8"))


def _required_paths(params: Dict[str, Any]) -> List[str]:
    paths = [
        normalise_relpath(item)
        for item in params.get("required_paths", [])
        if not normalise_relpath(item).startswith("gates/")
    ]
    if not paths:
        raise MutationNotApplicable("no required path outside gates/ is declared")
    return paths


def _declared_paths(root: str, params: Dict[str, Any]) -> List[str]:
    manifest_rel = normalise_relpath(params["manifest"])
    entries = parse_sha256sums(_read_text(root, manifest_rel), source=manifest_rel)
    return [rel for _digest, rel in entries]


def _first_letter_line(lines: List[str], upper_bound: int) -> int:
    for index in range(min(upper_bound, len(lines))):
        letters = sum(1 for char in lines[index] if char.isalpha())
        if letters >= 3:
            return index
    raise MutationNotApplicable("no line with letters inside the frozen prefix")


# --------------------------------------------------------------------------
# family 1: file-manifest completeness
# --------------------------------------------------------------------------


def _m1_delete_required(root: str, params: Dict[str, Any]) -> str:
    target = _required_paths(params)[0]
    os.remove(_path(root, target))
    return "delete the required file %s" % target


def _m1_empty_required(root: str, params: Dict[str, Any]) -> str:
    target = _required_paths(params)[-1]
    _write_bytes(root, target, b"")
    return "truncate the required file %s to zero bytes" % target


def _m1_add_undeclared(root: str, params: Dict[str, Any]) -> str:
    _write_text(root, "UNDECLARED_EXTRA.txt", "a tracked file nobody declared\n")
    return "add the tracked but undeclared file UNDECLARED_EXTRA.txt"


def _m1_drop_manifest_line(root: str, params: Dict[str, Any]) -> str:
    manifest_rel = normalise_relpath(params["manifest"])
    lines = _read_text(root, manifest_rel).splitlines(True)
    keep: List[str] = []
    dropped: Optional[str] = None
    for line in reversed(lines):
        if dropped is None and line.strip() and not line.strip().startswith("#"):
            dropped = line.strip().split(None, 1)[1]
            continue
        keep.append(line)
    if dropped is None:
        raise MutationNotApplicable("the manifest declares nothing to drop")
    _write_text(root, manifest_rel, "".join(reversed(keep)))
    return "remove the manifest entry for %s, leaving the file undeclared" % dropped


def _m1_excluded_file(root: str, params: Dict[str, Any]) -> str:
    _write_bytes(root, "__pycache__/ignored.pyc", b"\x00\x01byte-code\n")
    return "add __pycache__/ignored.pyc, which the exclusion policy removes from the tracked set"


def _m1_manifest_comment(root: str, params: Dict[str, Any]) -> str:
    manifest_rel = normalise_relpath(params["manifest"])
    original = _read_text(root, manifest_rel)
    _write_text(root, manifest_rel, "# a comment line\n\n" + original)
    return "insert a comment line and a blank line at the top of the manifest"


# --------------------------------------------------------------------------
# family 2: digest and checksum agreement
# --------------------------------------------------------------------------


def _m2_flip_digest(root: str, params: Dict[str, Any]) -> str:
    manifest_rel = normalise_relpath(params["manifest"])
    lines = _read_text(root, manifest_rel).splitlines(True)
    for index, line in enumerate(lines):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        digest, rest = stripped.split(None, 1)
        flipped = ("1" if digest[0] != "1" else "2") + digest[1:]
        lines[index] = "%s  %s\n" % (flipped, rest)
        _write_text(root, manifest_rel, "".join(lines))
        return "change one character of the digest recorded for %s" % rest
    raise MutationNotApplicable("the manifest records no digests")


def _m2_touch_body(root: str, params: Dict[str, Any]) -> str:
    declared = _declared_paths(root, params)
    candidates = [rel for rel in declared if rel.endswith(".md")] or declared
    if not candidates:
        raise MutationNotApplicable("the manifest declares nothing")
    target = candidates[0]
    _write_bytes(root, target, _read_bytes(root, target) + b" \n")
    return "append one space and a newline to the declared file %s" % target


def _m2_corrupt_seal(root: str, params: Dict[str, Any]) -> str:
    seal_rel = params.get("seal")
    if not seal_rel:
        raise MutationNotApplicable("no seal file is declared")
    seal_rel = normalise_relpath(str(seal_rel))
    key = str(params.get("seal_digest_key", "manifest_sha256"))
    payload = json.loads(_read_text(root, seal_rel))
    if key not in payload:
        raise MutationNotApplicable("the seal has no key %s" % key)
    payload[key] = "0" * 64
    _write_text(root, seal_rel, json.dumps(payload, indent=2, sort_keys=True) + "\n")
    return "replace the manifest digest sealed in %s with a different digest" % seal_rel


def _m2_touch_mtime(root: str, params: Dict[str, Any]) -> str:
    declared = _declared_paths(root, params)
    if not declared:
        raise MutationNotApplicable("the manifest declares nothing")
    target = declared[0]
    os.utime(_path(root, target), (1000000000, 1000000000))
    return "reset the modification time of %s without changing its content" % target


def _m2_add_undeclared(root: str, params: Dict[str, Any]) -> str:
    _write_text(root, "UNDECLARED_EXTRA.txt", "a tracked file nobody declared\n")
    return (
        "add the undeclared file UNDECLARED_EXTRA.txt, which this gate is not "
        "specified to notice"
    )


# --------------------------------------------------------------------------
# family 3: wording banlist
# --------------------------------------------------------------------------


def _banned_phrase(root: str, params: Dict[str, Any]) -> str:
    for raw in _read_text(root, params["banlist"]).splitlines():
        line = raw.strip()
        if line and not line.startswith("#"):
            return line
    raise MutationNotApplicable("the banlist declares no phrases")


def _m3_insert_banned(root: str, params: Dict[str, Any]) -> str:
    phrase = _banned_phrase(root, params)
    target = normalise_relpath(params["scan_paths"][0])
    _write_text(root, target, _read_text(root, target) + "\nThis %s.\n" % phrase)
    return "insert the banned phrasing %r into %s" % (phrase, target)


def _m3_insert_banned_upper(root: str, params: Dict[str, Any]) -> str:
    phrase = _banned_phrase(root, params)
    target = normalise_relpath(params["scan_paths"][0])
    _write_text(root, target, _read_text(root, target) + "\nThis %s.\n" % phrase.upper())
    return "insert the banned phrasing %r in upper case into %s" % (phrase, target)


def _m3_permitted_wording(root: str, params: Dict[str, Any]) -> str:
    target = normalise_relpath(params["scan_paths"][0])
    addition = (
        "\nThis section is consistent with the recorded configuration value and "
        "states no more than the artefact supports.\n"
    )
    _write_text(root, target, _read_text(root, target) + addition)
    return "append a paragraph that uses permitted wording to %s" % target


def _m3_banned_outside_scope(root: str, params: Dict[str, Any]) -> str:
    phrase = _banned_phrase(root, params)
    _write_text(root, "NOT_SCANNED.txt", "This %s.\n" % phrase)
    return (
        "write the banned phrasing %r into NOT_SCANNED.txt, which is outside the "
        "declared scan list" % phrase
    )


# --------------------------------------------------------------------------
# family 4: append-only body enforcement
# --------------------------------------------------------------------------


def _m4_edit_prefix(root: str, params: Dict[str, Any]) -> str:
    rel = normalise_relpath(params["file"])
    frozen = int(params["frozen_prefix_lines"])
    lines = _read_text(root, rel).splitlines(True)
    index = _first_letter_line(lines, frozen)
    line = lines[index]
    position = next(pos for pos, char in enumerate(line) if char.isalpha())
    replacement = "X" if line[position] != "X" else "Y"
    lines[index] = line[:position] + replacement + line[position + 1 :]
    _write_text(root, rel, "".join(lines))
    return "change one character on line %d of %s, inside the frozen prefix" % (
        index + 1,
        rel,
    )


def _m4_delete_prefix_line(root: str, params: Dict[str, Any]) -> str:
    rel = normalise_relpath(params["file"])
    frozen = int(params["frozen_prefix_lines"])
    lines = _read_text(root, rel).splitlines(True)
    if len(lines) < frozen:
        raise MutationNotApplicable("%s is shorter than the frozen prefix" % rel)
    index = frozen - 1
    del lines[index]
    _write_text(root, rel, "".join(lines))
    return "delete line %d of %s, the last line of the frozen prefix" % (index + 1, rel)


def _m4_truncate(root: str, params: Dict[str, Any]) -> str:
    rel = normalise_relpath(params["file"])
    frozen = int(params["frozen_prefix_lines"])
    lines = _read_text(root, rel).splitlines(True)
    keep = max(1, frozen // 2)
    _write_text(root, rel, "".join(lines[:keep]))
    return "truncate %s to %d line(s), above the frozen prefix of %d" % (rel, keep, frozen)


def _m4_append_lines(root: str, params: Dict[str, Any]) -> str:
    rel = normalise_relpath(params["file"])
    addition = (
        "\n### Correction recorded after the freeze\n"
        "The wording above is retained; this note is appended.\n"
    )
    _write_text(root, rel, _read_text(root, rel) + addition)
    return "append a correction note after the frozen prefix of %s" % rel


def _m4_append_blank(root: str, params: Dict[str, Any]) -> str:
    rel = normalise_relpath(params["file"])
    _write_bytes(root, rel, _read_bytes(root, rel) + b"\n")
    return "append one blank line to the end of %s" % rel


# --------------------------------------------------------------------------
# family 5: claim-registry closure
# --------------------------------------------------------------------------


def _load_registry(root: str, params: Dict[str, Any]) -> Tuple[List[str], List[List[str]]]:
    text = _read_text(root, params["registry"])
    reader = csv.reader(io.StringIO(text, newline=""))
    table = [row for row in reader if row]
    if len(table) < 2:
        raise MutationNotApplicable("the registry has no data rows")
    return table[0], table[1:]


def _save_registry(root: str, params: Dict[str, Any], header: List[str], rows: List[List[str]]) -> None:
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(header)
    writer.writerows(rows)
    _write_text(root, params["registry"], buffer.getvalue())


def _m5_blank_closure(root: str, params: Dict[str, Any]) -> str:
    header, rows = _load_registry(root, params)
    column = str(params["closure_column"])
    if column not in header:
        raise MutationNotApplicable("the registry has no column %s" % column)
    rows[0][header.index(column)] = ""
    _save_registry(root, params, header, rows)
    return "blank the %s cell of the first registered claim" % column


def _m5_duplicate_id(root: str, params: Dict[str, Any]) -> str:
    header, rows = _load_registry(root, params)
    column = str(params.get("id_column", params["required_columns"][0]))
    if column not in header or len(rows) < 2:
        raise MutationNotApplicable("cannot duplicate an identifier")
    index = header.index(column)
    rows[1][index] = rows[0][index]
    _save_registry(root, params, header, rows)
    return "give two claims the same %s value" % column


def _m5_missing_artefact(root: str, params: Dict[str, Any]) -> str:
    header, rows = _load_registry(root, params)
    column = str(params["artifact_column"])
    if column not in header:
        raise MutationNotApplicable("the registry has no column %s" % column)
    rows[0][header.index(column)] = "artefacts/does_not_exist.csv"
    _save_registry(root, params, header, rows)
    return "point the first claim at a supporting artefact that is not in the package"


def _m5_drop_column(root: str, params: Dict[str, Any]) -> str:
    header, rows = _load_registry(root, params)
    required = [str(name) for name in params["required_columns"]]
    droppable = [name for name in required if name != str(params.get("id_column", required[0]))]
    if not droppable or droppable[-1] not in header:
        raise MutationNotApplicable("no required column can be dropped")
    target = droppable[-1]
    index = header.index(target)
    new_header = header[:index] + header[index + 1 :]
    new_rows = [row[:index] + row[index + 1 :] for row in rows]
    _save_registry(root, params, new_header, new_rows)
    return "remove the required column %s from the registry header" % target


def _m5_append_row(root: str, params: Dict[str, Any]) -> str:
    header, rows = _load_registry(root, params)
    template = list(rows[0])
    id_column = str(params.get("id_column", params["required_columns"][0]))
    template[header.index(id_column)] = "CL-APPENDED"
    if "claim_text" in header:
        template[header.index("claim_text")] = "An additional registered claim."
    _save_registry(root, params, header, rows + [template])
    return "append a fully populated claim row that reuses an existing artefact"


def _m5_reverse_rows(root: str, params: Dict[str, Any]) -> str:
    header, rows = _load_registry(root, params)
    _save_registry(root, params, header, list(reversed(rows)))
    return "reverse the order of the claim rows"


# --------------------------------------------------------------------------
# family 6: cross-environment comparison
# --------------------------------------------------------------------------


def _load_env(root: str, params: Dict[str, Any]) -> Dict[str, Any]:
    return json.loads(_read_text(root, params["report"]))


def _save_env(root: str, params: Dict[str, Any], payload: Dict[str, Any]) -> None:
    _write_text(
        root,
        params["report"],
        json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False) + "\n",
    )


def _first_diff(payload: Dict[str, Any]) -> Tuple[Dict[str, Any], str, str]:
    for chunk in payload.get("chunk_comparisons", []):
        differing = chunk.get("columns_differing") or {}
        for column in sorted(differing):
            return chunk, str(chunk.get("chunk", "?")), column
    raise MutationNotApplicable("the report records no differing column")


def _m6_over_tolerance(root: str, params: Dict[str, Any]) -> str:
    payload = _load_env(root, params)
    chunk, name, column = _first_diff(payload)
    chunk["columns_differing"][column]["max_abs_diff"] = float(params["abs_tolerance"]) * 10.0
    _save_env(root, params, payload)
    return "raise the maximum absolute difference for %s in chunk %s to ten times the declared tolerance" % (
        column,
        name,
    )


def _m6_nan_mismatch(root: str, params: Dict[str, Any]) -> str:
    payload = _load_env(root, params)
    chunk, name, column = _first_diff(payload)
    chunk["columns_differing"][column]["nan_mismatch"] = True
    _save_env(root, params, payload)
    return "flag a missing-value pattern mismatch for %s in chunk %s" % (column, name)


def _m6_undeclared_column(root: str, params: Dict[str, Any]) -> str:
    payload = _load_env(root, params)
    chunk, name, _column = _first_diff(payload)
    chunk["columns_differing"]["column_not_declared_as_drifting"] = {
        "max_abs_diff": float(params["abs_tolerance"]) / 100.0,
        "nan_mismatch": False,
    }
    _save_env(root, params, payload)
    return (
        "record a within-tolerance difference in chunk %s for a column that was "
        "not declared as drifting" % name
    )


def _m6_halve_difference(root: str, params: Dict[str, Any]) -> str:
    payload = _load_env(root, params)
    chunk, name, column = _first_diff(payload)
    current = float(chunk["columns_differing"][column]["max_abs_diff"])
    chunk["columns_differing"][column]["max_abs_diff"] = current / 2.0
    _save_env(root, params, payload)
    return "halve the maximum absolute difference for %s in chunk %s, staying within tolerance" % (
        column,
        name,
    )


def _m6_add_not_compared(root: str, params: Dict[str, Any]) -> str:
    payload = _load_env(root, params)
    items = payload.setdefault("not_compared", [])
    if not isinstance(items, list):
        raise MutationNotApplicable("not_compared is not a list")
    items.append("an_additional_comparison_that_was_not_performed")
    _save_env(root, params, payload)
    return (
        "add an item to the list of comparisons that were not performed, which "
        "widens the coverage gap without contradicting the tolerance"
    )


RECIPES: Dict[str, Tuple[Recipe, ...]] = {
    "file-manifest completeness": (
        (SENSITIVITY, "delete_a_required_file", _m1_delete_required),
        (SENSITIVITY, "empty_a_required_file", _m1_empty_required),
        (SENSITIVITY, "add_an_undeclared_tracked_file", _m1_add_undeclared),
        (SENSITIVITY, "drop_a_manifest_entry", _m1_drop_manifest_line),
        (SPECIFICITY, "add_a_file_under_an_excluded_directory", _m1_excluded_file),
        (SPECIFICITY, "insert_a_comment_into_the_manifest", _m1_manifest_comment),
    ),
    "digest and checksum agreement": (
        (SENSITIVITY, "flip_one_character_of_a_recorded_digest", _m2_flip_digest),
        (SENSITIVITY, "change_the_content_of_a_declared_file", _m2_touch_body),
        (SENSITIVITY, "corrupt_the_sealed_manifest_digest", _m2_corrupt_seal),
        (SPECIFICITY, "reset_a_modification_time", _m2_touch_mtime),
        (SPECIFICITY, "add_an_undeclared_file", _m2_add_undeclared),
    ),
    "wording banlist": (
        (SENSITIVITY, "insert_a_banned_phrasing", _m3_insert_banned),
        (SENSITIVITY, "insert_a_banned_phrasing_in_upper_case", _m3_insert_banned_upper),
        (SPECIFICITY, "append_permitted_wording", _m3_permitted_wording),
        (SPECIFICITY, "insert_a_banned_phrasing_outside_the_scan_list", _m3_banned_outside_scope),
    ),
    "append-only body enforcement": (
        (SENSITIVITY, "edit_one_character_inside_the_frozen_prefix", _m4_edit_prefix),
        (SENSITIVITY, "delete_a_line_from_the_frozen_prefix", _m4_delete_prefix_line),
        (SENSITIVITY, "truncate_the_body_above_the_frozen_prefix", _m4_truncate),
        (SPECIFICITY, "append_after_the_frozen_prefix", _m4_append_lines),
        (SPECIFICITY, "append_a_blank_line_at_the_end", _m4_append_blank),
    ),
    "claim-registry closure": (
        (SENSITIVITY, "blank_a_closure_cell", _m5_blank_closure),
        (SENSITIVITY, "duplicate_a_claim_identifier", _m5_duplicate_id),
        (SENSITIVITY, "name_an_artefact_that_is_absent", _m5_missing_artefact),
        (SENSITIVITY, "drop_a_required_column", _m5_drop_column),
        (SPECIFICITY, "append_a_fully_populated_claim", _m5_append_row),
        (SPECIFICITY, "reverse_the_row_order", _m5_reverse_rows),
    ),
    "cross-environment comparison against a declared tolerance": (
        (SENSITIVITY, "exceed_the_declared_tolerance", _m6_over_tolerance),
        (SENSITIVITY, "introduce_a_missing_value_pattern_mismatch", _m6_nan_mismatch),
        (SENSITIVITY, "record_drift_in_an_undeclared_column", _m6_undeclared_column),
        (SPECIFICITY, "reduce_a_difference_within_tolerance", _m6_halve_difference),
        (SPECIFICITY, "widen_the_uncompared_set", _m6_add_not_compared),
    ),
}


def _copy_package(source_root: str, destination: str) -> str:
    target = os.path.join(destination, "package")
    shutil.copytree(source_root, target, symlinks=False)
    return target


def _run_case(
    source_root: str,
    spec: Spec,
    gate: GateSpec,
    kind: str,
    name: str,
    recipe: RecipeFn,
) -> Tuple[str, str]:
    """Apply one mutation to a copy and return ``(description, observed)``."""
    with tempfile.TemporaryDirectory(prefix="pahf_mutate_") as scratch:
        copy_root = _copy_package(source_root, scratch)
        description = recipe(copy_root, gate.params)
        verdicts = {item.gate_id: item.status for item in run_battery(copy_root, spec)}
    return description, verdicts.get(gate.gate_id, NOT_APPLICABLE)


def run_mutation_suite(source_root: str, spec: Spec) -> Dict[str, Any]:
    """Run every mutation case and return the report mapping."""
    walk_kwargs = {
        "exclude_dirs": spec.exclude_dirs,
        "exclude_suffixes": spec.exclude_suffixes,
        "exclude_paths": spec.exclude_paths,
    }
    digest_before = tree_digest(source_root, **walk_kwargs)

    baseline_results = run_battery(source_root, spec)
    baseline = build_report(spec, baseline_results)
    failing = sorted(item.gate_id for item in baseline_results if item.status == FAIL)
    if failing:
        raise PahfError(
            "the unmutated package does not pass its own battery (%s); sensitivity "
            "cases would be meaningless" % ", ".join(failing)
        )

    cases: List[Dict[str, Any]] = []
    covered: List[str] = []
    for gate in spec.gates:
        if gate.skip_reason:
            continue
        recipes = RECIPES.get(gate.family, ())
        if recipes:
            covered.append(gate.gate_id)
        for index, (kind, name, recipe) in enumerate(recipes, start=1):
            case_id = "%s#%02d" % (gate.gate_id, index)
            expected = FAIL if kind == SENSITIVITY else PASS
            try:
                description, observed = _run_case(source_root, spec, gate, kind, name, recipe)
            except MutationNotApplicable as exc:
                cases.append(
                    {
                        "case_id": case_id,
                        "class": kind,
                        "target_gate": gate.gate_id,
                        "family": gate.family,
                        "recipe": name,
                        "mutation": "not applicable to this package: %s" % exc,
                        "expected": expected,
                        "observed": NOT_APPLICABLE,
                        "as_specified": None,
                    }
                )
                continue
            cases.append(
                {
                    "case_id": case_id,
                    "class": kind,
                    "target_gate": gate.gate_id,
                    "family": gate.family,
                    "recipe": name,
                    "mutation": description,
                    "expected": expected,
                    "observed": observed,
                    "as_specified": observed == expected,
                }
            )

    digest_after = tree_digest(source_root, **walk_kwargs)

    n_sensitivity = sum(1 for case in cases if case["class"] == SENSITIVITY)
    n_specificity = sum(1 for case in cases if case["class"] == SPECIFICITY)
    n_as_specified = sum(1 for case in cases if case["as_specified"] is True)
    n_not_as_specified = sum(1 for case in cases if case["as_specified"] is False)
    n_not_applicable = sum(1 for case in cases if case["as_specified"] is None)

    return {
        "pahf_version": __version__,
        "spec_version": spec.spec_version,
        "package_name": spec.package_name,
        "n_cases": len(cases),
        "n_sensitivity": n_sensitivity,
        "n_specificity": n_specificity,
        "n_as_specified": n_as_specified,
        "n_not_as_specified": n_not_as_specified,
        "n_not_applicable": n_not_applicable,
        "n_gates_covered": len(covered),
        "n_gates_in_spec": len(spec.gates),
        "gates_covered": sorted(covered),
        "source_tree_digest": digest_before,
        "source_tree_unmodified": digest_before == digest_after,
        "baseline": {
            "format": baseline["format"],
            "numeric": baseline["numeric"],
        },
        "note": (
            "only the target gate's verdict is asserted; a single defect often "
            "trips several gates, and requiring the others to stay green would "
            "test coupling rather than the gate under test"
        ),
        "cases": cases,
    }


def any_not_as_specified(report: Dict[str, Any]) -> bool:
    """Return True if any case did not behave as specified."""
    return int(report["n_not_as_specified"]) > 0
