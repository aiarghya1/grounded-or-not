"""Check an answer against a policy by wording alone, offline.

The rules prefer a false alarm to a false approval. A policy sentence counts
as a limit on the one before it unless it clearly stands on its own.
"""

import re
from decimal import Decimal
from typing import List, NamedTuple


def _set(words: str) -> frozenset:
    return frozenset(words.split())


# A sentence that points back with one of these continues the previous one.
REFERENCES = _set("this that these those it they them above")
# These limit the previous sentence even in a sentence with its own subject.
LIMITS = _set(
    "apply applies approval eligible ends except exception exceptions exclude excluded excludes"
    " excluding expires limited maximum minimum must need needs qualify qualifies require required"
    " requires restriction restrictions subject unless until valid while"
)
# Without one of these, a sentence is a fragment such as "Not in Alaska."
VERBS = _set(
    "accept allow are arrive arrives can charge cost costs cover covers deliver do does expire"
    " get give go goes has have is keep last may offer pay provide receive refund replace"
    " return send ship ships take takes was were will"
)
# Clauses around one of these might share a condition, so they are not split.
SHARED = LIMITS | _set(
    "above after as at before below by during for from if in member members on once only or over"
    " provided through till to under when whenever where with within without"
)
# Headings and questions made only of these words do not say who qualifies.
TOPICS = _set(
    "a about accept an and any are can cancel cancellation cancellations change contact cost costs"
    " customer delivery details do does exchange exchanges faq faqs fees for general get have help"
    " how i info information is it long much my note notes of offer order orders our overview"
    " payment payments policies policy prices pricing refund refunds return returns service ship"
    " shipping shop store summary support take terms the there time to track us warranty we what"
    " when where will you your"
)

