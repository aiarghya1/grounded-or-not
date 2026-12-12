"""A conservative, sentence-based grounding check for short English policies."""

import argparse
import json
import re
from decimal import Decimal
from pathlib import Path
from typing import List, NamedTuple


# A subject pronoun or a familiar predicate suggests a standalone clause.
CLAUSE_HINT = re.compile(
    r"^(?:we|you|they|it|i)\b|\b(?:is|are|can|must|will|costs?|takes?|requires?)\b",
    re.IGNORECASE,
)


# These words can limit a whole sentence, so clauses around them stay together.
QUALIFIER = re.compile(
    r"\b(?:members?|subscribers?|if|unless|when|whenever|while|once|until|till|after|before|during|except|excluding"
    r"|only|provided|as long as|where|for|with|without|on|in|at|by|from|within|through"
    r"|over|under|above|below)\b",
    re.IGNORECASE,
)

# A follow-up such as "This applies only to members" limits the sentence before it.
FOLLOW_UP = re.compile(
    r"^(?:this|that|these|those|it|they|however|offer|available|valid|limited|only|except|unless)\b"
    r".*\b(?:only|appl(?:y|ies)|except|exclud\w+|unless|if|until|valid|limited|must|requires?"
    r"|(?:is|are) for|available (?:to|for))\b"
    r"|^(?:only|except|unless|valid|limited|exceptions?|exclu\w+)\b"
    r"|^\(|^you must (?:be|have)\b|^(?:the|this) (?:offer|promotion|deal) (?:ends|expires)\b"
    r"|\b(?:(?:is|are) excluded|excludes?|not apply|not eligible"
    r"|(?:restrictions|conditions|limits|exclusions|exceptions) (?:may )?apply)\b",
    re.IGNORECASE,
)

# Headings made only of these words name a topic and do not limit who qualifies.
TOPIC_WORDS = set(
    "a and cancellation cancellations contact cost costs customer delivery details exchange"
    " exchanges faq faqs fees general help info information note notes of order orders our"
    " overview payment payments policies policy prices pricing refund refunds return returns"
    " service shipping shop store summary support terms the us warranty your".split()
)

BULLET = re.compile(r"^(?:[-*•+]|(\d+[.)]))\s+")
QUESTION_OPENER = re.compile(
    r"^(?:who|what|when|where|why|how|which|whose|do|does|did|is|are|was|were|can|could|will"
    r"|would|should|may|might|shall|have|has|had|am|any\w*)\b|^\w+n['’]t\b",
    re.IGNORECASE,
)
DID_YOU_KNOW = re.compile(
    r"^(?:did|do) you know (?:that )?(?!who|what|when|where|why|how|which|if|whether)"
    r"|^(?:are|were) you aware (?:that )?",
    re.IGNORECASE,
)


class Claim(NamedTuple):
    text: str
    scope: List[str]  # headings and follow-up sentences that limit this claim


def is_statement(question: str) -> bool:
    """Tell "Did you know we ship free?" apart from "Can I return this?"."""
    question = question.strip("*_ ")
    if DID_YOU_KNOW.search(question):
        return True
    return bool(CLAUSE_HINT.search(question) and not QUESTION_OPENER.search(question))


def split_clauses(sentence: str) -> list[str]:
    """Split on and/but unless the clauses might share a condition."""
    clauses = re.split(r",?\s+(?:and|but)\s+", sentence, flags=re.I)
    if not QUALIFIER.search(sentence) and all(CLAUSE_HINT.search(c) for c in clauses):
        return clauses
    return [sentence]


def heading_level(line: str, bullet: bool) -> int:
    """Return 0 for ordinary text. Higher numbers nest inside lower ones."""
    if line.startswith("#"):
        return len(line) - len(line.lstrip("#"))
    bare = line.strip("*_ ")
    if bare.endswith(":"):
        return 8
    if bullet or bare.startswith("(") or bare.endswith((".", "!", "?", ";")) or ";" in bare or CLAUSE_HINT.search(bare):
        return 0
    return 7


def claims(text: str, questions: bool = False) -> list[Claim]:
    """Split text into claims. Set questions to keep statements phrased as questions."""
    found: list[Claim] = []
    headings: list[tuple[int, str]] = []
    section = 0  # index of the first claim under the current heading
    # A line that starts in lowercase continues the one above it.
    text = re.sub(r"(?<![.!?;:\s])[ \t]*\n[ \t]*(?=[a-z])", " ", text)
    for line in text.splitlines():
        line = line.strip()
        marker = BULLET.match(line)
        line = line[marker.end():] if marker else line
        if not line:
            continue

        level = heading_level(line, bullet=bool(marker and not marker[1]))
        if level:
            title = line.lstrip("# ")
            limits = not set(re.findall(r"\w+", title.casefold())) <= TOPIC_WORDS
            # A plain topic heading may sit inside a limited section, so only a
            # Markdown level or another limiting heading ends that section.
            if limits or level < 7:
                headings = [h for h in headings if h[0] < level]
            found.append(Claim(title, [h[1] for h in headings]))
            if limits:
                headings.append((level, title))
            section = len(found)
            continue

        previous = len(found)
        for sentence in re.split(r"(?<=[.!?])[*_]*\s+|;+", line):
            sentence = sentence.strip()
            if not sentence.strip("*_ "):
                continue
            if sentence.rstrip("*_ ").endswith("?") and not (questions and is_statement(sentence)):
                continue
            fragment = re.search(r"\bonly\b", sentence, re.I) and not CLAUSE_HINT.search(sentence)
            if FOLLOW_UP.search(sentence) or fragment:
                if len(found) == section:  # nothing precedes it, so it limits what follows
                    found.append(Claim(sentence, [h[1] for h in headings]))
                    headings.append((7, sentence))
                    section = previous = len(found)
                    continue
                plural = re.match(r"(?:these|those)\b", sentence, re.I)
                start = section if plural else max(section, min(previous, len(found) - 1))
                for claim in found[start:]:
                    claim.scope.append(sentence)
            else:
                previous = len(found)
            scope = [h[1] for h in headings]
            found.extend(Claim(clause, list(scope)) for clause in split_clauses(sentence))
    return found


