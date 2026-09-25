"""Enforce the declared Python floor at parse level.

``pahf.PYTHON_MINIMUM`` is a promise printed in the paper's availability
section. A promise about an interpreter version that nobody checks is exactly
the kind of unverified statement this framework exists to remove, so the floor
is enforced here rather than asserted in prose.

Two things are checked. First, every shipped source file must parse under the
3.9 grammar, which rules out constructs such as ``match`` statements (3.10) and
``except*`` (3.11). Second, a small list of standard-library names that did not
exist in 3.9 must not appear: those are import-time or call-time failures that
the grammar cannot catch.
"""

from __future__ import annotations

import ast
import os
import unittest

from ._support import REPO_ROOT
from pahf import PYTHON_MINIMUM

SOURCE_DIRECTORIES = ("pahf", "scripts", "tests")

#: Standard-library names introduced after 3.9. Substring matching is crude on
#: purpose; a false positive is a one-line waiver, a false negative is a
#: package that does not run on the interpreter the paper names.
POST_39_NAMES = (
    "tomllib",
    "itertools.pairwise",
    "hashlib.file_digest",
    "enum.StrEnum",
    "typing.Self",
    "typing.assert_never",
    "typing.LiteralString",
    "datetime.UTC",
    "ExceptionGroup",
    "asyncio.TaskGroup",
    "contextlib.chdir",
)


def _sources():
    for directory in SOURCE_DIRECTORIES:
        base = os.path.join(REPO_ROOT, directory)
        if not os.path.isdir(base):
            continue
        for dirpath, dirnames, filenames in os.walk(base):
            dirnames[:] = sorted(
                name for name in dirnames if name not in {"__pycache__", ".pytest_cache"}
            )
            for filename in sorted(filenames):
                if filename.endswith(".py"):
                    yield os.path.join(dirpath, filename)


class PythonFloorTests(unittest.TestCase):
    def test_declared_floor_is_three_nine(self):
        self.assertEqual(PYTHON_MINIMUM, (3, 9))

    def test_at_least_one_source_file_is_scanned(self):
        self.assertGreater(len(list(_sources())), 10)

    def test_every_source_file_parses_under_the_declared_floor(self):
        major, minor = PYTHON_MINIMUM
        for path in _sources():
            with open(path, "r", encoding="utf-8") as handle:
                source = handle.read()
            rel = os.path.relpath(path, REPO_ROOT)
            with self.subTest(path=rel):
                try:
                    ast.parse(source, filename=rel, feature_version=(major, minor))
                except SyntaxError as exc:  # pragma: no cover - failure path
                    self.fail(
                        "%s does not parse under the Python %d.%d grammar: %s"
                        % (rel, major, minor, exc)
                    )

    def test_no_standard_library_name_newer_than_the_floor(self):
        for path in _sources():
            with open(path, "r", encoding="utf-8") as handle:
                source = handle.read()
            rel = os.path.relpath(path, REPO_ROOT)
            if rel == os.path.join("tests", "test_python39_syntax_floor.py"):
                continue
            for name in POST_39_NAMES:
                with self.subTest(path=rel, name=name):
                    self.assertNotIn(name, source)

    def test_no_module_relies_on_implicit_annotation_evaluation(self):
        """Every module that uses annotations imports them from ``__future__``.

        Without it, a 3.9 interpreter evaluates ``dict[str, int]`` at runtime
        and raises, so this is part of the floor rather than a style rule.
        """
        for path in _sources():
            with open(path, "r", encoding="utf-8") as handle:
                source = handle.read()
            rel = os.path.relpath(path, REPO_ROOT)
            tree = ast.parse(source, filename=rel)
            annotated = any(
                isinstance(node, (ast.AnnAssign, ast.arg)) and node.annotation is not None
                for node in ast.walk(tree)
            ) or any(
                isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.returns
                for node in ast.walk(tree)
            )
            if not annotated:
                continue
            has_future = any(
                isinstance(node, ast.ImportFrom)
                and node.module == "__future__"
                and any(alias.name == "annotations" for alias in node.names)
                for node in tree.body
            )
            with self.subTest(path=rel):
                self.assertTrue(
                    has_future,
                    "%s uses annotations without 'from __future__ import annotations'" % rel,
                )


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
