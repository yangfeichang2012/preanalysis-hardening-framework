"""Produce OS-neutral evidence for a GitHub Actions matrix run."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import platform
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
DEST = ROOT / "ci-evidence"


def run(args: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(args, cwd=ROOT, text=True, encoding="utf-8",
                          errors="replace", capture_output=True, check=False)


def main() -> int:
    DEST.mkdir(exist_ok=True)
    commands = {
        "unittest": [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-t", ".", "-v"],
        "seal": [sys.executable, "scripts/seal_package.py", "--package-root",
                 "examples/toy_protocol", "--check"],
        "reproduce": [sys.executable, "scripts/reproduce_expected_outputs.py"],
        "check": [sys.executable, "-m", "pahf", "check", "--package-root",
                  "examples/toy_protocol", "--json", str(DEST / "check.json"), "--quiet"],
        "mutate": [sys.executable, "-m", "pahf", "mutate", "--package-root",
                   "examples/toy_protocol", "--json", str(DEST / "mutation.json"), "--quiet"],
    }
    results = {}
    for label, args in commands.items():
        completed = run(args)
        (DEST / f"{label}.log").write_text(completed.stdout + completed.stderr,
                                              encoding="utf-8")
        results[label] = completed.returncode
    expected = ROOT / "examples/toy_protocol/expected_outputs"
    digests = {path.name: hashlib.sha256(path.read_bytes()).hexdigest()
               for path in sorted(expected.iterdir()) if path.is_file()}
    report = {"system": platform.system(), "python": platform.python_version(),
              "machine": platform.machine(), "commands": results,
              "expected_output_sha256": digests}
    (DEST / "summary.json").write_text(json.dumps(report, sort_keys=True, indent=2) + "\n",
                                         encoding="utf-8")
    print(json.dumps(report, sort_keys=True))
    return 0 if all(code == 0 for code in results.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
