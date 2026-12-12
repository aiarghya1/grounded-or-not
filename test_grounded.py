import unittest

from examples import CASES, POLICY
from grounded import check, missing_required


class GroundingTests(unittest.TestCase):
    def test_examples(self):
        for title, answer, expected in CASES:
            with self.subTest(case=title):
                results = check(POLICY, answer)
                self.assertEqual([r["verdict"] for r in results], expected)

    def test_claim_order_and_verbatim_evidence(self):
        self.assertEqual(
            check(POLICY, "Refunds take 3–5 business days, but we offer store credit."),
            [
                {
                    "claim": "Refunds take 3–5 business days",
                    "verdict": "supported",
                    "evidence": ["Refunds take 3 to 5 business days."],
                },
                {
                    "claim": "we offer store credit.",
                    "verdict": "unsupported",
                    "evidence": [],
                },
            ],
        )

    def test_similar_wording_is_insufficient(self):
        for answer in [
            "You can return items within 30 days.",  # dropped 'unopened'
            "You can return unopened items within 60 days.",
            "Refunds take 3 to 5 days.",  # dropped 'business'
            "Return shipping costs $5 for all international orders.",
        ]:
            with self.subTest(answer=answer):
                self.assertEqual(check(POLICY, answer)[0]["verdict"], "unsupported")

    def test_negation_in_either_direction(self):
        yes, no = "We accept exchanges.", "We don’t accept exchanges."
        self.assertEqual(check(POLICY, no)[0]["verdict"], "supported")
        for reference, answer in [(yes, no), (no, yes)]:
            result = check(reference, answer)[0]
            self.assertEqual(result["verdict"], "contradicted")
            self.assertEqual(result["evidence"], [reference])

    def test_only_compare_prices_for_the_same_charge_and_currency(self):
        for price, expected in [
            ("Return shipping costs $5.00.", "supported"),
            ("Return shipping costs $5.50.", "contradicted"),
            ("Return shipping costs €8.", "unsupported"),
            ("Express shipping costs $8.", "unsupported"),
        ]:
            with self.subTest(price=price):
                self.assertEqual(check(POLICY, price)[0]["verdict"], expected)

    def test_keep_lists_and_shared_conditions_intact(self):
        for policy, answer in [
            ("Returns for shirts and shoes are free.", "Shoes are free."),
            ("If you subscribe, shipping is free and returns are free.", "Returns are free."),
        ]:
            self.assertEqual(check(policy, answer)[0]["verdict"], "unsupported")

    def test_conflicting_policy_quotes_both_sides(self):
        yes, no = "Shipping is free.", "Shipping is not free."
        for policy in [yes + " " + no, no + " " + yes]:
            result = check(policy, yes)[0]
            self.assertEqual(result["verdict"], "conflicting")
            self.assertCountEqual(result["evidence"], [yes, no])

    def test_no_claims_or_no_evidence(self):
        self.assertEqual(check(POLICY, ""), [])
        self.assertEqual(check(POLICY, "Can I return this?"), [])
        self.assertEqual(check("", "Shipping is free.")[0]["verdict"], "unsupported")

    def test_only_explicitly_required_facts_count_as_omissions(self):
        shipping = "Return shipping costs $5."
        refunds = "Refunds take 3 to 5 business days."
        answer = "Refunds take 3–5 business days."
        self.assertEqual(missing_required([shipping, refunds], answer), [shipping])
        self.assertEqual(missing_required([refunds], answer), [])
