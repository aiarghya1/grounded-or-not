import contextlib
import io
import json
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

import grounded
import judge
from evals import run
from test_judge import FakeClient, claim


def call(main, *args):
    """Run a command-line entry point and return (exit status, stdout, stderr)."""
    out, err, status = io.StringIO(), io.StringIO(), 0
    with mock.patch("sys.argv", ["prog", *map(str, args)]):
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                main()
            except SystemExit as exc:
                status = exc.code
    return status, out.getvalue(), err.getvalue()


def fake_anthropic(client=None):
    """A stand-in module with the exception types the command line handles."""
    module = types.ModuleType("anthropic")
    module.APIStatusError = type("APIStatusError", (Exception,), {"status_code": 500, "message": "oops"})
    module.AuthenticationError = type("AuthenticationError", (module.APIStatusError,), {})
    module.RateLimitError = type("RateLimitError", (module.APIStatusError,), {})
    module.APIConnectionError = type("APIConnectionError", (Exception,), {})
    module.Anthropic = mock.Mock(return_value=client)
    return module


class CommandLineTests(unittest.TestCase):
    def test_demo(self):
        status, out, _ = call(grounded.main)
        self.assertEqual(status, 0)
        self.assertIn("[contradicted] We accept exchanges.", out)

    def test_text_and_files_agree(self):
        policy, answer = "Shipping is free.", "Shipping is not free."
        with tempfile.TemporaryDirectory() as folder:
            paths = [Path(folder, "policy.txt"), Path(folder, "answer.txt")]
            for path, text in zip(paths, [policy, answer]):
                path.write_text(text, encoding="utf-8")
            from_files = call(grounded.main, "--files", *paths)
        self.assertEqual(from_files, call(grounded.main, policy, answer))
        self.assertEqual(json.loads(from_files[1])[0]["verdict"], "contradicted")

    def test_bad_arguments(self):
        for args in [["only one"], ["--files"], ["--model"], ["--files", "/missing", "/missing"]]:
            with self.subTest(args=args):
                self.assertEqual(call(grounded.main, *args)[0], 2)

    def test_model_result_is_printed(self):
        text = "Shipping is free."
        module = fake_anthropic(FakeClient([claim(text, "supported", text)]))
        with mock.patch.dict("sys.modules", anthropic=module):
            status, out, _ = call(grounded.main, "--model", text, text)
        self.assertEqual((status, json.loads(out)[0]["verdict"]), (0, "supported"))

    def test_model_failures_never_print_a_verdict(self):
        module = fake_anthropic()
        for error in [
            judge.JudgeError("cut off"),
            module.AuthenticationError(),
            module.RateLimitError(),
            module.APIStatusError(),
            module.APIConnectionError(),
            TypeError("Could not resolve authentication method"),
        ]:
            with self.subTest(error=error), mock.patch.dict("sys.modules", anthropic=module):
                with mock.patch("judge.check", side_effect=error):
                    status, out, _ = call(grounded.main, "--model", "a", "b")
                self.assertTrue(str(status).startswith("No verdict"))
                self.assertEqual(out, "")

    def test_missing_package_is_explained(self):
        with mock.patch.dict("sys.modules", anthropic=None):
            self.assertIn("requirements-model.txt", call(grounded.main, "--model", "a", "b")[0])


class EvalCommandTests(unittest.TestCase):
    def test_offline_run_writes_every_case(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder, "new", "out.jsonl")
            status, out, _ = call(run.main, "--split", "dev", "--out", path)
            rows = path.read_text(encoding="utf-8").splitlines()
        self.assertEqual((status, len(rows)), (0, 33))
        self.assertIn("offline rules, dev cases", out)

    def run_model(self, check):
        with mock.patch.dict("sys.modules", anthropic=fake_anthropic()), mock.patch("judge.check", check):
            return call(run.main, "--model", "--limit", "3")

    def test_typed_key_is_used_and_never_printed(self):
        module = fake_anthropic()
        with mock.patch.dict("sys.modules", anthropic=module), mock.patch("getpass.getpass", return_value="secret"):
            with mock.patch("judge.check", side_effect=RuntimeError("stop")):
                status, out, err = call(run.main, "--model", "--ask-key")
        module.Anthropic.assert_called_once_with(api_key="secret")
        self.assertNotIn("secret", f"{status}{out}{err}")

    def test_first_failure_stops_the_run(self):
        check = mock.Mock(side_effect=RuntimeError("bad key"))
        self.assertIn("bad key", self.run_model(check)[0])
        self.assertEqual(check.call_count, 1)

    def test_later_failures_are_reported_and_not_scored(self):
        def check(policy, answer, client, effort, on_response):
            if "Premium" not in policy or answer.startswith("Standard"):
                raise judge.JudgeError("cut off")
            usage = types.SimpleNamespace(input_tokens=1000, output_tokens=100)
            on_response(types.SimpleNamespace(usage=usage, model="m"))
            return [{"verdict": "supported"}]

        status, out, _ = self.run_model(check)
        self.assertEqual(status, 1)
        self.assertIn("Exact verdict:           2/2", out)
        self.assertIn("1 cases failed and were not scored", out)


if __name__ == "__main__":
    unittest.main()
