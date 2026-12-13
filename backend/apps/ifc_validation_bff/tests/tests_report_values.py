from dataclasses import replace
from html import unescape

from django.test import SimpleTestCase
from django.utils.html import strip_tags

from apps.ifc_validation_bff.datamodel.report import (
    AllowedValues, AttributeValue, EntityCount, EntityReference, Omitted, Outcome, OutcomeSeverity,
    UnrecognizedValue,
)
from apps.ifc_validation_bff.report.value_formatting import (
    coerce_to_text, interpret_rule_value, outer_whitespace, pretty_file_size, reports_instance_count, truncate,
)
from apps.ifc_validation_bff.templatetags.report_tags import rule_value


class GherkinValueTests(SimpleTestCase):
    def test_allowlisting_derives_a_pass_without_losing_original_severity(self):
        for severity in OutcomeSeverity:
            with self.subTest(severity=severity):
                outcome = Outcome(severity_in_db=severity, allowlisted=False)
                self.assertEqual(outcome.severity_after_whitelisting, severity)
                allowlisted = replace(outcome, allowlisted=True)
                self.assertEqual(allowlisted.severity_after_whitelisting, OutcomeSeverity.PASSED)
                self.assertEqual(allowlisted.severity_in_db, severity)
                self.assertEqual(replace(allowlisted, allowlisted=False).severity_after_whitelisting, severity)

    def test_primitives_are_not_cells(self):
        self.assertEqual(interpret_rule_value("a relationship"), "a relationship")
        self.assertEqual(interpret_rule_value({"value": 0}), AttributeValue(0))
        self.assertEqual(interpret_rule_value({"value": False}), AttributeValue(False))

    def test_ifc_concepts_have_named_fields(self):
        self.assertEqual(interpret_rule_value({"oneOf": ["IfcWall"], "context": "must be"}), AllowedValues(("IfcWall",), "must be"))
        self.assertEqual(interpret_rule_value({"entity": "IfcBeam(#22)"}), EntityReference("IfcBeam"))

    def test_empty_sequences_are_preserved_and_other_empty_values_are_omitted(self):
        for value in ((), []):
            self.assertIsInstance(interpret_rule_value(value), UnrecognizedValue)
            self.assertEqual(coerce_to_text(value), '[]')
        for value in ({}, None, "", 0, False):
            self.assertIsNone(interpret_rule_value(value))
            self.assertEqual(coerce_to_text(value), '')

    def test_formatting_matches_v1(self):
        self.assertEqual(coerce_to_text({"schema_identifier": "IFC4X3"}), '{"schema_identifier":"IFC4X3"}')
        self.assertEqual(pretty_file_size(1172), "1.14 kB")
        self.assertEqual(outer_whitespace("  name "), "□□name□")
        self.assertEqual(truncate("x" * 65), "x" * 61 + "...")


