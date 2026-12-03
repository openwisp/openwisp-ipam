"""Test IPAM-specific focused test dispatch."""

import os
import runpy
import subprocess
import sys
from unittest import TestCase
from unittest.mock import patch


class TestFocusedRunner(TestCase):
    def test_sample_label_enables_sample_mode_before_django_setup(self):
        runner = runpy.run_path("runtests")
        with (
            patch.dict(os.environ),
            patch.object(sys, "argv", ["runtests"]),
            patch("django.setup") as setup,
            patch.dict(
                runner["run_focused_tests"].__globals__,
                {"validate_test_labels": lambda _: None},
            ),
        ):
            os.environ.pop("SAMPLE_APP", None)
            setup.side_effect = lambda: self.assertEqual(
                os.environ.get("SAMPLE_APP"), "1"
            )
            runner["run_focused_tests"](["openwisp2.sample_ipam.tests.TestModels"])
            setup.assert_called_once()

    def test_full_suite_selects_default_browser_and_sample_modes(self):
        runner = runpy.run_path("runtests")
        with patch.dict(os.environ, {"SAMPLE_APP": "1"}):
            with patch("subprocess.run") as run:
                runner["run_full_suite"]()
            calls = run.call_args_list
            self.assertEqual(len(calls), 7)
            self.assertNotIn("SAMPLE_APP", calls[1].kwargs["env"])
            self.assertNotIn("SAMPLE_APP", calls[2].kwargs["env"])
            self.assertEqual(calls[2].kwargs["env"]["SELENIUM_HEADLESS"], "1")
            self.assertEqual(calls[3].kwargs["env"]["SAMPLE_APP"], "1")
            self.assertEqual(
                [call.args[0] for call in calls],
                [
                    ["coverage", "erase"],
                    [
                        "coverage",
                        "run",
                        "./runtests",
                        "--suite",
                        "--parallel",
                        "--exclude-tag=selenium_tests",
                    ],
                    [
                        "coverage",
                        "run",
                        "./runtests",
                        "--suite",
                        "--tag=selenium_tests",
                        "--no-input",
                    ],
                    [
                        "coverage",
                        "run",
                        "./runtests",
                        "--suite",
                        "--parallel",
                        "--exclude-tag=selenium_tests",
                    ],
                    ["coverage", "combine"],
                    ["coverage", "xml"],
                    [
                        sys.executable,
                        "-m",
                        "unittest",
                        "discover",
                        "-s",
                        "tests",
                        "-p",
                        "test_runner.py",
                    ],
                ],
            )
            for call in calls:
                self.assertTrue(call.kwargs["check"])

    def test_full_suite_failure_stops_and_returns_status(self):
        with patch.object(sys, "argv", ["runtests"]):
            with patch("subprocess.run") as run:
                run.side_effect = [None, subprocess.CalledProcessError(4, "coverage")]
                with self.assertRaises(SystemExit) as error:
                    runpy.run_path("runtests", run_name="__main__")
        self.assertEqual(error.exception.code, 4)
        self.assertEqual(run.call_count, 2)

    def test_regular_entrypoint_clears_inherited_sample_mode(self):
        label = "openwisp_ipam.tests.test_models.TestModels"
        with (
            patch.dict(os.environ, {"SAMPLE_APP": "1"}),
            patch.object(sys, "argv", ["runtests", label]),
            patch("django.setup"),
            patch("openwisp_utils.test.runner.validate_test_labels"),
            patch("django.core.management.execute_from_command_line") as django,
        ):
            with self.assertRaises(SystemExit) as error:
                runpy.run_path("runtests", run_name="__main__")
            self.assertEqual(error.exception.code, 0)
            self.assertNotIn("SAMPLE_APP", os.environ)
            self.assertEqual(django.call_args.args[0], ["runtests", "test", label])

    def test_focused_runner_test_uses_entry_point(self):
        with patch.object(sys, "argv", ["runtests", "tests/test_runner.py"]):
            with patch("subprocess.run") as run:
                run.return_value.returncode = 0
                with self.assertRaises(SystemExit) as error:
                    runpy.run_path("runtests", run_name="__main__")
        self.assertEqual(error.exception.code, 0)
        self.assertEqual(
            " ".join(run.call_args.args[0]),
            f"{sys.executable} -m unittest discover -s tests -p test_runner.py",
        )
