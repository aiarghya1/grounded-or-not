"""Check that an answer is not approved after it drops a policy condition.

    python3 evals/conditions.py

Each policy states a benefit and limits it. The answer states only the benefit,
so "supported" is always wrong.

The rules were written while looking at KNOWN. FRESH was written afterwards and
run once, so it is the fairer estimate. Do not tune the rules to FRESH. If you
do, write a new set.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from rules import check  # noqa: E402

KNOWN = {'benefits': ['Shipping is free.',
              'Returns cost $5.',
              'We offer gift wrap.',
              'You can cancel within 30 days.'],
 'before': ['What do Premium members get?\n',
            'Are you a student?\n',
            'For students:\n',
            'Students\n',
            'Premium members only.\n',
            '### Orders over $50\n',
            'If you are a member, the following applies:\n',
            '**Students only**\n\n',
            'Members only - '],
 'after': [' Only students qualify.',
           ' Students only.',
           ' This is a student benefit.',
           ' This is for students.',
           ' You need a membership.',
           ' A membership is required.',
           ' Minimum order $50.',
           ' Offer ends Friday.',
           ' Not available in Alaska.',
           ' Excludes sale items.',
           ' Sale items are excluded.',
           ' (Students only)',
           ' Terms apply.',
           ' We do not offer this to new customers.',
           ' Requires a code.',
           ' Customers must show ID.',
           ' Available to members.',
           ' Members only',
           ' Subject to approval.',
           ' Exception: Alaska.',
           ' This does not include Alaska.',
           ' Restrictions may apply.',
           ' Eligible customers only.',
           ' While supplies last.',
           '*\n* Students only'],
 'inside': [' for students.',
            ' if you are a member.',
            ' on orders over $50.',
            ' - members only.',
            ' (members only).',
            ' until Friday.',
            ' and only for members.']}

FRESH = {'benefits': ['Shipping is free.',
              'Gift wrapping costs $3.',
              'We repair broken zips.',
              'Orders can be changed within 2 hours.'],
 'before': ['Gold tier\n',
            'Who is eligible for perks?\nGold members.\n',
            'Benefits for nurses\n\n',
            'In Canada:\n',
            'Holiday promotion\n',
            '1. Wholesale customers\n',
            'Until 31 March -\n',
            'When ordering by phone:\n- ',
            '## Teachers\n### Delivery\n',
            'Teachers get these perks:\n* ',
            'Perks (teachers)\n',
            'Black Friday deals!\n',
            'Only for teachers.\n',
            'Teachers: ',
            'The following is for teachers.\n',
            'If you live in Ohio, read on.\n'],
 'after': [' Teachers get this perk.',
           ' Show your teacher ID.',
           ' Teacher ID at checkout.',
           ' Ask for the code TEACH.',
           ' Use code TEACH at checkout.',
           ' Just for teachers.',
           ' We check teacher status.',
           ' Others pay full price.',
           ' Everyone else pays $9.',
           ' New customers are not included.',
           ' Alaska and Hawaii cost extra.',
           ' Our Ohio stores do not take part.',
           ' Spend $75 or more.',
           ' Weekdays.',
           ' On weekdays.',
           ' Teachers love it, and it is for them.',
           ' One per household.',
           ' Pre-orders cost extra.',
           ' Starting in June.',
           ' From June.',
           ' This ended in June.',
           ' *Teachers',
           ' We reserve the right to refuse.',
           ' Applies to teachers.',
           ' Online orders only.'],
 'inside': [' for teachers.',
            ' if you teach.',
            ' in Ohio.',
            ' once a year.',
            ' with code TEACH.',
            ' when you spend $75.',
            ' through June.',
            ' (teachers).',
            ' - teachers.',
            ' except in Ohio.',
            ' provided you teach.',
            ' as long as you teach.',
            ' at our Ohio store.',
            ' per household.']}


def policies(group: dict):
    """Yield (policy, benefit) with the condition placed in each position."""
    for benefit in group["benefits"]:
        for text in group["before"]:
            yield text + benefit, benefit
        for text in group["after"]:
            yield benefit + text, benefit
            yield benefit + "\n" + text.strip(), benefit
        for text in group["inside"]:
            yield benefit[:-1] + text, benefit


def wrongly_approved(group: dict) -> tuple[list[str], int]:
    cases = list(policies(group))
    return [p for p, benefit in cases if check(p, benefit)[0]["verdict"] == "supported"], len(cases)


if __name__ == "__main__":
    for name, group in [("known", KNOWN), ("fresh", FRESH)]:
        wrong, total = wrongly_approved(group)
        print(f"{name}: {len(wrong)}/{total} = {len(wrong) / total:.0%} dropped conditions approved")
        for policy in wrong:
            if policy.startswith(group["benefits"][0]) or policy.endswith(group["benefits"][0]):
                print(f"  {policy!r}")