class OutcomeSizeTests(SimpleTestCase):
    """Values that were shortened when stored, and complete values from before that limit."""

    absent = "There must be less than 1 instance(s) of .IfcFaceOuterBound. ^excluding subtypes^"

    def shown(self, value, **options):
        return " ".join(unescape(strip_tags(rule_value(interpret_rule_value(value, **options)))).split())

    def test_entity_with_count_is_shown_with_the_number_of_times(self):
        value = interpret_rule_value({"entity": "IfcFace", "count": 1234})
        self.assertEqual(value, EntityCount("IfcFace", 1234))
        self.assertEqual(self.shown({"entity": "IfcFace", "count": 1234}), "IfcFace (1,234 times)")
        self.assertEqual(self.shown({"entity": "IfcFace", "count": 1}), "IfcFace (1 time)")
        self.assertEqual(self.shown({"entity": "IfcFace", "count": 0}), "IfcFace (0 times)")
        self.assertIn("/lexical/IfcFace.htm", rule_value(value))
        # an entity without a count is still the plain reference
        self.assertEqual(interpret_rule_value({"entity": "IfcBeam(#22)"}), EntityReference("IfcBeam"))

    def test_a_list_cut_when_stored_says_how_many_are_missing(self):
        stored = {"value": [f"item-{i}" for i in range(50)], "total": 1234}
        value = interpret_rule_value(stored)
        self.assertEqual(value.omitted, Omitted(1184, stored=False))
        text = self.shown(stored)
        self.assertIn('"item-49"]', text)
        self.assertTrue(text.endswith("… and 1,184 more (full list not stored)"), text)
        choices = {"oneOf": [f"Ifc{i}" for i in range(50)], "total": 65, "context": "must be"}
        self.assertEqual(interpret_rule_value(choices),
                         AllowedValues(tuple(f"Ifc{i}" for i in range(50)), "must be", Omitted(15, stored=False)))
        self.assertTrue(self.shown(choices).endswith("Ifc49 … and 15 more (full list not stored)"))
        # within the limit nothing is added
        self.assertEqual(interpret_rule_value({"oneOf": ["IfcWall"], "context": "must be"}), AllowedValues(("IfcWall",), "must be"))

    def test_old_instance_lists_of_absence_checks_are_counted_per_type(self):
        self.assertTrue(reports_instance_count(self.absent))
        self.assertTrue(reports_instance_count("There must be exactly 1 instance(s) of .IfcProject. ^including subtypes^"))
        self.assertFalse(reports_instance_count("There must be exactly 1 instance(s) of .IfcProject."))
        self.assertFalse(reports_instance_count({"value": 1}))
        stored = {"value": [f"IfcFaceOuterBound(#{i})" for i in range(30000)]}
        self.assertEqual(interpret_rule_value(stored, count_instances=True), EntityCount("IfcFaceOuterBound", 30000))
        self.assertEqual(self.shown(stored, count_instances=True), "IfcFaceOuterBound (30,000 times)")
        # several types, or anything that is not an instance, keeps the list
        for items in (["IfcWall(#1)", "IfcSlab(#2)", "IfcWall(#3)"], ["IfcWall(#1)", "something else"]):
            self.assertIsInstance(interpret_rule_value({"value": items}, count_instances=True), UnrecognizedValue)

    def test_an_instance_list_cut_when_stored_keeps_its_total_for_a_single_type(self):
        stored = {"value": [f"IfcFace(#{i})" for i in range(50)], "total": 5000}
        self.assertEqual(interpret_rule_value(stored, count_instances=True), EntityCount("IfcFace", 5000))
        mixed = {"value": [f"IfcFace(#{i})" for i in range(49)] + ["IfcWall(#99)"], "total": 5000}
        value = interpret_rule_value(mixed, count_instances=True)
        self.assertIsInstance(value, UnrecognizedValue)  # the counts per type are not known any more
        self.assertEqual(value.omitted, Omitted(4950, stored=False))

    def test_other_long_lists_show_the_first_items_and_the_number_left_out(self):
        stored = {"value": [f"IfcWall(#{i})" for i in range(60000)]}  # about 1 MB, complete in the database
        value = interpret_rule_value(stored)
        self.assertEqual(value.omitted, Omitted(59950, stored=True))
        self.assertLess(len(value.json), 1000)
        text = self.shown(stored)
        self.assertIn('"IfcWall(#49)"]', text)
        self.assertNotIn("IfcWall(#50)", text)
        self.assertTrue(text.endswith("… and 59,950 more"), text[-80:])
        self.assertLess(len(coerce_to_text(stored)), 1000)

    def test_long_text_is_shortened_in_the_view(self):
        text = "x" * 50000
        self.assertEqual(interpret_rule_value(text), "x" * 4000 + "… [shortened in this view: 50,000 characters]")
        self.assertEqual(coerce_to_text(text), "x" * 4000 + "… [shortened in this view: 50,000 characters]")
        # text that was shortened when stored is shown as stored
        stored = "y" * 4000 + "… [shortened when stored: 50,000 characters]"
        self.assertEqual(interpret_rule_value(stored), stored)
        self.assertEqual(coerce_to_text(stored), stored)
        self.assertEqual(interpret_rule_value({"value": text}), AttributeValue("x" * 4000 + "… [shortened in this view: 50,000 characters]"))
