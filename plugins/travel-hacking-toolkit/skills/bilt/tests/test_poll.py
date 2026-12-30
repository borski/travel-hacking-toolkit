"""Run the flight polling example offline with one response per curl."""
import json
from pathlib import Path
import shutil
import subprocess
import unittest


@unittest.skipUnless(shutil.which("bash") and shutil.which("jq"), "requires bash and jq")
class FlightPolling(unittest.TestCase):
    def poll(self, batches):
        doc = (Path(__file__).resolve().parents[1] / "SKILL.md").read_text()
        step = doc.split("### Step 2: Poll for results", 1)[1].split("### Required parameters", 1)[0]
        example = step.split("```bash\n")[-1].split("```", 1)[0]
        # A read in a command substitution consumes one line of the shared stdin.
        script = 'curl() { IFS= read -r row && printf "%s\\n" "$row"; }\nsleep() { :; }\nID=test\n'
        return subprocess.run(
            ["bash", "-c", script + example + '\nstatus=$?\nprintf "%s\\n" "$RESP"\nexit "$status"'],
            input="".join(json.dumps({"data": batch}) + "\n" for batch in batches),
            text=True, capture_output=True, timeout=5,
        )

    def test_empty_final_batch_keeps_earlier_offers_and_latest_metadata(self):
        result = self.poll([
            {"remainingBatches": 2, "offers": [{"id": "first"}]},
            {"remainingBatches": 1, "offers": [{"id": "second"}]},
            {"remainingBatches": 0, "offers": [], "id": "done"},
        ])
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads(result.stdout.splitlines()[-1])["data"]
        self.assertEqual(data["id"], "done")
        self.assertEqual([offer["id"] for offer in data["offers"]], ["first", "second"])

    def test_timeout_does_not_publish_partial_offers(self):
        result = self.poll([{"remainingBatches": 1, "offers": [{"id": "partial"}]}] * 5)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout.strip(), "")
        self.assertIn("incomplete", result.stderr)

    def test_missing_batch_count_does_not_signal_completion(self):
        result = self.poll([{"offers": []}])
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout.strip(), "")
