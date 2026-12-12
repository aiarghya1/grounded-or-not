"""Check a support answer against a company policy from the command line."""

import argparse
import json
from pathlib import Path

from rules import check, missing_required

__all__ = ["check", "missing_required"]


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
