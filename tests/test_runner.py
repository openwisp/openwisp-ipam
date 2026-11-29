"""Test IPAM-specific focused test dispatch."""

import os
import runpy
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
            self.assertEqual(len(calls), 6)
            self.assertNotIn("SAMPLE_APP", calls[1].kwargs["env"])
            self.assertNotIn("SAMPLE_APP", calls[2].kwargs["env"])
            self.assertEqual(calls[2].kwargs["env"]["SELENIUM_HEADLESS"], "1")
            self.assertEqual(calls[3].kwargs["env"]["SAMPLE_APP"], "1")
