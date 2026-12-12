"""A conservative, sentence-based grounding check for short English policies."""

import argparse
import json
import re
from decimal import Decimal
from pathlib import Path


# A subject pronoun or a familiar predicate suggests a standalone clause.
CLAUSE_HINT = re.compile(
    r"^(?:we|you|they|it|i)\b|\b(?:is|are|can|must|will|costs?|takes?|requires?)\b",
    re.IGNORECASE,
)


def claims(text: str) -> list[str]:
    parts = []
    for sentence in re.split(r"(?<=[.!?])\s+|[;\n]+", text):
        sentence = sentence.strip()
        if not sentence or sentence.endswith("?"):
            continue
        # Keep lists and clauses that might share a condition together.
        conditional = re.search(r"\b(if|unless|when|provided that)\b", sentence, re.I)
        clauses = re.split(r",?\s+(?:and|but)\s+", sentence, flags=re.I)
        if not conditional and all(CLAUSE_HINT.search(c) for c in clauses):
            parts.extend(clauses)
        else:
            parts.append(sentence)
    return parts


def normalize(text: str) -> str:
    text = " ".join(text.casefold().replace("’", "'").split()).rstrip(".!")
    text = re.sub(r"\bcan't\b|\bcannot\b", "can not", text)
    text = re.sub(r"\b(do|is|are|does|did|must|should|could|would)n't\b", r"\1 not", text)
    text = re.sub(r"\bwon't\b", "will not", text)
    text = re.sub(r"([€£$]\d+\.\d+)\b", lambda m: m[1].rstrip("0").rstrip("."), text)
    duration = r"(?<=\d)\s*[-–]\s*(?=\d+ (?:business )?(?:days|weeks|months)\b)"
    return re.sub(duration, " to ", text)


def affirmative(text: str) -> str:
    """Undo one explicit negation without dropping other qualifiers."""
    if text.count(" not ") != 1 or " not only " in text:
        return text
    text = re.sub(r"^(we|you|they|i) do not ", r"\1 ", text)
    return re.sub(r"\b(is|are|can|will|must|should|could|would) not ", r"\1 ", text, count=1)


PRICE = re.compile(r"(.+ (?:costs?|is) [€£$])(\d+(?:\.\d+)?)")


def contradicts(left: str, right: str) -> bool:
    if left == right:
        return False
    if affirmative(left) == right or affirmative(right) == left:
        return True

    # A different number alone is too weak. Compare fixed prices only when
    # the entire subject, predicate and currency agree.
    if " not " in left or " not " in right:
        return False
    a, b = PRICE.fullmatch(left), PRICE.fullmatch(right)
    return bool(a and b and a[1] == b[1] and Decimal(a[2]) != Decimal(b[2]))


def check(reference: str, answer: str) -> list[dict]:
    """Return one verdict per claim, with verbatim excerpts from the reference."""
    facts = [(part, normalize(part)) for part in claims(reference)]
    results = []
    for claim in claims(answer):
        key = normalize(claim)
        matches = [quote for quote, fact in facts if key == fact]
        conflicts = [quote for quote, fact in facts if contradicts(key, fact)]
        if matches and conflicts:
            verdict = "conflicting"
        elif matches:
            verdict = "supported"
        elif conflicts:
            verdict = "contradicted"
        else:
            verdict = "unsupported"
        results.append({"claim": claim, "verdict": verdict, "evidence": matches + conflicts})
    return results


def missing_required(required: list[str], answer: str) -> list[str]:
    """Check only the individual policy claims the caller marks as required."""
    stated = {normalize(part) for part in claims(answer)}
    return [fact for fact in required if normalize(fact) not in stated]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, epilog="No arguments runs the demo.")
    parser.add_argument("reference", nargs="?", help="policy text")
    parser.add_argument("answer", nargs="?", help="answer text")
    parser.add_argument("--files", action="store_true", help="read both arguments as UTF-8 files")
    args = parser.parse_args()

    if args.reference is None and not args.files:
        from examples import CASES, POLICY

        print(POLICY)
        for title, answer, _ in CASES:
            print(f"\n{title}")
            for item in check(POLICY, answer):
                print(f"  [{item['verdict']}] {item['claim']}")
                for quote in item["evidence"]:
                    print(f"    Policy: {quote}")
        return

    if args.reference is None or args.answer is None:
        parser.error("provide both reference and answer")
    reference, answer = args.reference, args.answer
    if args.files:
        try:
            reference = Path(reference).read_text(encoding="utf-8")
            answer = Path(answer).read_text(encoding="utf-8")
        except (OSError, UnicodeError) as exc:
            parser.error(str(exc))
    print(json.dumps(check(reference, answer), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
