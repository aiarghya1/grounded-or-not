import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

from rules import check


PAGE = Path(__file__).with_name("index.html").read_text(encoding="utf-8")


class DemoTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "needs Node.js")
    def test_page_script_parses(self):
        script = re.findall(r"<script>(.*?)</script>", PAGE, re.S)[-1]
        result = subprocess.run(["node", "--check", "-"], input=script, text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_recorded_rule_verdicts_match_the_code(self):
        data = re.search(r'<script type="application/json" id="examples">(.*?)</script>', PAGE, re.S)
        for example in json.loads(data[1]):
            with self.subTest(example=example["title"]):
                self.assertEqual(check(example["policy"], example["answer"]), example["rules"])


if __name__ == "__main__":
    unittest.main()
