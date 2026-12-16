import os
import re
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "src" / "_01_test" / "current_time.py"
VIETNAM = ZoneInfo("Asia/Ho_Chi_Minh")
TIME_PATTERN = r"\A\d{2}:\d{2}:\d{2}\Z"


def _run_script(*, env_overrides=None, cwd=None, argv=None):
    env = os.environ.copy()
    for key, value in (env_overrides or {}).items():
        if value is None:
            env.pop(key, None)
        else:
            env[key] = value
    return subprocess.run(
        argv or [sys.executable, str(SCRIPT)],
        capture_output=True,
        text=True,
        env=env,
        cwd=cwd,
        check=False,
        timeout=30,
    )


def _parse(line, day):
    hour, minute, second = (int(part) for part in line.split(":"))
    return datetime.combine(day, time(hour, minute, second), tzinfo=VIETNAM)


def _assert_vietnam_time(test, line, start, end):
    test.assertRegex(line, TIME_PATTERN)
    low = start.replace(microsecond=0)
    high = end.replace(microsecond=0)
    candidates = [
        _parse(line, start.date()),
        _parse(line, start.date() + timedelta(days=1)),
    ]
    test.assertTrue(
        any(low <= c <= high for c in candidates),
        f"{line!r} is not within [{low.isoformat()}, {high.isoformat()}]",
    )


class CurrentTimeSubprocessTests(unittest.TestCase):
    def _timed_run(self, **kwargs):
        start = datetime.now(VIETNAM)
        result = _run_script(**kwargs)
        end = datetime.now(VIETNAM)
        return result, start, end

    def test_exits_zero_with_empty_stderr(self):
        result = _run_script()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, "")

    def test_prints_exactly_one_newline_terminated_line(self):
        result = _run_script()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(result.stdout.endswith("\n"), repr(result.stdout))
        lines = result.stdout.splitlines()
        self.assertEqual(len(lines), 1, repr(result.stdout))
        self.assertRegex(lines[0], TIME_PATTERN)

    def test_output_is_vietnam_time_regardless_of_host_timezone(self):
        for tz in ("America/New_York", "Asia/Tokyo", "Pacific/Kiritimati", "Etc/GMT+12"):
            with self.subTest(tz=tz):
                result, start, end = self._timed_run(env_overrides={"TZ": tz})
                self.assertEqual(result.returncode, 0, result.stderr)
                _assert_vietnam_time(self, result.stdout.strip(), start, end)

    def test_output_is_vietnam_time_when_tz_unset(self):
        result, start, end = self._timed_run(env_overrides={"TZ": None})
        self.assertEqual(result.returncode, 0, result.stderr)
        _assert_vietnam_time(self, result.stdout.strip(), start, end)

    def test_runs_from_a_different_working_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            result, start, end = self._timed_run(cwd=tmp)
        self.assertEqual(result.returncode, 0, result.stderr)
        _assert_vietnam_time(self, result.stdout.strip(), start, end)

    def test_importing_module_does_not_print(self):
        result = _run_script(
            argv=[
                sys.executable,
                "-c",
                "import runpy, sys; runpy.run_path(sys.argv[1], run_name='not_main')",
                str(SCRIPT),
            ]
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, "")

    def test_consecutive_runs_are_monotonic_within_window(self):
        start = datetime.now(VIETNAM)
        first = _run_script()
        second = _run_script()
        end = datetime.now(VIETNAM)
        for result in (first, second):
            self.assertEqual(result.returncode, 0, result.stderr)
            _assert_vietnam_time(self, result.stdout.strip(), start, end)
        a, b = first.stdout.strip(), second.stdout.strip()
        if start.date() == end.date():
            self.assertLessEqual(a, b)


if __name__ == "__main__":
    unittest.main()
