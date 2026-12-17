import os
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "src" / "_01_test" / "today_date.py"
VIETNAM = ZoneInfo("Asia/Ho_Chi_Minh")
DATE_PATTERN = r"\A\d{2}-\d{2}-\d{4}\Z"

sys.path.insert(0, str(ROOT / "tests" / "support"))
from _pps_env import pps_env  # noqa: E402


def _run_script(*, env_overrides=None, cwd=None):
    env = os.environ.copy()
    for key, value in (env_overrides or {}).items():
        if value is None:
            env.pop(key, None)
        else:
            env[key] = value
    env = pps_env(env)
    return subprocess.run(
        [sys.executable, str(SCRIPT)],
        capture_output=True,
        text=True,
        env=env,
        cwd=cwd,
        check=False,
        timeout=30,
    )


def _timed_run(**kwargs):
    start = datetime.now(VIETNAM)
    result = _run_script(**kwargs)
    end = datetime.now(VIETNAM)
    return result, start, end


class TodayDateSubprocessTests(unittest.TestCase):
    def test_exits_zero_with_empty_stderr(self):
        result = _run_script()
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stderr, "")

    def test_prints_one_dd_mm_yyyy_line(self):
        result = _run_script()
        self.assertTrue(result.stdout.endswith("\n"))
        self.assertEqual(result.stdout.count("\n"), 1)
        self.assertRegex(result.stdout[:-1], DATE_PATTERN)

    def test_date_is_vietnam_date_regardless_of_host_timezone(self):
        for tz in ("UTC", "America/New_York", "Pacific/Kiritimati", "Etc/GMT+12", None):
            with self.subTest(tz=tz):
                result, start, end = _timed_run(env_overrides={"TZ": tz})
                self.assertEqual(result.returncode, 0)
                accepted = {start.strftime("%d-%m-%Y"), end.strftime("%d-%m-%Y")}
                self.assertIn(result.stdout.strip(), accepted)

    def test_runs_from_a_different_working_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            result, start, end = _timed_run(cwd=tmp)
        self.assertEqual(result.returncode, 0)
        accepted = {start.strftime("%d-%m-%Y"), end.strftime("%d-%m-%Y")}
        self.assertIn(result.stdout.strip(), accepted)


if __name__ == "__main__":
    unittest.main()
