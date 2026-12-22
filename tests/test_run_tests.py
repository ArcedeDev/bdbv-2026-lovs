"""The test runner fails on a file it cannot run, instead of passing it."""
import contextlib
import io
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from tools import run_tests

CLASS = "import unittest\nclass C(unittest.TestCase):\n    def test_a(self):\n        self.assertEqual({}, 1)\n"


class RunTests(unittest.TestCase):
    def outcome(self, **files):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(run_tests, "ROOT", pathlib.Path(tmp)):
            (pathlib.Path(tmp) / "tests").mkdir()
            for name, text in files.items():
                (pathlib.Path(tmp) / "tests" / f"{name}.py").write_text(text, encoding="utf-8")
            with contextlib.redirect_stdout(io.StringIO()) as out:
                code = run_tests.main(["--jobs", "2"])
        return code, out.getvalue()

    def test_runs_both_kinds_of_file(self):
        code, out = self.outcome(test_class=CLASS.format(1), test_function="def test_b():\n    assert True\n")
        self.assertEqual(0, code, out)
        self.assertIn("2 tests, 0 of them skipped, in 2 files", out)

    def test_one_failure_fails_the_run_and_is_named(self):
        code, out = self.outcome(test_class=CLASS.format(2), test_function="def test_b():\n    assert False\n")
        self.assertEqual(1, code)
        self.assertIn("FAILED: test_class test_function", out)
        self.assertIn("test_class.C.test_a", out)

    def test_a_test_nobody_runs_fails(self):
        for text, words in (("X = 1\n", "no test found"), (CLASS.format(1) + "def test_b():\n    pass\n", "outside a class"), ("raise RuntimeError\n", "")):
            code, out = self.outcome(test_x=text)
            self.assertEqual(1, code, out)
            self.assertIn(words, out)

    def test_every_file_on_disk_is_run(self):
        names = {path.stem for path in run_tests.test_files([])}
        self.assertEqual({path.stem for path in (run_tests.ROOT / "tests").glob("test_*.py")}, names)
        self.assertTrue(set(run_tests.SLOW_FIRST) <= names)


if __name__ == "__main__":
    unittest.main()
