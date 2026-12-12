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
| `supported` | A whole policy claim matches after normalization. |
| `contradicted` | An explicit negation reverses the claim, or the same charge has a different fixed price in the same currency. |
| `unsupported` | Neither rule matched. The claim may be true, unrelated, or phrased differently. |
| `conflicting` | The policy both supports and contradicts the claim. The result includes both excerpts. |

[grounded.py](grounded.py) splits on sentence endings, newlines and semicolons. It skips questions and splits some clauses joined by “and” or “but” when both sides look independent. An empty answer returns an empty list.

Matching ignores case, extra whitespace and final periods or exclamation marks. It also handles common contractions, prices like `$5.00` and time ranges like `3–5 days`. I kept the whole claim as the unit of comparison because dropping one word like “unopened” can change who qualifies for a return.

## Checking omissions

A customer asking about shipping may have no reason to hear about exchanges. Pass only the individual policy claims that the answer needs to include.

```python
from grounded import missing_required

required = ["Return shipping costs $5.", "Refunds take 3 to 5 business days."]
print(missing_required(required, "Refunds take 3–5 business days."))
# ['Return shipping costs $5.']
```

## Tests and limits

Run `python3 -m unittest -v` to check the examples, evidence quotes, omitted conditions, price changes, negation and conflicting policies.

The rules miss paraphrases. “We cover postage” gets `unsupported` against “Shipping is free.” They can also lose context. Under a heading like “Premium members only”, a separate line saying “Shipping is free” could incorrectly support a promise to everyone.

I'd change the splitter to carry headings and eligibility conditions into each claim. I'd test it with pairs of answers that differ only in who qualifies, since a mistaken promise of free shipping matters more than a missed paraphrase.
