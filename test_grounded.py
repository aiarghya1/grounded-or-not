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

    def assert_verdicts(self, cases):
        for policy, answer, expected in cases:
            with self.subTest(policy=policy, answer=answer):
                self.assertEqual([r["verdict"] for r in check(policy, answer)], expected)

    def test_conditions_inside_a_sentence_are_not_dropped(self):
        for policy in [
            "For Premium members, shipping is free and returns are free.",
            "Once you join Premium, shipping is free and returns are free.",
            "Until December 31, shipping is free and returns are free.",
            "Shipping is free and returns are free for members.",
            "Shipping is free and returns are free on orders over $50.",
        ]:
            self.assert_verdicts([
                (policy, "Shipping is free.", ["unsupported"]),
                (policy, "Returns are free.", ["unsupported"]),
                (policy, policy, ["supported"]),
            ])

    def test_conditions_on_other_lines_are_not_dropped(self):
        for policy in [
            "Premium members only\nShipping is free.",
            "Premium members only.\nShipping is free.",
            "# Premium members only\n## Shipping\nShipping is free.",
            "Premium members only\nShipping:\nShipping is free.",
            "1. Premium members\nShipping is free.",
            "**Premium members**\n- Shipping is free.",
            "Shipping is free.\nThis applies only to Premium members.",
            "Shipping is free. International orders are excluded.",
            "Shipping is free; members only.",
            "Shipping is free. Returns are free. These apply only to members.",
            "Shipping is free\nfor Premium members.",
            "Shipping is free.\n(Premium members only)",
            "Shipping is free. You must be a Premium member.",
            "Shipping is free. Some restrictions apply.",
            "Shipping is free. The offer ends December 31.",
            "Members can get support and shipping is free.",
        ]:
            self.assert_verdicts([(policy, "Shipping is free.", ["unsupported"])])

    def test_left_out_condition_is_quoted(self):
        result = check("Premium members only\nShipping is free.", "Shipping is free.")[0]
        self.assertEqual(result["evidence"], ["Premium members only", "Shipping is free."])

    def test_repeating_the_condition_is_supported(self):
        for policy in [
            "Premium members only\nShipping is free.",
            "Shipping is free. This applies only to Premium members.",
        ]:
            self.assert_verdicts([(policy, policy, ["supported", "supported"])])

    def test_limits_do_not_spread_to_unrelated_claims(self):
        self.assert_verdicts([
            ("Shipping policy:\nShipping costs $5.", "Shipping costs $5.", ["supported"]),
            ("# Members\nShipping is free.\n# Returns\nReturns are free.",
             "Returns are free.", ["supported"]),
            ("Returns are free. Shipping is free. This applies only to members.",
             "Returns are free.", ["supported"]),
        ])

    def test_price_tiers_under_headings(self):
        policy = "Domestic:\nShipping costs $5.\nInternational:\nShipping costs $20."
        self.assert_verdicts([
            (policy, "Shipping costs $5.", ["unsupported"]),
            (policy, "International:\nShipping costs $20.", ["supported", "supported"]),
            (policy, "International:\nShipping costs $5.", ["supported", "contradicted"]),
        ])

    def test_different_numbers(self):
        self.assert_verdicts([
            (POLICY, "You can return unopened items within 90 days.", ["contradicted"]),
            (POLICY, "Refunds take 10 business days.", ["contradicted"]),
            (POLICY, "Refunds take 3 to 7 business days.", ["contradicted"]),
            (POLICY, "Return shipping costs $1,000.", ["contradicted"]),
            (POLICY, "You can return items within 90 days.", ["unsupported"]),
            (POLICY, "You can return unopened items within 30 weeks.", ["unsupported"]),
            ("Setup costs $1,000.", "Setup costs $1000.", ["supported"]),
            ("Refunds take 1 day.", "Refunds take 2 days.", ["contradicted"]),
        ])

    def test_partial_statements_do_not_contradict(self):
        self.assert_verdicts([
            ("Some items are returnable.", "Some items are not returnable.", ["unsupported"]),
            ("Some items ship in 3 days.", "Some items ship in 5 days.", ["unsupported"]),
        ])

    def test_bullets_and_bold(self):
        for answer in [
            "- Return shipping costs $5.",
            "* Return shipping costs $5.",
            "• Return shipping costs $5.",
            "1. Return shipping costs $5.",
            "**Return shipping costs $5.**",
            "**Return shipping** costs $5.",
        ]:
            self.assert_verdicts([(POLICY, answer, ["supported"])])
        self.assert_verdicts([("- Shipping is free.", "Shipping is free.", ["supported"])])

    def test_statements_phrased_as_questions_are_checked(self):
        self.assert_verdicts([
            (POLICY, "Did you know we accept exchanges?", ["contradicted"]),
            (POLICY, "Did you know that return shipping costs $5?", ["supported"]),
            (POLICY, "We accept exchanges, right?", ["contradicted"]),
            (POLICY, "Anything else I can help with?", []),
            (POLICY, "Do you know when you bought it?", []),
            # A question in the policy is never evidence.
            ("Did you know shipping is free?", "Shipping is free.", ["unsupported"]),
        ])

    def test_required_entry_with_several_claims(self):
        entry = "Return shipping costs $5. We do not accept exchanges."
        self.assertEqual(missing_required([entry], entry), [])
        self.assertEqual(missing_required([entry], "Return shipping costs $5."), [entry])
        self.assertEqual(missing_required([""], entry), [""])
        self.assertEqual(missing_required(["Shipping is free."], "- Shipping is free."), [])

    def test_required_condition_must_be_stated(self):
        entry = "Shipping is free. This applies only to members."
        self.assertEqual(missing_required([entry], "Shipping is free."), [entry])

    def test_every_later_condition_must_be_stated(self):
        policy = "Shipping is free.\n- Members only.\n- Not available in Alaska."
        self.assert_verdicts([
            (policy, "Shipping is free. Members only.", ["unsupported", "unsupported"]),
            (policy, policy, ["supported"] * 3),
        ])

    def test_question_in_the_policy_limits_its_answer(self):
        self.assert_verdicts([
            ("What do Premium members get?\nShipping is free.", "Shipping is free.", ["unsupported"]),
            ("How much is shipping?\nShipping costs $5.", "Shipping costs $5.", ["supported"]),
        ])