def normalize(text: str) -> str:
    text = re.sub(r"\*\*|__|`|^[*_]|[*_]$", "", text.strip())
    text = " ".join(text.casefold().replace("’", "'").split())
    if text.endswith("?"):
        text = re.sub(r",? (?:right|correct|(?:is|are|do|does|can|will)n't \w+)\?$", "", text)
        text = DID_YOU_KNOW.sub("", text)
    text = text.rstrip(".!?:")
    text = re.sub(r"(?<=\d),(?=\d{3}\b)", "", text)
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
DURATION = re.compile(r"\b(\d+(?: to \d+)?) ((?:business |working )?(?:hour|day|week|month|year))s?\b")
# "Some items are returnable" and "some items are not returnable" can both be true.
PARTIAL = re.compile(r"\b(?:some|certain|select|selected|many|most|several|few|sometimes)\b")


def contradicts(left: str, right: str) -> bool:
    if left == right or PARTIAL.search(left):
        return False
    if affirmative(left) == right or affirmative(right) == left:
        return True

    # A different number alone is too weak. Compare durations and fixed prices
    # only when the rest of the claim, including the unit or currency, agrees.
    if " not " in left or " not " in right:
        return False
    if DURATION.sub(r"# \2", left) == DURATION.sub(r"# \2", right):
        return DURATION.findall(left) != DURATION.findall(right)
    a, b = PRICE.fullmatch(left), PRICE.fullmatch(right)
    return bool(a and b and a[1] == b[1] and Decimal(a[2]) != Decimal(b[2]))


def scope_key(claim: Claim) -> set[str]:
    return {normalize(limit) for limit in claim.scope}


def check(reference: str, answer: str) -> list[dict]:
    """Return one verdict per claim, with excerpts from the reference.

    A policy claim counts only if the answer repeats the headings and follow-up
    sentences that limit it. Otherwise the verdict is unsupported, and the
    evidence shows the limit that the answer left out.
    """
    facts = [(fact, normalize(fact.text), scope_key(fact)) for fact in claims(reference)]
    results = []
    for claim in claims(answer, questions=True):
        key, stated = normalize(claim.text), scope_key(claim)
        matches, conflicts, out_of_scope = [], [], []
        for fact, fact_key, limits in facts:
            same = key == fact_key
            if not same and not contradicts(key, fact_key):
                continue
            group = out_of_scope if not limits <= stated else matches if same else conflicts
            group.extend([*fact.scope, fact.text])
        if matches and conflicts:
            verdict = "conflicting"
        elif matches:
            verdict = "supported"
        elif conflicts:
            verdict = "contradicted"
        else:
            verdict = "unsupported"
        evidence = list(dict.fromkeys(matches + conflicts or out_of_scope))
        results.append({"claim": claim.text, "verdict": verdict, "evidence": evidence})
    return results


def missing_required(required: list[str], answer: str) -> list[str]:
    """Return the required entries that the answer does not state in full."""
    stated = [(normalize(c.text), scope_key(c)) for c in claims(answer, questions=True)]

    def is_stated(part: Claim) -> bool:
        return any(normalize(part.text) == key and scope_key(part) <= scope for key, scope in stated)

    missing = []
    for entry in required:
        parts = claims(entry)
        # An entry with no checkable claim is reported, never silently passed.
        if not parts or not all(is_stated(part) for part in parts):
            missing.append(entry)
    return missing


def check_with_model(reference: str, answer: str) -> list[dict]:
    """Run judge.check for the command line, turning failures into short messages."""
    try:
        import anthropic
    except ImportError:
        raise SystemExit("--model needs: python3 -m pip install -r requirements-model.txt")
    import judge

    try:
        return judge.check(reference, answer, anthropic.Anthropic())
    except judge.JudgeError as exc:
        raise SystemExit(f"No verdict: {exc}")
    except anthropic.AuthenticationError:
        raise SystemExit("No verdict: the API rejected your sign-in or key.")
    except anthropic.RateLimitError:
        raise SystemExit("No verdict: rate limited. Try again shortly.")
    except anthropic.APIStatusError as exc:
        raise SystemExit(f"No verdict: API error {exc.status_code}: {exc.message}")
    except anthropic.APIConnectionError:
        raise SystemExit("No verdict: could not reach the API.")
    except TypeError as exc:  # how this version of the package reports missing credentials
        if "authentication" not in str(exc):
            raise
        raise SystemExit("No verdict: sign in with `ant auth login` or set ANTHROPIC_API_KEY.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, epilog="No arguments runs the demo.")
    parser.add_argument("reference", nargs="?", help="policy text")
    parser.add_argument("answer", nargs="?", help="answer text")
    parser.add_argument("--files", action="store_true", help="read both arguments as UTF-8 files")
    parser.add_argument(
        "--model", action="store_true", help="judge by meaning; sends both texts to the Claude API"
    )
    args = parser.parse_args()
    if args.model and args.answer is None:
        parser.error("--model needs both reference and answer")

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
    results = check_with_model(reference, answer) if args.model else check(reference, answer)
    print(json.dumps(results, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
