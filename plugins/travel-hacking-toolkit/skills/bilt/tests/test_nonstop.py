"""Run the documented nonstop filter against synthetic Bilt offers."""
import json
from pathlib import Path
import shutil
import subprocess
import unittest


@unittest.skipUnless(shutil.which("jq"), "requires jq")
class NonstopFilter(unittest.TestCase):
    def test_every_slice_must_be_nonstop(self):
        doc = (Path(__file__).resolve().parents[1] / "SKILL.md").read_text()
        query = doc.split("# Filter to nonstop only", 1)[1].split("jq '", 1)[1].split("'", 1)[0]

        def offer(name, *legs):
            return {"owner": {"name": name}, "slices": [{"segments": leg} for leg in legs]}

        direct, via = [{}], [{}, {}]
        offers = [
            offer("one-way", direct), offer("round-trip", direct, direct),
            offer("outbound connection", via, direct), offer("return connection", direct, via),
            offer("intermediate stop", [{"stops": [{}]}]), offer("empty"), offer("missing leg", []),
        ]
        result = subprocess.run(["jq", query], input=json.dumps({"data": {"offers": offers}}),
                                text=True, capture_output=True, check=True)
        self.assertEqual([o["airline"] for o in json.loads(result.stdout)], ["one-way", "round-trip"])
