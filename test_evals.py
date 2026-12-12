import unittest

from evals.conditions import FRESH, KNOWN, wrongly_approved
from evals.run import HERE, load, overall, summarise
from rules import check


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

    def test_condition_cases_include_answers_that_are_fine(self):
        cases = load(HERE / "conditions.jsonl", "all")
        fine = [c for c in cases if c["expected"] == "supported"]
        self.assertEqual((len(cases), len(fine)), (80, 25))

    def test_rules_approve_no_wrong_answer_in_the_set(self):
        for case in load(HERE / "cases.jsonl", "all"):
            if case["expected"] != "supported":
                with self.subTest(case=case["id"]):
                    got = overall(check(case["policy_text"], case["answer"]))
                    self.assertNotIn(got, ("supported", "no_claim"))

    def test_dropped_conditions(self):
        self.assertEqual(wrongly_approved(KNOWN)[0], [])
        # A measured weakness, not a target. This stops it from getting worse.
        self.assertLessEqual(len(wrongly_approved(FRESH)[0]), 68)


if __name__ == "__main__":
    unittest.main()
