"""Measure a checker against labelled answers.

    python3 evals/run.py                  # offline rules, free
    python3 evals/run.py --model          # hosted model, costs money
    python3 evals/run.py --model --ask-key  # type the key, hidden, for this run only
"""

import argparse
import getpass
import json
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from math import sqrt
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

import grounded  # noqa: E402
import judge  # noqa: E402

# An answer is only as good as its worst claim.
SEVERITY = ["contradicted", "conflicting", "unsupported", "supported"]
INPUT_PRICE, OUTPUT_PRICE = 4 / 1e6, 20 / 1e6  # US dollars per token for claude-opus-5-5


def overall(results: list[dict]) -> str:
    found = {r["verdict"] for r in results}
    return next((v for v in SEVERITY if v in found), "no_claim")


def load(path: Path, split: str) -> list[dict]:
    cases = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    for case in cases:
        if case["expected"] not in SEVERITY:
            raise SystemExit(f"{case['id']}: unknown label {case['expected']!r}")
        if "policy_text" not in case:  # a short policy may be written in the case itself
            case["policy_text"] = (path.parent / case["policy"]).read_text(encoding="utf-8")
    if len({c["id"] for c in cases}) != len(cases):
        raise SystemExit("case ids must be unique")
    return [c for c in cases if split == "all" or c.get("split") == split]


def rate(hits: int, total: int) -> str:
    """A percentage with its 95% Wilson interval, since small sets mislead."""
    if not total:
        return "no cases"
    p, z = hits / total, 1.96
    middle = (p + z * z / (2 * total)) / (1 + z * z / total)
    spread = z * sqrt(p * (1 - p) / total + z * z / (4 * total * total)) / (1 + z * z / total)
    return f"{hits}/{total} = {p:.0%}  (likely {max(0, middle - spread):.0%} to {min(1, middle + spread):.0%})"


def summarise(rows: list[dict]) -> str:
    good = [r for r in rows if r["expected"] == "supported"]
    bad = [r for r in rows if r["expected"] != "supported"]
    # "no_claim" also lets an answer through, so it counts as approval.
    approved = {"supported", "no_claim"}
    lines = [
        f"Wrong answers approved:  {rate(sum(r['got'] in approved for r in bad), len(bad))}",
        f"Right answers flagged:   {rate(sum(r['got'] not in approved for r in good), len(good))}",
        f"Exact verdict:           {rate(sum(r['got'] == r['expected'] for r in rows), len(rows))}",
    ]
    if rows:
        label, count = Counter(r["expected"] for r in rows).most_common(1)[0]
        lines.append(f"Always saying {label!r} would score {count / len(rows):.0%} on exact verdict.")
    lines.append("\nExact verdict by kind of answer")
    for kind in sorted({r["kind"] for r in rows}):
        group = [r for r in rows if r["kind"] == kind]
        lines.append(f"  {kind:<22} {sum(r['got'] == r['expected'] for r in group)}/{len(group)}")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--model", action="store_true", help="use the hosted model instead of the rules")
    parser.add_argument("--ask-key", action="store_true", help="prompt for an API key and do not store it")
    parser.add_argument("--effort", default="medium", choices=["low", "medium", "high"])
    parser.add_argument("--split", default="all", choices=["all", "dev", "held_out"])
    parser.add_argument("--repeat", type=int, default=1, help="runs per case")
    parser.add_argument("--limit", type=int, help="only the first N cases")
    parser.add_argument("--cases", type=Path, default=HERE / "cases.jsonl")
    parser.add_argument("--out", type=Path, help="write every result to this JSONL file")
    args = parser.parse_args()
    cases = load(args.cases, args.split)[: args.limit] * args.repeat

    client = None
    if args.model:
        try:
            import anthropic
        except ImportError:
            parser.error("--model needs: python3 -m pip install -r requirements-model.txt")
        key = getpass.getpass("API key (hidden): ").strip() if args.ask_key else None
        client = anthropic.Anthropic(api_key=key) if key else anthropic.Anthropic()

    def run(case: dict) -> dict:
        row = {k: v for k, v in case.items() if k != "policy_text"}
        replies = []
        try:
            if args.model:
                results = judge.check(
                    case["policy_text"], case["answer"], client, args.effort, on_response=replies.append
                )
            else:
                results = grounded.check(case["policy_text"], case["answer"])
            row.update(got=overall(results), results=results)
        except Exception as exc:  # a failed call is reported, never scored
            row["error"] = f"{type(exc).__name__}: {exc}"
        if replies:
            usage = replies[0].usage
            row.update(served_by=replies[0].model, input=usage.input_tokens, output=usage.output_tokens)
        return row

    rows = []
    if cases and args.model:  # try one case first, so a bad key fails once
        rows.append(run(cases.pop(0)))
        if "error" in rows[0]:
            raise SystemExit(f"The first case failed, so the run stopped.\n{rows[0]['error']}")
    with ThreadPoolExecutor(max_workers=4) as pool:
        rows.extend(pool.map(run, cases))

    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    scored = [r for r in rows if "error" not in r]
    name = f"{judge.MODEL}, {args.effort} effort" if args.model else "offline rules"
    print(f"{name}, {args.split} cases\n\n{summarise(scored)}")
    wrong = [r for r in scored if r["got"] != r["expected"]]
    if wrong:
        print("\nMismatches")
        for r in wrong:
            print(f"  {r['id']}: expected {r['expected']}, got {r['got']}: {r['answer']}")
    failed = [r for r in rows if "error" in r]
    if failed:
        print(f"\n{len(failed)} cases failed and were not scored")
        for r in failed:
            print(f"  {r['id']}: {r['error']}")
    if args.model:
        cost = sum(r.get("input", 0) * INPUT_PRICE + r.get("output", 0) * OUTPUT_PRICE for r in rows)
        served = ", ".join(f"{m} x{n}" for m, n in Counter(r.get("served_by") for r in rows).items())
        print(f"\nAbout ${cost:.2f} in total, ${cost / len(rows):.4f} per answer. Served by {served}.")
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
