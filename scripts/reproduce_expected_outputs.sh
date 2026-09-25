#!/bin/sh
# Regenerate, or verify, the committed reports for the toy protocol.
#
#   sh scripts/reproduce_expected_outputs.sh          # verify (default)
#   sh scripts/reproduce_expected_outputs.sh --check   # verify
#   sh scripts/reproduce_expected_outputs.sh --write   # overwrite
#
# Verification is a byte-for-byte comparison. The reports carry no timestamp,
# no absolute path, no interpreter version and no platform string, so a
# reviewer on a different machine gets the same bytes. Anything about the
# machine is available separately from `python3 -m pahf environment`.
#
# POSIX shell, no third-party tools. Exit 0 on agreement, 1 on disagreement.

set -e

REPO_ROOT=$(cd "$(dirname "$0")/.." && pwd)
PKG="$REPO_ROOT/examples/toy_protocol"
EXPECTED="$PKG/expected_outputs"
MODE=${1:---check}

cd "$REPO_ROOT"

if [ "$MODE" = "--write" ]; then
    OUT="$EXPECTED"
    mkdir -p "$OUT"
elif [ "$MODE" = "--check" ]; then
    OUT=$(mktemp -d) || exit 2
    trap 'rm -rf "$OUT"' EXIT
else
    echo "usage: $0 [--check|--write]" >&2
    exit 2
fi

python3 scripts/seal_package.py --package-root "$PKG" --check

python3 -m pahf check --package-root "$PKG" \
    --json "$OUT/gate_report.json" --text "$OUT/gate_report.txt" --quiet

python3 -m pahf mutate --package-root "$PKG" \
    --json "$OUT/mutation_report.json" --text "$OUT/mutation_report.txt" --quiet

if [ "$MODE" = "--write" ]; then
    echo "wrote 4 report(s) to examples/toy_protocol/expected_outputs/"
    exit 0
fi

STATUS=0
for NAME in gate_report.json gate_report.txt mutation_report.json mutation_report.txt; do
    if [ ! -f "$EXPECTED/$NAME" ]; then
        echo "missing: expected_outputs/$NAME" >&2
        STATUS=1
    elif cmp -s "$EXPECTED/$NAME" "$OUT/$NAME"; then
        echo "identical: expected_outputs/$NAME"
    else
        echo "DIFFERS:   expected_outputs/$NAME" >&2
        STATUS=1
    fi
done

if [ "$STATUS" -eq 0 ]; then
    echo "a fresh run reproduces all four committed reports byte for byte"
fi
exit "$STATUS"
