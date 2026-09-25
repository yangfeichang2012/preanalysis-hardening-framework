"""Command line interface.

Exit codes are part of the contract, because a continuous-integration job reads
them and nothing else:

* ``0`` -- every gate passed, or every mutation case behaved as specified
* ``1`` -- a gate reported FAIL, or a mutation case did not behave as specified
* ``2`` -- the invocation, the specification or the package was unusable
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from typing import List, Optional, Sequence

from . import __version__
from .errors import PahfError
from .mutate import any_not_as_specified, run_mutation_suite
from .report import (
    environment_report,
    gate_report_to_text,
    mutation_report_to_text,
    to_json_bytes,
    write_bytes,
)
from .runner import any_failure, build_report, run_battery
from .spec import default_spec_path, load

EXIT_OK = 0
EXIT_GATE_FAILED = 1
EXIT_UNUSABLE = 2


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python3 -m pahf",
        description=(
            "Run six domain-independent gate families over a pre-analysis "
            "package, and validate those gates by mutation."
        ),
    )
    parser.add_argument("--version", action="version", version="pahf %s" % __version__)
    subparsers = parser.add_subparsers(dest="command", required=True)

    for name, help_text in (
        ("check", "run the gate battery over a package"),
        ("mutate", "validate the gates by mutating a copy of the package"),
    ):
        sub = subparsers.add_parser(name, help=help_text)
        sub.add_argument(
            "--package-root",
            default=".",
            help="directory of the package under test (default: the current directory)",
        )
        sub.add_argument(
            "--spec",
            default=None,
            help="gate specification (default: <package-root>/gates/gate_spec.json)",
        )
        sub.add_argument("--json", dest="json_out", default=None, help="write the report as JSON")
        sub.add_argument("--text", dest="text_out", default=None, help="write the report as text")
        sub.add_argument(
            "--quiet", action="store_true", help="do not write the report to standard output"
        )

    env = subparsers.add_parser(
        "environment", help="print interpreter and platform facts (not byte-comparable)"
    )
    env.add_argument("--json", dest="json_out", default=None, help="write the facts as JSON")

    return parser


def _emit(payload: bytes, path: Optional[str], quiet: bool) -> None:
    if path:
        write_bytes(path, payload)
    if not quiet:
        sys.stdout.write(payload.decode("utf-8"))


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Entry point. Returns a process exit code."""
    parser = _build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)

    if args.command == "environment":
        payload = to_json_bytes(environment_report())
        _emit(payload, args.json_out, quiet=False)
        return EXIT_OK

    package_root = os.path.abspath(args.package_root)
    if not os.path.isdir(package_root):
        sys.stderr.write("pahf: package root is not a directory: %s\n" % args.package_root)
        return EXIT_UNUSABLE

    spec_path = args.spec or default_spec_path(package_root)
    try:
        spec = load(spec_path)
    except PahfError as exc:
        sys.stderr.write("pahf: %s\n" % exc)
        return EXIT_UNUSABLE

    if args.command == "check":
        results = run_battery(package_root, spec)
        report = build_report(spec, results)
        json_payload = to_json_bytes(report)
        text_payload = gate_report_to_text(report)
        if args.json_out:
            write_bytes(args.json_out, json_payload)
        if args.text_out:
            write_bytes(args.text_out, text_payload)
        if not args.quiet:
            sys.stdout.write(text_payload.decode("utf-8"))
        return EXIT_GATE_FAILED if any_failure(results) else EXIT_OK

    try:
        report = run_mutation_suite(package_root, spec)
    except PahfError as exc:
        sys.stderr.write("pahf: %s\n" % exc)
        return EXIT_UNUSABLE
    json_payload = to_json_bytes(report)
    text_payload = mutation_report_to_text(report)
    if args.json_out:
        write_bytes(args.json_out, json_payload)
    if args.text_out:
        write_bytes(args.text_out, text_payload)
    if not args.quiet:
        sys.stdout.write(text_payload.decode("utf-8"))
    return EXIT_GATE_FAILED if any_not_as_specified(report) else EXIT_OK
