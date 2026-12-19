"""Check baseline ordering and failure propagation without a cluster."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
FAKE_RUNNER = """#!{python}
import json
import os
from pathlib import Path
import sys

args = sys.argv[1:]
output = Path(args[args.index('--outputdir') + 1])
with open(os.environ['RUNNER_CALLS'], 'a') as stream:
    stream.write(json.dumps([Path(sys.argv[0]).name, args]) + '\\n')
phase = 'RWX' if output.name == 'rwx-resiliency' else (
    'EXTRA' if output.name.startswith('extra-') else 'MAIN')
sys.exit(int(os.environ.get(phase + '_RC', '0')))
"""


class RunnerTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        self.calls = self.directory / "calls.jsonl"
        binaries = self.directory / "bin"
        binaries.mkdir()
        for name in ("robot", "pabot"):
            executable = binaries / name
            executable.write_text(FAKE_RUNNER.format(python=sys.executable))
            executable.chmod(0o755)
        self.env = {
            **os.environ,
            "PATH": f"{binaries}:{Path(sys.executable).parent}:{os.environ['PATH']}",
            "RUNNER_CALLS": str(self.calls),
            "HARVESTER_OPERATION_STRATEGY": "crd",
            "MAIN_RC": "0", "EXTRA_RC": "0", "RWX_RC": "0",
        }

    def run_suite(self, *args, **overrides):
        self.calls.unlink(missing_ok=True)
        result = subprocess.run(
            ["bash", str(ROOT / "run.sh"), "-W", "-d", str(self.directory / "output"),
             *args], cwd=self.directory, env={**self.env, **overrides},
            capture_output=True, text=True, timeout=15,
        )
        lines = self.calls.read_text().splitlines() if self.calls.exists() else []
        calls = [json.loads(line) for line in lines]
        return result, calls

    def test_baseline_runs_rwx_serially_after_extras(self):
        result, calls = self.run_suite(
            "-p", "8", "-i", "pr-baselineORrwx-resiliency", "-E",
            "-F", "tests/regression/vm", "-F", "tests/regression/rwx", "-v", "NAME:value",
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual([name for name, _ in calls], ["pabot", "pabot", "pabot", "robot"])
        outputs = [Path(args[args.index("--outputdir") + 1]).name for _, args in calls]
        self.assertEqual(outputs, ["output", "extra-1", "extra-2", "rwx-resiliency"])
        for _, args in calls[:-1]:
            self.assertIn("rwx-resiliency", args)
            self.assertIn("--exclude", args)
        rwx = calls[-1][1]
        self.assertIn("rwx-resiliency", rwx)
        self.assertNotIn("--processes", rwx)
        self.assertNotIn("--runemptysuite", rwx)
        self.assertIn("NAME:value", rwx)

    def test_failures_do_not_skip_later_phases(self):
        for variable, code in (("MAIN_RC", "7"), ("EXTRA_RC", "8"), ("RWX_RC", "9")):
            with self.subTest(phase=variable):
                result, calls = self.run_suite(
                    "-i", "pr-baseline", "-F", "tests/regression/vm", **{variable: code})
                self.assertEqual(result.returncode, int(code), result.stdout + result.stderr)
                self.assertEqual(len(calls), 3)

    def test_filters_do_not_add_unselected_rwx_tests(self):
        cases = [
            ("-i", "volumes"),
            ("-i", "pr-baselineANDimages"),
            ("-i", "pr-baseline", "-e", "rwx-resiliency"),
            ("-i", "pr-baseline", "-e", "regression"),
            ("-i", "pr-baseline", "-f", "tests/regression/vm"),
            ("-i", "rwx-resiliency"),
        ]
        for args in cases:
            with self.subTest(args=args):
                result, calls = self.run_suite(*args)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertEqual(len(calls), 1)

    def test_rest_baseline_is_rejected_before_execution(self):
        result = subprocess.run(
            ["bash", str(ROOT / "run.sh"), "-W", "-S", "rest", "-i", "pr-baseline"],
            cwd=self.directory, env=self.env, capture_output=True, text=True, timeout=15,
        )
        self.assertEqual(result.returncode, 1)
        self.assertIn("requires the CRD strategy", result.stderr)
        self.assertFalse(self.calls.exists())
