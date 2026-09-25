"""Cross-platform, read-only verification of the four committed toy reports."""
import argparse
from pathlib import Path
import subprocess
import sys
import tempfile

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    repo = Path(__file__).resolve().parents[1]
    package = repo / 'examples' / 'toy_protocol'
    subprocess.run([sys.executable, str(repo/'scripts/seal_package.py'),
                    '--package-root', str(package), '--check'], cwd=repo, check=True)
    with tempfile.TemporaryDirectory(prefix='pahf-reproduce-') as folder:
        out = Path(folder)
        for command, stem in [('check','gate'), ('mutate','mutation')]:
            subprocess.run([sys.executable, '-m', 'pahf', command,
                            '--package-root', str(package), '--quiet',
                            '--json', str(out/(stem+'_report.json')),
                            '--text', str(out/(stem+'_report.txt'))], cwd=repo, check=True)
        for report in sorted(out.iterdir()):
            expected = package/'expected_outputs'/report.name
            if report.read_bytes() != expected.read_bytes():
                raise SystemExit('DIFFERS: '+report.name)
            print('IDENTICAL: '+report.name)
    return 0

if __name__ == '__main__':
    raise SystemExit(main())
