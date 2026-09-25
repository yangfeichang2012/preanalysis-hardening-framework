#!/usr/bin/env python3
"""Write, or verify, the three files a package cannot author by hand.

Three values in a hardened package are derived from the package itself and
therefore must not be typed:

1. the frozen-prefix line count and digest of every append-only gate,
2. the manifest of digests over the tracked file set,
3. the seal that records the manifest's own digest.

``--check`` recomputes all three and reports disagreement without writing.
``--write`` brings them into agreement. Continuous integration runs
``--check``; a maintainer runs ``--write`` once, at freeze time, and then never
again for that version.

The seal is written outside the manifest on purpose. A manifest that recorded
its own digest would be describing a file that does not yet exist at the moment
the digest is taken.

Standard library only. Run from anywhere:

    python3 scripts/seal_package.py --package-root examples/toy_protocol --check
"""

from __future__ import annotations

import argparse
import json
import os
import sys

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from pahf.digest import normalise_relpath, sha256_bytes, sha256_file, walk_tracked
from pahf.errors import PahfError
from pahf.spec import default_spec_path, load

MANIFEST_DEFAULT = "SHA256SUMS.manifest"
SEAL_DEFAULT = "SEAL.json"
APPEND_ONLY = "append-only body enforcement"
FROZEN_MARKER = "FROZEN-PREFIX-END"


def frozen_prefix_facts(root: str, relpath: str) -> "tuple[int, str]":
    """Return ``(line_count, digest)`` for the frozen prefix of ``relpath``.

    The prefix ends at the line carrying ``FROZEN-PREFIX-END``, that line
    included. The digest is taken over the original bytes of those lines with
    their terminators, so a change of line ending inside the prefix is a
    change.
    """
    with open(os.path.join(root, relpath), "rb") as handle:
        lines = handle.read().splitlines(True)
    marker = FROZEN_MARKER.encode("ascii")
    for index, line in enumerate(lines):
        if marker in line:
            count = index + 1
            return count, sha256_bytes(b"".join(lines[:count]))
    raise PahfError("%s carries no %s marker" % (relpath, FROZEN_MARKER))


def manifest_text(root: str, spec, manifest_rel: str) -> str:
    """Return the manifest body for the tracked set, in sorted path order."""
    tracked = walk_tracked(
        root,
        spec.exclude_dirs,
        spec.exclude_suffixes,
        tuple(spec.exclude_paths) + (manifest_rel,),
    )
    lines = [
        "%s  %s\n" % (sha256_file(os.path.join(root, rel)), rel) for rel in tracked
    ]
    return "".join(lines)


def seal_text(digest: str, manifest_rel: str, n_declared: int) -> str:
    """Return the seal body recording the manifest digest."""
    payload = {
        "manifest": manifest_rel,
        "manifest_sha256": digest,
        "n_declared_paths": n_declared,
        "note": (
            "This file records the digest of %s. It is deliberately not listed "
            "inside that manifest: a manifest cannot record its own digest. In "
            "a real deposit this digest is what a trusted timestamp is taken "
            "over; this fixture ships no timestamp token." % manifest_rel
        ),
    }
    return json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def _pin_updates(root: str, spec) -> "list[tuple[str, str, int, str]]":
    """Return ``(gate_id, relpath, lines, digest)`` for append-only gates."""
    out = []
    for gate in spec.gates:
        if gate.family != APPEND_ONLY:
            continue
        rel = normalise_relpath(gate.params["file"])
        count, digest = frozen_prefix_facts(root, rel)
        out.append((gate.gate_id, rel, count, digest))
    return out


