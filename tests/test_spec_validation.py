"""Specification validation.

The point of these cases is that the validator is strict where strictness
matters and silent nowhere. A gate whose boundary is a placeholder, a family
that does not exist, a tolerance of zero or a misspelled key are all
specification defects that must surface at load time rather than as a green
report.
"""

from __future__ import annotations

import json
import os
import tempfile
import unittest

from ._support import gate_spec
from pahf.errors import SpecError
from pahf.spec import (
    DEFAULT_EXCLUDE_DIRS,
    DEFAULT_EXCLUDE_SUFFIXES,
    FAMILIES,
    REQUIRED_PARAMS,
    default_spec_path,
    load,
    validate,
)

FROZEN_DIGEST = "0" * 64


def _base():
    return json.loads(json.dumps(gate_spec(3, FROZEN_DIGEST)))


class SpecStructureTests(unittest.TestCase):
    def test_the_fixture_specification_is_valid(self):
        loaded = validate(_base())
        self.assertEqual(len(loaded.gates), 6)
        self.assertEqual(
            sorted({gate.family for gate in loaded.gates}), sorted(FAMILIES)
        )

    def test_every_family_is_exercised_by_the_fixture(self):
        loaded = validate(_base())
        self.assertEqual(len(FAMILIES), 6)
        self.assertEqual({gate.family for gate in loaded.gates}, set(FAMILIES))

    def test_gate_lookup_by_id(self):
        loaded = validate(_base())
        self.assertEqual(loaded.gate("G3_wording").category, "format")
        with self.assertRaises(SpecError):
            loaded.gate("no_such_gate")

    def test_defaults_apply_when_exclude_is_absent(self):
        raw = _base()
        del raw["exclude"]
        loaded = validate(raw)
        self.assertEqual(loaded.exclude_dirs, DEFAULT_EXCLUDE_DIRS)
        self.assertEqual(loaded.exclude_suffixes, DEFAULT_EXCLUDE_SUFFIXES)
        self.assertEqual(loaded.exclude_paths, ())


class SpecRejectionTests(unittest.TestCase):
    def _expect_error(self, mutate, fragment=None):
        raw = _base()
        mutate(raw)
        with self.assertRaises(SpecError) as caught:
            validate(raw)
        if fragment:
            self.assertIn(fragment, str(caught.exception))

    def test_unknown_top_level_key(self):
        self._expect_error(
            lambda raw: raw.__setitem__("extra", 1), "unknown top-level key"
        )

    def test_unknown_gate_key(self):
        self._expect_error(
            lambda raw: raw["gates"][0].__setitem__("severity", "high"), "unknown key"
        )

    def test_unknown_exclude_key(self):
        self._expect_error(
            lambda raw: raw["exclude"].__setitem__("globs", ["*.tmp"]), "unknown key"
        )

    def test_duplicate_gate_id(self):
        self._expect_error(
            lambda raw: raw["gates"][1].__setitem__("gate_id", raw["gates"][0]["gate_id"]),
            "duplicate gate_id",
        )

    def test_unknown_category(self):
        self._expect_error(
            lambda raw: raw["gates"][0].__setitem__("category", "qualitative"),
            "category must be one of",
        )

    def test_unknown_family(self):
        self._expect_error(
            lambda raw: raw["gates"][0].__setitem__("family", "vibes"), "unknown family"
        )

    def test_empty_checks(self):
        self._expect_error(lambda raw: raw["gates"][0].__setitem__("checks", "  "))

    def test_placeholder_boundary(self):
        self._expect_error(
            lambda raw: raw["gates"][0].__setitem__("does_not_check", "N/A"),
            "does_not_check must state",
        )

    def test_non_string_boundary(self):
        self._expect_error(lambda raw: raw["gates"][0].__setitem__("does_not_check", None))

    def test_missing_required_parameter_for_every_family(self):
        for index, gate in enumerate(_base()["gates"]):
            family = gate["family"]
            for key in REQUIRED_PARAMS[family]:
                with self.subTest(family=family, param=key):
                    raw = _base()
                    del raw["gates"][index]["params"][key]
                    with self.assertRaises(SpecError) as caught:
                        validate(raw)
                    self.assertIn("requires parameter %s" % key, str(caught.exception))

    def test_frozen_prefix_lines_must_be_a_positive_integer(self):
        for bad in (0, -1, 1.5, True, "3"):
            with self.subTest(value=bad):
                self._expect_error(
                    lambda raw, bad=bad: raw["gates"][3]["params"].__setitem__(
                        "frozen_prefix_lines", bad
                    ),
                    "frozen_prefix_lines must be a positive integer",
                )

    def test_frozen_prefix_digest_must_be_sixty_four_characters(self):
        self._expect_error(
            lambda raw: raw["gates"][3]["params"].__setitem__("frozen_prefix_sha256", "abc"),
            "64-character digest",
        )

    def test_tolerance_must_be_greater_than_zero(self):
        for bad in (0, -1e-9, 0.0):
            with self.subTest(value=bad):
                self._expect_error(
                    lambda raw, bad=bad: raw["gates"][5]["params"].__setitem__(
                        "abs_tolerance", bad
                    ),
                    "abs_tolerance must be greater than zero",
                )

    def test_tolerance_must_be_a_number(self):
        self._expect_error(
            lambda raw: raw["gates"][5]["params"].__setitem__("abs_tolerance", "5e-5"),
            "abs_tolerance must be a number",
        )

    def test_boolean_is_not_accepted_as_a_number(self):
        self._expect_error(
            lambda raw: raw["gates"][5]["params"].__setitem__("abs_tolerance", True),
            "abs_tolerance must be a number",
        )

    def test_empty_gate_list(self):
        self._expect_error(lambda raw: raw.__setitem__("gates", []), "non-empty list")

    def test_required_paths_must_be_non_empty(self):
        self._expect_error(
            lambda raw: raw["gates"][0]["params"].__setitem__("required_paths", []),
            "required_paths must be a non-empty list",
        )

    def test_skip_requires_a_reason(self):
        self._expect_error(lambda raw: raw["gates"][0].__setitem__("skip", {}), "reason")

    def test_skip_reason_is_carried_through(self):
        raw = _base()
        raw["gates"][0]["skip"] = {"reason": "no input is shipped with this fixture"}
        loaded = validate(raw)
        self.assertEqual(
            loaded.gate("G1_manifest").skip_reason,
            "no input is shipped with this fixture",
        )


class SpecLoadingTests(unittest.TestCase):
    def test_missing_file(self):
        with tempfile.TemporaryDirectory() as scratch:
            with self.assertRaises(SpecError) as caught:
                load(default_spec_path(scratch))
            self.assertIn("not found", str(caught.exception))

    def test_malformed_json(self):
        with tempfile.TemporaryDirectory() as scratch:
            path = os.path.join(scratch, "spec.json")
            with open(path, "w", encoding="utf-8") as handle:
                handle.write("{not json")
            with self.assertRaises(SpecError) as caught:
                load(path)
            self.assertIn("not valid JSON", str(caught.exception))

    def test_default_spec_path_is_the_documented_location(self):
        self.assertEqual(
            default_spec_path("pkg"), os.path.join("pkg", "gates", "gate_spec.json")
        )


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
