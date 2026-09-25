"""Gate specification: loading and structural validation.

The specification is JSON rather than YAML for one reason: the standard library
can parse JSON and cannot parse YAML, and a framework whose integrity checks
require a third-party parser has an integrity claim it cannot honour once that
parser stops resolving. ``schema/gate_spec.schema.json`` describes the same
structure for external validators; the validation performed here is
independent of it and uses no third-party code.

One validation rule is not a formality. Every gate must carry a non-empty
``does_not_check``, and a placeholder such as ``n/a`` is rejected. A gate whose
boundary is undeclared is the failure mode this framework exists to remove.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple

from .errors import SpecError
from .result import CATEGORIES

#: The six domain-independent gate families.
FAMILIES: Tuple[str, ...] = (
    "file-manifest completeness",
    "digest and checksum agreement",
    "wording banlist",
    "append-only body enforcement",
    "claim-registry closure",
    "cross-environment comparison against a declared tolerance",
)

#: Parameters each family requires. Extra parameters are permitted; absent
#: required parameters are a specification error, not a runtime surprise.
REQUIRED_PARAMS: Dict[str, Tuple[str, ...]] = {
    "file-manifest completeness": ("manifest", "required_paths"),
    "digest and checksum agreement": ("manifest",),
    "wording banlist": ("banlist", "scan_paths"),
    "append-only body enforcement": (
        "file",
        "frozen_prefix_lines",
        "frozen_prefix_sha256",
    ),
    "claim-registry closure": (
        "registry",
        "required_columns",
        "closure_column",
        "artifact_column",
    ),
    "cross-environment comparison against a declared tolerance": (
        "report",
        "abs_tolerance",
        "expected_drifting_columns",
    ),
}

DEFAULT_EXCLUDE_DIRS: Tuple[str, ...] = (
    ".git",
    ".hg",
    ".svn",
    ".ipynb_checkpoints",
    ".pytest_cache",
    "__pycache__",
)
DEFAULT_EXCLUDE_SUFFIXES: Tuple[str, ...] = (".pyc", ".pyo")

#: Strings that do not count as a declared boundary.
_EMPTY_BOUNDARIES = frozenset(
    ["", "-", "--", "n/a", "na", "none", "nil", "tbd", "todo", "unknown", "?"]
)

DEFAULT_SPEC_RELPATH = os.path.join("gates", "gate_spec.json")


@dataclass
class GateSpec:
    """One gate as declared in the specification."""

    gate_id: str
    category: str
    family: str
    checks: str
    does_not_check: str
    params: Dict[str, Any] = field(default_factory=dict)
    skip_reason: Optional[str] = None


@dataclass
class Spec:
    """A validated gate specification."""

    spec_version: str
    package_name: str
    gates: List[GateSpec]
    exclude_dirs: Tuple[str, ...] = DEFAULT_EXCLUDE_DIRS
    exclude_suffixes: Tuple[str, ...] = DEFAULT_EXCLUDE_SUFFIXES
    exclude_paths: Tuple[str, ...] = ()

    def gate(self, gate_id: str) -> GateSpec:
        """Return the gate with ``gate_id``."""
        for candidate in self.gates:
            if candidate.gate_id == gate_id:
                return candidate
        raise SpecError("no gate with id %s" % gate_id)


def _require_str(obj: Dict[str, Any], key: str, where: str) -> str:
    value = obj.get(key)
    if not isinstance(value, str) or not value.strip():
        raise SpecError("%s: %s must be a non-empty string" % (where, key))
    return value


def _require_list_of_str(obj: Dict[str, Any], key: str, where: str) -> List[str]:
    value = obj.get(key)
    if not isinstance(value, list) or not value:
        raise SpecError("%s: %s must be a non-empty list" % (where, key))
    for item in value:
        if not isinstance(item, str) or not item.strip():
            raise SpecError("%s: every entry of %s must be a non-empty string" % (where, key))
    return list(value)


def _validate_params(family: str, params: Dict[str, Any], where: str) -> None:
    for key in REQUIRED_PARAMS[family]:
        if key not in params:
            raise SpecError("%s: family %r requires parameter %s" % (where, family, key))
    if family == "append-only body enforcement":
        lines = params["frozen_prefix_lines"]
        if not isinstance(lines, int) or isinstance(lines, bool) or lines < 1:
            raise SpecError("%s: frozen_prefix_lines must be a positive integer" % where)
        digest = params["frozen_prefix_sha256"]
        if not isinstance(digest, str) or len(digest) != 64:
            raise SpecError("%s: frozen_prefix_sha256 must be a 64-character digest" % where)
    if family == "cross-environment comparison against a declared tolerance":
        tolerance = params["abs_tolerance"]
        if isinstance(tolerance, bool) or not isinstance(tolerance, (int, float)):
            raise SpecError("%s: abs_tolerance must be a number" % where)
        if float(tolerance) <= 0.0:
            raise SpecError("%s: abs_tolerance must be greater than zero" % where)
        if not isinstance(params["expected_drifting_columns"], list):
            raise SpecError("%s: expected_drifting_columns must be a list" % where)
    for key in ("required_paths", "scan_paths", "required_columns"):
        if key in params:
            if not isinstance(params[key], list) or not params[key]:
                raise SpecError("%s: %s must be a non-empty list" % (where, key))


def _validate_gate(raw: Any, index: int, seen: Sequence[str]) -> GateSpec:
    where = "gates[%d]" % index
    if not isinstance(raw, dict):
        raise SpecError("%s must be an object" % where)

    gate_id = _require_str(raw, "gate_id", where)
    if gate_id in seen:
        raise SpecError("%s: duplicate gate_id %s" % (where, gate_id))

    category = _require_str(raw, "category", where)
    if category not in CATEGORIES:
        raise SpecError(
            "%s: category must be one of %s" % (where, ", ".join(CATEGORIES))
        )

    family = _require_str(raw, "family", where)
    if family not in FAMILIES:
        raise SpecError("%s: unknown family %r" % (where, family))

    checks = _require_str(raw, "checks", where)

    boundary = raw.get("does_not_check")
    if not isinstance(boundary, str) or boundary.strip().lower().rstrip(".") in _EMPTY_BOUNDARIES:
        raise SpecError(
            "%s: does_not_check must state what gate %s is silent about; "
            "an empty value or a placeholder is not accepted" % (where, gate_id)
        )

    params = raw.get("params", {})
    if not isinstance(params, dict):
        raise SpecError("%s: params must be an object" % where)
    _validate_params(family, params, where)

    skip_reason: Optional[str] = None
    if "skip" in raw:
        skip = raw["skip"]
        if not isinstance(skip, dict):
            raise SpecError("%s: skip must be an object" % where)
        skip_reason = _require_str(skip, "reason", "%s.skip" % where)

    unknown = sorted(
        set(raw) - {"gate_id", "category", "family", "checks", "does_not_check", "params", "skip"}
    )
    if unknown:
        raise SpecError("%s: unknown key(s) %s" % (where, ", ".join(unknown)))

    return GateSpec(
        gate_id=gate_id,
        category=category,
        family=family,
        checks=checks,
        does_not_check=boundary,
        params=params,
        skip_reason=skip_reason,
    )


def validate(raw: Any) -> Spec:
    """Validate a parsed specification and return a :class:`Spec`."""
    if not isinstance(raw, dict):
        raise SpecError("the specification must be a JSON object")

    unknown = sorted(set(raw) - {"spec_version", "package_name", "exclude", "gates"})
    if unknown:
        raise SpecError("unknown top-level key(s) %s" % ", ".join(unknown))

    spec_version = _require_str(raw, "spec_version", "spec")
    package_name = _require_str(raw, "package_name", "spec")

    gates_raw = raw.get("gates")
    if not isinstance(gates_raw, list) or not gates_raw:
        raise SpecError("spec: gates must be a non-empty list")

    gates: List[GateSpec] = []
    for index, item in enumerate(gates_raw):
        gates.append(_validate_gate(item, index, [g.gate_id for g in gates]))

    exclude_dirs = DEFAULT_EXCLUDE_DIRS
    exclude_suffixes = DEFAULT_EXCLUDE_SUFFIXES
    exclude_paths: Tuple[str, ...] = ()
    if "exclude" in raw:
        exclude = raw["exclude"]
        if not isinstance(exclude, dict):
            raise SpecError("spec: exclude must be an object")
        unknown = sorted(set(exclude) - {"dirs", "suffixes", "paths"})
        if unknown:
            raise SpecError("spec.exclude: unknown key(s) %s" % ", ".join(unknown))
        if "dirs" in exclude:
            exclude_dirs = tuple(_require_list_of_str(exclude, "dirs", "spec.exclude"))
        if "suffixes" in exclude:
            exclude_suffixes = tuple(
                _require_list_of_str(exclude, "suffixes", "spec.exclude")
            )
        if "paths" in exclude:
            exclude_paths = tuple(_require_list_of_str(exclude, "paths", "spec.exclude"))

    return Spec(
        spec_version=spec_version,
        package_name=package_name,
        gates=gates,
        exclude_dirs=exclude_dirs,
        exclude_suffixes=exclude_suffixes,
        exclude_paths=exclude_paths,
    )


def load(path: str) -> Spec:
    """Load and validate a specification from ``path``."""
    if not os.path.isfile(path):
        raise SpecError("gate specification not found: %s" % path)
    with open(path, "r", encoding="utf-8") as handle:
        try:
            raw = json.load(handle)
        except ValueError as exc:
            raise SpecError("gate specification is not valid JSON: %s" % exc)
    return validate(raw)


def default_spec_path(package_root: str) -> str:
    """Return the conventional specification path inside a package."""
    return os.path.join(package_root, DEFAULT_SPEC_RELPATH)
