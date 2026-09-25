"""Keep the published schema and the shipped validator in agreement.

``schema/gate_spec.schema.json`` exists for editors and external validators;
``pahf.spec`` performs the validation the package actually relies on, using the
standard library only. Two independent statements of the same structure drift
apart unless something compares them, and the failure mode is quiet: a family
or a parameter added to one and not the other.

This test compares the declarative content of the two -- family enumeration,
category enumeration, the accepted key sets at each level, the per-family
required parameters, and the placeholder pattern that rejects an undeclared
boundary. It does not re-implement a JSON Schema engine. If ``jsonschema``
happens to be installed, the shipped specifications are validated against the
document as well; it is never required.
"""

from __future__ import annotations

import json
import os
import re
import unittest

from ._support import REPO_ROOT, TOY_ROOT, toy_protocol_available
from pahf import spec as spec_module
from pahf.result import CATEGORIES

SCHEMA_PATH = os.path.join(REPO_ROOT, "schema", "gate_spec.schema.json")

TOP_LEVEL_KEYS = {"spec_version", "package_name", "exclude", "gates"}
GATE_KEYS = {"gate_id", "category", "family", "checks", "does_not_check", "params", "skip"}
EXCLUDE_KEYS = {"dirs", "suffixes", "paths"}


def _load_schema():
    with open(SCHEMA_PATH, "r", encoding="utf-8") as handle:
        return json.load(handle)


def _family_conditions(schema):
    """Return ``{family: required params}`` as declared by the schema."""
    out = {}
    for clause in schema["$defs"]["gate"]["allOf"]:
        family = clause["if"]["properties"]["family"]["const"]
        required = clause["then"]["properties"]["params"]["required"]
        out[family] = tuple(required)
    return out


class SchemaAgreementTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.schema = _load_schema()

    def test_schema_is_valid_json_and_names_this_test(self):
        self.assertIn("test_schema_agrees_with_validator.py", self.schema["description"])

    def test_family_enumeration_matches(self):
        self.assertEqual(
            tuple(self.schema["$defs"]["family"]["enum"]), spec_module.FAMILIES
        )

    def test_family_enumeration_has_six_entries_and_no_duplicates(self):
        enum = self.schema["$defs"]["family"]["enum"]
        self.assertEqual(len(enum), 6)
        self.assertEqual(len(set(enum)), 6)

    def test_category_enumeration_matches(self):
        declared = self.schema["$defs"]["gate"]["properties"]["category"]["enum"]
        self.assertEqual(tuple(declared), CATEGORIES)

    def test_top_level_key_sets_match(self):
        self.assertEqual(set(self.schema["properties"]), TOP_LEVEL_KEYS)
        self.assertFalse(self.schema["additionalProperties"])
        # The validator must reject a key the schema does not declare.
        raw = {"spec_version": "1", "package_name": "p", "gates": [], "surprise": 1}
        with self.assertRaises(spec_module.SpecError) as caught:
            spec_module.validate(raw)
        self.assertIn("unknown top-level key", str(caught.exception))

    def test_gate_key_sets_match(self):
        self.assertEqual(set(self.schema["$defs"]["gate"]["properties"]), GATE_KEYS)
        self.assertFalse(self.schema["$defs"]["gate"]["additionalProperties"])

    def test_exclude_key_sets_match(self):
        self.assertEqual(set(self.schema["properties"]["exclude"]["properties"]), EXCLUDE_KEYS)
        self.assertFalse(self.schema["properties"]["exclude"]["additionalProperties"])

    def test_required_top_level_keys_match(self):
        self.assertEqual(
            set(self.schema["required"]), {"spec_version", "package_name", "gates"}
        )

    def test_required_gate_keys_match(self):
        self.assertEqual(
            set(self.schema["$defs"]["gate"]["required"]),
            {"gate_id", "category", "family", "checks", "does_not_check"},
        )

    def test_per_family_required_parameters_match(self):
        declared = _family_conditions(self.schema)
        self.assertEqual(set(declared), set(spec_module.REQUIRED_PARAMS))
        for family, required in declared.items():
            with self.subTest(family=family):
                self.assertEqual(
                    set(required), set(spec_module.REQUIRED_PARAMS[family])
                )

    def test_every_family_has_a_conditional_clause(self):
        declared = _family_conditions(self.schema)
        for family in spec_module.FAMILIES:
            with self.subTest(family=family):
                self.assertIn(family, declared)

    def test_placeholder_verdicts_agree_over_a_variant_grid(self):
        """The two documents must reject exactly the same boundary strings.

        Neither side's expected answer is hard-coded here. For each candidate
        the schema's verdict is the regular expression match and the
        validator's verdict is whether it raises, and the two are required to
        agree. That is the only way this test can notice that one document was
        edited and the other was not.
        """
        pattern = self.schema["$defs"]["gate"]["properties"]["does_not_check"]["not"]["pattern"]
        compiled = re.compile(pattern)

        candidates = []
        for placeholder in sorted(spec_module._EMPTY_BOUNDARIES):
            for variant in (
                placeholder,
                placeholder.upper(),
                placeholder.title(),
                placeholder + ".",
                placeholder + "..",
                " %s " % placeholder,
                "  %s. " % placeholder,
            ):
                candidates.append(variant)
        candidates.extend(
            [
                "   ",
                "...",
                "---",
                "n / a",
                "nonetheless the appended text is unchecked",
                "It does not read files outside the declared scan list.",
                "None of the appended lines is checked, only the frozen prefix.",
                "Unknown chunks are listed under not_compared and are outside the verdict.",
            ]
        )

        for candidate in candidates:
            schema_rejects = compiled.search(candidate) is not None
            try:
                spec_module.validate(self._one_gate_spec(candidate))
                validator_rejects = False
            except spec_module.SpecError:
                validator_rejects = True
            with self.subTest(candidate=candidate):
                self.assertEqual(
                    schema_rejects,
                    validator_rejects,
                    "schema and validator disagree on %r: schema rejects=%s, "
                    "validator rejects=%s" % (candidate, schema_rejects, validator_rejects),
                )

    def test_the_grid_contains_both_verdicts(self):
        """Guard against the agreement test passing because nothing is rejected."""
        pattern = self.schema["$defs"]["gate"]["properties"]["does_not_check"]["not"]["pattern"]
        compiled = re.compile(pattern)
        self.assertIsNotNone(compiled.search("n/a"))
        self.assertIsNone(
            compiled.search("It does not read files outside the declared scan list.")
        )

    @staticmethod
    def _one_gate_spec(boundary):
        return {
            "spec_version": "1",
            "package_name": "p",
            "gates": [
                {
                    "gate_id": "G",
                    "category": "format",
                    "family": "wording banlist",
                    "checks": "something",
                    "does_not_check": boundary,
                    "params": {"banlist": "b.txt", "scan_paths": ["a.md"]},
                }
            ],
        }

    def test_shipped_specification_uses_no_undeclared_parameter(self):
        """Every param name in the toy spec is declared in the schema.

        This is the drift the two documents are most likely to develop: a
        parameter added to the implementation and to the fixture, but never
        written into the schema.
        """
        if not toy_protocol_available():
            self.skipTest("the toy protocol is not present in this checkout")
        with open(os.path.join(TOY_ROOT, "gates", "gate_spec.json"), "r", encoding="utf-8") as handle:
            toy = json.load(handle)
        allowed = {}
        for clause in self.schema["$defs"]["gate"]["allOf"]:
            family = clause["if"]["properties"]["family"]["const"]
            allowed[family] = set(clause["then"]["properties"]["params"]["properties"])
        for gate in toy["gates"]:
            with self.subTest(gate=gate["gate_id"]):
                undeclared = sorted(set(gate.get("params", {})) - allowed[gate["family"]])
                self.assertEqual(undeclared, [])

    def test_optional_jsonschema_validation_when_available(self):
        try:
            import jsonschema  # type: ignore
        except ImportError:
            self.skipTest("jsonschema is not installed; it is never required")
        if not toy_protocol_available():
            self.skipTest("the toy protocol is not present in this checkout")
        with open(os.path.join(TOY_ROOT, "gates", "gate_spec.json"), "r", encoding="utf-8") as handle:
            toy = json.load(handle)
        jsonschema.validate(instance=toy, schema=self.schema)


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