def _rewrite_spec_pins(spec_path: str, updates) -> "list[str]":
    """Write recomputed frozen-prefix pins into the specification file."""
    with open(spec_path, "r", encoding="utf-8") as handle:
        raw = json.load(handle)
    changed = []
    by_id = {gate_id: (count, digest) for gate_id, _rel, count, digest in updates}
    for gate in raw["gates"]:
        if gate["gate_id"] not in by_id:
            continue
        count, digest = by_id[gate["gate_id"]]
        params = gate["params"]
        if params.get("frozen_prefix_lines") != count or params.get(
            "frozen_prefix_sha256"
        ) != digest:
            params["frozen_prefix_lines"] = count
            params["frozen_prefix_sha256"] = digest
            changed.append(gate["gate_id"])
    if changed:
        with open(spec_path, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(raw, handle, indent=2, ensure_ascii=False)
            handle.write("\n")
    return changed


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--package-root", required=True)
    parser.add_argument("--spec", default=None)
    parser.add_argument("--manifest", default=MANIFEST_DEFAULT)
    parser.add_argument("--seal", default=SEAL_DEFAULT)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="verify only (the default)")
    mode.add_argument("--write", action="store_true", help="bring the three derived files into agreement")
    args = parser.parse_args(argv)

    root = os.path.abspath(args.package_root)
    spec_path = args.spec or default_spec_path(root)
    manifest_rel = normalise_relpath(args.manifest)
    seal_rel = normalise_relpath(args.seal)
    writing = bool(args.write)

    spec = load(spec_path)

    disagreements = []

    updates = _pin_updates(root, spec)
    if writing:
        for gate_id in _rewrite_spec_pins(spec_path, updates):
            print("rewrote frozen-prefix pin for %s" % gate_id)
        spec = load(spec_path)
    else:
        for gate_id, rel, count, digest in updates:
            params = spec.gate(gate_id).params
            if int(params["frozen_prefix_lines"]) != count:
                disagreements.append(
                    "%s: frozen_prefix_lines is %s, %s has %d line(s) up to the marker"
                    % (gate_id, params["frozen_prefix_lines"], rel, count)
                )
            if str(params["frozen_prefix_sha256"]).lower() != digest:
                disagreements.append(
                    "%s: frozen_prefix_sha256 does not match the first %d line(s) of %s"
                    % (gate_id, count, rel)
                )

    body = manifest_text(root, spec, manifest_rel)
    n_declared = len(body.splitlines())
    manifest_path = os.path.join(root, manifest_rel)
    if writing:
        with open(manifest_path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(body)
        print("wrote %s (%d declared path(s))" % (manifest_rel, n_declared))
    elif not os.path.isfile(manifest_path):
        disagreements.append("%s is absent" % manifest_rel)
    else:
        with open(manifest_path, "r", encoding="utf-8", newline="") as handle:
            if handle.read() != body:
                disagreements.append(
                    "%s does not match the tracked set or its digests" % manifest_rel
                )

    if os.path.isfile(manifest_path):
        digest = sha256_file(manifest_path)
        body_seal = seal_text(digest, manifest_rel, n_declared)
        seal_path = os.path.join(root, seal_rel)
        if writing:
            with open(seal_path, "w", encoding="utf-8", newline="\n") as handle:
                handle.write(body_seal)
            print("wrote %s (manifest_sha256 %s)" % (seal_rel, digest))
        elif not os.path.isfile(seal_path):
            disagreements.append("%s is absent" % seal_rel)
        else:
            with open(seal_path, "r", encoding="utf-8", newline="") as handle:
                if handle.read() != body_seal:
                    disagreements.append(
                        "%s does not record the current digest of %s"
                        % (seal_rel, manifest_rel)
                    )

    if writing:
        return 0
    if disagreements:
        for item in disagreements:
            sys.stderr.write("seal_package: %s\n" % item)
        return 1
    print(
        "seal_package: %s declares %d path(s) and %s matches it; %d append-only pin(s) verified"
        % (manifest_rel, n_declared, seal_rel, len(updates))
    )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except PahfError as exc:
        sys.stderr.write("seal_package: %s\n" % exc)
        raise SystemExit(2)
