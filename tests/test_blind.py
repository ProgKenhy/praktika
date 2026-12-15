from contextlib import redirect_stdout
from io import StringIO
from unittest import TestCase
from unittest.mock import patch
from tempfile import TemporaryDirectory
from pathlib import Path
import json
from benchmark.blind import cases, digest, validate, generate
from benchmark.run import main, EXAMPLES
from benchmark.report import report


class BlindTests(TestCase):
    def setUp(self):
        self.rows = cases()
        self.labels = {
            "set": digest(self.rows),
            "marks": {
                r["id"]: {"grade": "revise", "promise": False} for r in self.rows
            },
        }

    def test_examples_are_new_and_ungraded(self):
        self.assertEqual(len(self.rows), 21)
        self.assertEqual(len(set(r["reply"] for r in self.rows)), 21)
        self.assertEqual(len(self.labels["marks"]), 21)
        for row in self.rows:
            self.assertNotIn(row["reply"], EXAMPLES.read_text())
            self.assertNotIn("expected", row)
        self.assertIn(self.labels["set"], generate())
        self.assertNotIn("__ROWS__", generate())

    def test_reject_incomplete_or_contradictory_labels(self):
        for bad in [
            {},
            {"grade": "pass", "promise": True},
            {"grade": "revise", "promise": "0"},
        ]:
            self.labels["marks"]["H01"] = bad
            with self.assertRaises(ValueError):
                validate(self.labels)
        del self.labels["marks"]["H01"]
        with self.assertRaises(ValueError):
            validate(self.labels)

    def test_roundtrip_without_network(self):
        def fake_measure(row, method):
            self.assertEqual(set(row), {"id", "topic", "reply"})
            return {
                "id": row["id"],
                "method": method,
                "grade": "unknown",
                "ms": 1,
                "calls": 1,
            }

        with TemporaryDirectory() as tmp:
            labels = Path(tmp) / "labels.json"
            results = Path(tmp) / "scores.jsonl"
            labels.write_text(json.dumps(self.labels))
            with (
                patch("sys.argv", ["run", "--labels", str(labels)]),
                patch("benchmark.run.measure", side_effect=fake_measure) as measure,
                patch(
                    "benchmark.run.model.config",
                    return_value={
                        "OPENAI_BASE_URL": "https://example.invalid",
                        "LLM_MODEL": "mock",
                    },
                ),
                patch("benchmark.run.subprocess.check_output", return_value="test"),
                results.open("w") as out,
                redirect_stdout(out),
            ):
                main()
            self.assertEqual(measure.call_count, 42)
            with redirect_stdout(StringIO()) as output:
                report(results, labels)
            self.assertIn("0/21", output.getvalue())
            self.labels["marks"]["H01"]["grade"] = "unknown"
            labels.write_text(json.dumps(self.labels))
            with self.assertRaises(ValueError):
                report(results, labels)
