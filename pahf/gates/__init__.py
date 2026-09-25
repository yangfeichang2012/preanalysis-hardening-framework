"""The six domain-independent gate families.

Each module exposes ``run(root, gate, spec) -> (status, detail, evidence)``.
Implementations are selected by the gate's declared ``family``, not by its
``gate_id``, so that a project can name its gates whatever its own numbering
scheme requires.
"""

from __future__ import annotations

from typing import Any, Callable, Dict, List, Tuple

from . import (
    append_only_body,
    claim_registry_closure,
    cross_environment_tolerance,
    digest_agreement,
    manifest_completeness,
    wording_banlist,
)

GateCallable = Callable[[str, Any, Any], Tuple[str, str, List[str]]]

DISPATCH: Dict[str, GateCallable] = {
    "file-manifest completeness": manifest_completeness.run,
    "digest and checksum agreement": digest_agreement.run,
    "wording banlist": wording_banlist.run,
    "append-only body enforcement": append_only_body.run,
    "claim-registry closure": claim_registry_closure.run,
    "cross-environment comparison against a declared tolerance": cross_environment_tolerance.run,
}

__all__ = ["DISPATCH", "GateCallable"]
