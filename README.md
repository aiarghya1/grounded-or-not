# Grounded or not

Checks a support answer against a company policy. It breaks the answer into claims and quotes the policy text that supports or contradicts each one.

There are two checkers. The default uses word rules, runs offline and needs only Python 3.9+. The other asks a Claude model to compare meaning, so it can handle rewording. It needs an API account and sends both texts to Anthropic.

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

Try the [web demo](https://aiarghya1.github.io/grounded-or-not/), or run `python3 -m http.server` in this folder and open `http://localhost:8000`. [index.html](index.html) compares the rules with recorded Claude verdicts. It also runs [rules.py](rules.py) on your own text in the browser.

Pass two strings or two UTF-8 files to get JSON. In Python, `grounded.check(reference, answer)` returns the same list of dictionaries.

```sh
python3 grounded.py 'We do not accept exchanges.' 'We accept exchanges.'
python3 grounded.py --files policy.txt answer.txt
```

## Check by meaning

```sh
python3 -m pip install -r requirements-model.txt
ant auth login   # or set ANTHROPIC_API_KEY
python3 grounded.py --model --files policy.txt answer.txt
```

In Python, call `judge.check(reference, answer)`. [judge.py](judge.py) sends the whole policy, so headings, exceptions and FAQ questions count. Code then checks the reply:

- Every sentence must be judged. Sentences that claim nothing appear as `no_claim`.
- A quote that isn't in the policy is dropped. A verdict left with no quote becomes `unsupported`.
- Numbers in the claim that aren't in the quotes are listed in `unmatched_numbers`. “Your $35 order” can be fine, so this doesn't change the verdict.
- A refused, cut-off or malformed reply raises an error. It never counts as approval.

If a safety filter declines a request, the API retries it on another Claude model. Remove `fallbacks` and `betas` in `judge.py` to turn that off.

## Measured results

[evals/cases.jsonl](evals/cases.jsonl) has 68 labelled answers for eight invented policies. Four policies are marked `held_out`: leave them alone while changing the prompt, then use them for the final number.

| All 68 answers | Offline rules | Model |
| --- | --- | --- |
| Wrong answers approved | 0 of 42 | not yet run |
| Right answers flagged | 23 of 26 | not yet run |
| Exact verdict | 19 of 68 | not yet run |

The rules approve nothing wrong here mainly because they approve almost nothing. They do worse on a harder test: [evals/conditions.py](evals/conditions.py) repeats a benefit but drops the condition the policy attaches to it.

| Dropped conditions approved by the rules | Result |
| --- | --- |
| Phrasings seen while writing the rules | 0 of 264 |
| New phrasings, written afterwards | **68 of 320 (21%)** |

Use the second number. The misses are sentences such as “Others pay full price”, which limit an offer only through their meaning. **Don't let the offline rules approve answers without a person checking.**

Claude wrote both the cases and their labels, and no person has reviewed them yet. Treat these as a regression check, not a forecast for real customers.

```sh
python3 evals/run.py                                     # offline rules
python3 evals/conditions.py                              # dropped conditions
python3 evals/run.py --model --split dev                 # while changing the prompt
python3 evals/run.py --model --cases evals/conditions.jsonl
python3 evals/run.py --model --split held_out --repeat 3 # final number
```

The model hasn't been run through the API yet. As an early check, separate Claude agents were given the instructions in `judge.py` without the labels. They judged the 33 `dev` answers and the 80 in [evals/conditions.jsonl](evals/conditions.jsonl).

| Same 113 answers | Agents | Offline rules |
| --- | --- | --- |
| Wrong answers approved | 0 of 74 | 10 of 74 |
| Right answers flagged | 1 of 39 | 30 of 39 |

This is weaker evidence than an API run. The agents judged answers in batches, and Claude wrote the examples as well as judging them. Afterwards, one ambiguous answer was reworded and one label was changed from `unsupported` to `contradicted`. The table shows the results from before those two edits.

Add `--ask-key` to type an API key for one run without storing it.

To use real answers, put a file in the same format in `evals/private/`, with its policies beside it, and pass `--cases evals/private/cases.jsonl`. Git ignores that folder. Remove personal details first, because `--model` sends the text to the API.

## How to read a verdict

The table describes the offline rules. The model uses the same four verdicts but judges by meaning.


| Verdict | What the checker found |
| --- | --- |
| `supported` | A whole policy claim matches after normalization, and the answer repeats any condition attached to it. |
| `contradicted` | An explicit negation reverses the claim, or the rest of the claim matches but a fixed price or a duration in the same unit differs. |
| `unsupported` | Neither rule matched, or the answer left out a condition. The claim may be true, unrelated, or phrased differently. |
| `conflicting` | The policy both supports and contradicts the claim. The result includes both excerpts. |

[rules.py](rules.py) splits on sentence endings, newlines and semicolons. It splits some clauses joined by “and” or “but” when both sides look independent and nothing in the sentence looks like a condition. Real questions are skipped, but an answer that says “Did you know we accept exchanges?” is checked as a statement. An empty answer returns an empty list.

Matching ignores case, extra whitespace, bullets, bold markers and final periods or exclamation marks. It also handles common contractions, prices like `$5.00` and time ranges like `3–5 days`. I kept the whole claim as the unit of comparison because dropping one word like “unopened” can change who qualifies for a return.

## Conditions

This is how the offline rules handle conditions. A limiting heading or question, such as “Premium members only” or “What do students get?”, applies to the lines below it. A sentence limits the one before it if it points back (“This applies to members”), uses a limiting word (“Terms apply”) or is a fragment (“Not in Alaska”). If an answer repeats the benefit without the condition, the verdict is `unsupported` and the evidence quotes both.

```text
[unsupported] Shipping is free.
  Policy: Premium members only
  Policy: Shipping is free.
```

Headings made only of common topic words, such as “Shipping policy”, add no condition. Any other heading does. A harmless heading or follow-up, such as “It takes 3 days”, can therefore turn a correct answer into `unsupported`. I chose that over approving a benefit for the wrong customers.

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

The tests need no key or network. Run `python3 -m unittest -v` to check the examples, evidence quotes, omitted conditions, changed prices and durations, negation, formatting and conflicting policies.

The model can still be wrong, so the quotes are there for a person to check. The remaining limits apply to the offline rules.

The rules miss paraphrases. “We cover postage” gets `unsupported` against “Shipping is free.” They also miss opposites that don't use “not”, such as “We never accept returns.”

Conditions are found by wording, so about one in five unfamiliar ones slips through and produces a wrong `supported`.

Any different duration counts as a contradiction. “Within 14 days” contradicts a 30-day policy even though a 14-day return would be allowed.

Next I'd add real answers labelled by a person. I'd watch wrong approvals most closely, since a mistaken promise of free shipping matters more than a missed paraphrase.
