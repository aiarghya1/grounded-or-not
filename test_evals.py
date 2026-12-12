import unittest

from evals.run import HERE, load, overall, summarise


class EvalTests(unittest.TestCase):
    def test_worst_claim_decides(self):
        for verdicts, expected in [
            (["supported", "contradicted", "unsupported"], "contradicted"),
            (["supported", "unsupported"], "unsupported"),
            (["no_claim", "supported"], "supported"),
            ([], "no_claim"),
        ]:
            self.assertEqual(overall([{"verdict": v} for v in verdicts]), expected)

    def test_skipping_a_wrong_answer_counts_as_approving_it(self):
        report = summarise([{"expected": "contradicted", "got": "no_claim", "kind": "opposite"}])
        self.assertIn("Wrong answers approved:  1/1", report)

    def test_cases_load_and_splits_share_no_policy(self):
        path = HERE / "cases.jsonl"
        dev, held_out = load(path, "dev"), load(path, "held_out")
        self.assertEqual(len(dev) + len(held_out), len(load(path, "all")))
        self.assertFalse({c["policy"] for c in dev} & {c["policy"] for c in held_out})


if __name__ == "__main__":
    unittest.main()
