"""Check all nine remote OS/Python combinations and expected-output digests."""
from __future__ import annotations

import argparse
import json
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("artifact_root", type=Path)
    args = parser.parse_args()
    reports = [json.loads(path.read_text(encoding="utf-8"))
               for path in sorted(args.artifact_root.rglob("summary.json"))]
    pairs = {(r["system"], ".".join(r["python"].split(".")[:2])) for r in reports}
    expected = {(os_name, version) for os_name in ("Linux", "Windows", "Darwin")
                for version in ("3.9", "3.12", "3.13")}
    assert len(reports) == 9 and pairs == expected, (len(reports), sorted(pairs))
    assert all(all(code == 0 for code in r["commands"].values()) for r in reports)
    assert len({json.dumps(r["expected_output_sha256"], sort_keys=True)
                for r in reports}) == 1, "expected outputs differ across systems"
    print("PASS: nine remote OS/Python combinations; all commands and expected-output digests agree")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
