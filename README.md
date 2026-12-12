# Grounded or not

A small offline checker for short English support policies. It breaks an answer into claims and quotes the policy text that supports or contradicts each one. It uses only the Python 3.9+ standard library.

## Try it

Run all five examples from [examples.py](examples.py) with one command.

```sh
python3 grounded.py
```

Here's the mixed case from the demo.

```text
Mixed
  [supported] Return shipping costs $5
    Policy: Return shipping costs $5.
  [unsupported] we offer free pickup.
```

The policy sets a price. It says nothing about pickup. A single verdict for the whole answer would hide that distinction.

Pass two strings or two UTF-8 files to get JSON. In Python, `grounded.check(reference, answer)` returns the same list of dictionaries.

```sh
python3 grounded.py 'We do not accept exchanges.' 'We accept exchanges.'
python3 grounded.py --files policy.txt answer.txt
```

## How to read a verdict

| Verdict | What the checker found |
| --- | --- |
| `supported` | A whole policy claim matches after normalization, and the answer repeats any condition attached to it. |
| `contradicted` | An explicit negation reverses the claim, or the rest of the claim matches but a fixed price or a duration in the same unit differs. |
| `unsupported` | Neither rule matched, or the answer left out a condition. The claim may be true, unrelated, or phrased differently. |
| `conflicting` | The policy both supports and contradicts the claim. The result includes both excerpts. |

[grounded.py](grounded.py) splits on sentence endings, newlines and semicolons. It splits some clauses joined by “and” or “but” when both sides look independent and nothing in the sentence looks like a condition. Real questions are skipped, but an answer that says “Did you know we accept exchanges?” is checked as a statement. An empty answer returns an empty list.

Matching ignores case, extra whitespace, bullets, bold markers and final periods or exclamation marks. It also handles common contractions, prices like `$5.00` and time ranges like `3–5 days`. I kept the whole claim as the unit of comparison because dropping one word like “unopened” can change who qualifies for a return.

## Conditions

A limiting heading such as “Premium members only” applies to the lines below it. A follow-up such as “This applies only to members” applies to the sentence before it. If an answer repeats the benefit without the condition, the verdict is `unsupported` and the evidence quotes both.

```text
[unsupported] Shipping is free.
  Policy: Premium members only
  Policy: Shipping is free.
```

Headings made only of common topic words, such as “Shipping policy”, add no condition. Any other heading does. An unusual but harmless heading can therefore turn a correct answer into `unsupported`. I chose that over approving a benefit for the wrong customers.

## Checking omissions

A customer asking about shipping may have no reason to hear about exchanges. Pass only the individual policy claims that the answer needs to include.

```python
from grounded import missing_required

required = ["Return shipping costs $5.", "Refunds take 3 to 5 business days."]
print(missing_required(required, "Refunds take 3–5 business days."))
# ['Return shipping costs $5.']
```

An entry with several sentences counts as stated only when the answer includes all of them.

## Tests and limits

Run `python3 -m unittest -v` to check the examples, evidence quotes, omitted conditions, changed prices and durations, negation, formatting and conflicting policies.

The rules miss paraphrases. “We cover postage” gets `unsupported` against “Shipping is free.” They also miss opposites that don't use “not”, such as “We never accept returns.”

Conditions are found by wording, so an unusual one can slip through and produce a wrong `supported`. FAQ questions in a policy are ignored, so “What do Premium members get?” followed by “Shipping is free.” loses its condition.

Any different duration counts as a contradiction. “Within 14 days” contradicts a 30-day policy even though a 14-day return would be allowed.

Next I'd label a set of real answers and measure wrong `supported` verdicts separately, since a mistaken promise of free shipping matters more than a missed paraphrase.