# A subject pronoun or a familiar predicate suggests a standalone clause.
CLAUSE = re.compile(
    r"^(?:we|you|they|it|i)\b|\b(?:is|are|can|must|will|costs?|takes?|requires?)\b", re.IGNORECASE
)
BULLET = re.compile(r"^(?:[-*•+]|(\d+[.)]))\s+")
REAL_QUESTION = re.compile(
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
    scope: List[str]  # headings and neighbouring sentences that limit this claim


def _words(text: str) -> set[str]:
    return set(re.findall(r"\w+", text.casefold()))


def _is_fragment(sentence: str) -> bool:
    return not _words(sentence) & VERBS and not CLAUSE.search(sentence)


def _limits_previous(sentence: str) -> bool:
    return bool(_words(sentence) & (REFERENCES | LIMITS)) or _is_fragment(sentence)


def _is_statement(question: str) -> bool:
    """Tell "Did you know we ship free?" apart from "Can I return this?"."""
    question = question.strip("*_ ")
    if DID_YOU_KNOW.search(question):
        return True
    return bool(CLAUSE.search(question) and not REAL_QUESTION.search(question))


def _split_clauses(sentence: str) -> list[str]:
    """Split on and/but unless the clauses might share a condition."""
    clauses = re.split(r",?\s+(?:and|but)\s+", sentence, flags=re.I)
    if all(CLAUSE.search(c) for c in clauses) and not _words(re.sub(r"\d+ to \d+", "", sentence)) & SHARED:
        return clauses
    return [sentence]


def _heading_level(line: str, bullet: bool) -> int:
    """Return 0 for ordinary text. Higher numbers nest inside lower ones."""
    if line.startswith("#"):
        return len(line) - len(line.lstrip("#"))
    bare = line.strip("*_ ")
    if bare.endswith(":"):
        return 8
    if bullet or bare.startswith("(") or bare.endswith((".", "!", "?", ";")) or ";" in bare:
        return 0
    return 0 if CLAUSE.search(bare) else 7


class _Reader:
    """Collects claims while tracking what limits each one."""

    def __init__(self, questions: bool):
        self.questions = questions
        self.found: list[Claim] = []
        self.limits: list[tuple[int, str]] = []  # open headings, outermost first
        self.anchor = None  # first claim of the last sentence that stands on its own
        self.section = 0  # first claim under the current heading

    def open_limit(self, level: int, text: str, is_claim: bool = False) -> None:
        # A plain topic heading may sit inside a limited section, so only a
        # Markdown level or another limiting heading ends that section.
        is_limit = not _words(text) <= TOPICS
        if is_limit or level < 7 or level == 9:
            self.limits = [limit for limit in self.limits if limit[0] < level]
        if is_claim:
            self.add(text)
        if is_limit:
            self.limits.append((level, text))
        self.anchor, self.section = None, len(self.found)

    def add(self, text: str) -> None:
        self.found.append(Claim(text, [limit for _, limit in self.limits]))

    def limit_previous(self, text: str) -> None:
        if self.anchor is not None:
            everything = _words(text) & {"these", "those", "above", "all"}
            for claim in self.found[self.section if everything else self.anchor:]:
                claim.scope.append(text)

    def sentence(self, text: str) -> None:
        if text.rstrip("*_ ").endswith("?") and not (self.questions and _is_statement(text)):
            self.open_limit(9, text)  # what follows may answer only this question
            return
        if _limits_previous(text):
            self.limit_previous(text)
            if self.anchor is None and "only" in _words(text) and _is_fragment(text):
                self.open_limit(7, text, is_claim=True)
                return
            if self.anchor is None:
                self.anchor = len(self.found)
        else:
            self.anchor = len(self.found)
        for clause in _split_clauses(text):
            self.add(clause)


def claims(text: str, questions: bool = False) -> list[Claim]:
    """Split text into claims. Set questions to keep statements phrased as questions."""
    reader = _Reader(questions)
    # A line that starts in lowercase continues the one above it.
    text = re.sub(r"(?<![.!?;:\s])[ \t]*\n[ \t]*(?=[a-z])", " ", text)
    after_blank = True
    for line in text.splitlines():
        line = line.strip()
        marker = BULLET.match(line)
        line = line[marker.end():] if marker else line
        if not re.search(r"\w", line):
            after_blank = True
            continue
        level = _heading_level(line, bullet=bool(marker and not marker[1]))
        if level:
            title = line.lstrip("# ")
            if level == 7 and not after_blank:  # "Members only" may refer up as well as down
                reader.limit_previous(title)
            reader.open_limit(level, title, is_claim=True)
        else:
            for sentence in re.split(r"(?<=[.!?])[*_]*\s+|;+", line):
                if re.search(r"\w", sentence):
                    reader.sentence(sentence.strip())
        after_blank = False
    return reader.found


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


def _affirmative(text: str) -> str:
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
    if _affirmative(left) == right or _affirmative(right) == left:
        return True
    # A different number alone is too weak. Compare durations and fixed prices
    # only when the rest of the claim, including the unit or currency, agrees.
    if " not " in left or " not " in right:
        return False
    if DURATION.sub(r"# \2", left) == DURATION.sub(r"# \2", right):
        return DURATION.findall(left) != DURATION.findall(right)
    a, b = PRICE.fullmatch(left), PRICE.fullmatch(right)
    return bool(a and b and a[1] == b[1] and Decimal(a[2]) != Decimal(b[2]))


def _scope_key(claim: Claim) -> set[str]:
    return {normalize(limit) for limit in claim.scope}


def check(reference: str, answer: str) -> list[dict]:
    """Return one verdict per claim, with excerpts from the reference.

    A policy claim counts only if the answer repeats everything that limits it.
    Otherwise the verdict is unsupported, and the evidence shows what the
    answer left out.
    """
    facts = [(fact, normalize(fact.text), _scope_key(fact)) for fact in claims(reference)]
    results = []
    for claim in claims(answer, questions=True):
        key, stated = normalize(claim.text), _scope_key(claim)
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
    stated = [(normalize(c.text), _scope_key(c)) for c in claims(answer, questions=True)]

    def is_stated(part: Claim) -> bool:
        return any(normalize(part.text) == key and _scope_key(part) <= scope for key, scope in stated)

    # An entry with no checkable claim is reported, never silently passed.
    parts = {entry: claims(entry) for entry in required}
    return [e for e in required if not parts[e] or not all(is_stated(p) for p in parts[e])]
