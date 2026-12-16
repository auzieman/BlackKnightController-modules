import json
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import repair_review


class RepairReviewTest(unittest.TestCase):
    def test_optional_route_is_a_control_line(self):
        args = SimpleNamespace(relay="http://127.0.0.1:18180", model="r730-agent",
                               relay_route="qwen4")
        response = BytesIO(b"data: [DONE]\n")
        response.headers = {}
        with patch.object(repair_review, "urlopen", return_value=response) as open_request:
            repair_review.completion(args, "Retain the evidence.", 128)
        request = open_request.call_args.args[0]
        payload = json.loads(request.data)
        self.assertEqual(payload["messages"][-1]["content"],
                         "::route=qwen4 mode=triage\nRetain the evidence.")
        self.assertEqual(payload["model"], "r730-agent")

    def test_unquoted_claim_and_patch_field_are_rejected(self):
        part = dict(title="Diagnosis", quote="invented error", observation="Compiler failed",
                    hypothesis=None, check="Capture argv", next=None)
        with self.assertRaisesRegex(ValueError, "Quote does not match"):
            repair_review.parse_part(json.dumps(part), {"compiler error"})
        part.update(quote="compiler error", patch="--- a/debian/rules")
        with self.assertRaisesRegex(ValueError, "Invalid triage fields"):
            repair_review.parse_part(json.dumps(part), {"compiler error"})

    def test_cutoff_preserves_finished_parts_and_resume_is_idempotent(self):
        diagnosis = json.dumps(dict(title="Diagnosis", quote="compiler error", observation="Compiler failed",
                                    hypothesis=None, check="Capture argv", next="Verify"))
        repair = json.dumps(dict(title="Verify", quote="compiler error", observation="Compiler rejected an argument",
                                 hypothesis="Joined argument", check="Inspect argv", next=None))
        with TemporaryDirectory() as directory:
            root = Path(directory)
            case = root / "icmake.txt"
            case.write_text("compiler error")
            args = SimpleNamespace(out=root, model="qwen4", relay="http://127.0.0.1:18180",
                                   budget=640, first_budget=None, max_parts=4, relay_route=None)
            with patch.object(repair_review, "completion",
                              side_effect=[("stop", diagnosis, "44"),
                                           ("length", "partial repair", "52"),
                                           ("length", "shorter partial repair", "52")]):
                with self.assertRaisesRegex(ValueError, "capped"):
                    repair_review.review(args, "rules", case)
            self.assertTrue((root / "icmake" / "01.json").is_file())
            self.assertFalse((root / "icmake" / "02.json").exists())

            with patch.object(repair_review, "completion", return_value=("stop", repair, "52")) as request:
                repair_review.review(args, "rules", case)
                repair_review.review(args, "rules", case)
            request.assert_called_once()
            self.assertIn("Current part: Verify", request.call_args.args[1])
            report = (root / "icmake.md").read_text()
            self.assertIn("Status: Complete", report)
            self.assertEqual(report.count("## Diagnosis"), 1)
            self.assertEqual(report.count("## Verify"), 1)
            self.assertNotIn("partial repair", report)
            with self.assertRaisesRegex(ValueError, "inputs changed"):
                repair_review.review(args, "updated rules", case)


if __name__ == "__main__":
    unittest.main()
