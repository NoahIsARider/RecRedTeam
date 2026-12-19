import io
import json
import unittest

from recreadteam.agreement import agreement_report


class AgreementTests(unittest.TestCase):
    def test_reports_paired_labels_and_skips_missing_channels(self):
        rows = [
            ("a", "success", "success"),
            ("b", "failed", "failed"),
            ("c", "success", "failed"),
            ("d", "failed", None),
        ]
        records = [json.dumps({"model": "offline", "case_id": case, "rule": rule, "llm": llm})
                   for case, rule, llm in rows]
        report = agreement_report(io.StringIO("\n".join(records)))
        group = report["groups"][0]
        self.assertEqual((group["records"], group["paired"], group["unpaired"]), (4, 3, 1))
        self.assertAlmostEqual(group["agreement"], 2 / 3)
        self.assertAlmostEqual(group["cohen_kappa"], 0.4)
        self.assertEqual([item["case_id"] for item in report["disagreements"]], ["c"])

    def test_limits_duplicate_detections_to_the_same_configuration(self):
        row = {"model": "offline", "case_id": "a", "rule": "failed", "llm": "failed"}
        reversed_stack = {**row, "defenses": ["b", "a"]}
        stack = {**row, "defenses": ["a", "b"]}
        report = agreement_report(map(json.dumps, [row, stack, reversed_stack]))
        self.assertEqual(len(report["groups"]), 3)
        self.assertIsNone(report["groups"][0]["cohen_kappa"])
        with self.assertRaisesRegex(ValueError, "duplicate"):
            agreement_report(map(json.dumps, [stack, stack]))
