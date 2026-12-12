import json
import unittest
from types import SimpleNamespace as NS

from judge import JudgeError, check

POLICY = "Premium members only\nShipping is free.\n\nReturn shipping costs $5."


class FakeClient:
    """Stands in for the API, so these tests need no key, network or package."""

    def __init__(self, *sentences, stop_reason="end_turn", text=None):
        body = {"sentences": [{"number": i, "claims": c} for i, c in enumerate(sentences, 1)]}
        self.reply = NS(
            stop_reason=stop_reason,
            content=[NS(type="thinking"), NS(type="text", text=json.dumps(body) if text is None else text)],
        )
        self.calls = []
        self.beta = NS(messages=NS(create=self.create))

    def create(self, **request):
        self.calls.append(request)
        return self.reply


def claim(text, verdict, *evidence):
    return {"claim": text, "verdict": verdict, "evidence": list(evidence)}


class JudgeTests(unittest.TestCase):
    def test_supported_claim_with_a_real_quote(self):
        answer = "It costs $5 to send back."
        result = check(POLICY, answer, FakeClient([claim(answer, "supported", "Return shipping costs $5.")]))
        self.assertEqual(result, [{
            "claim": answer, "verdict": "supported",
            "evidence": ["Return shipping costs $5."], "unmatched_numbers": [],
        }])

    def test_support_without_a_real_quote_is_rejected(self):
        for quotes in [[], ["Returns are free for everyone."], ["shipping"], [""]]:
            with self.subTest(quotes=quotes):
                client = FakeClient([claim("Returns are free.", "supported", *quotes)])
                result = check(POLICY, "Returns are free.", client)[0]
                self.assertEqual((result["verdict"], result["evidence"]), ("unsupported", []))

    def test_quote_may_span_lines(self):
        client = FakeClient([claim("Shipping is free.", "unsupported", "Premium members only Shipping is free.")])
        self.assertEqual(len(check(POLICY, "Shipping is free.", client)[0]["evidence"]), 1)

    def test_number_missing_from_the_evidence_is_reported(self):
        answer = "Return shipping costs $8."
        client = FakeClient([claim(answer, "supported", "Return shipping costs $5.")])
        self.assertEqual(check(POLICY, answer, client)[0]["unmatched_numbers"], ["8"])

    def test_reworded_claim_is_replaced_by_the_original_sentence(self):
        client = FakeClient([claim("Returns cost $5", "contradicted", "Return shipping costs $5.")])
        self.assertEqual(check(POLICY, "Returns cost $9.", client)[0]["claim"], "Returns cost $9.")

    def test_sentences_without_claims_stay_visible(self):
        result = check(POLICY, "Happy to help!", FakeClient([]))
        self.assertEqual([(r["claim"], r["verdict"]) for r in result], [("Happy to help!", "no_claim")])

    def test_unusable_replies_raise(self):
        for client in [
            FakeClient([], stop_reason="refusal"),
            FakeClient([], stop_reason="max_tokens"),
            FakeClient([], text="not json"),
            FakeClient([], text="{}"),
            FakeClient(),  # skipped the sentence
            FakeClient([], []),  # invented a sentence
        ]:
            with self.subTest(reply=client.reply), self.assertRaises(JudgeError):
                check(POLICY, "Shipping is free.", client)

    def test_empty_answer_makes_no_request(self):
        client = FakeClient()
        self.assertEqual(check(POLICY, " \n", client), [])
        self.assertEqual(client.calls, [])

    def test_whole_policy_is_sent(self):
        client = FakeClient([])
        check(POLICY, "Hello!", client)
        self.assertEqual(json.loads(client.calls[0]["messages"][0]["content"])["policy"], POLICY)


if __name__ == "__main__":
    unittest.main()
