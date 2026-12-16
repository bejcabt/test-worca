import contextlib
import importlib.util
import io
import os
import re
import runpy
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "src" / "_01_test" / "today_date.py"
CURRENT_TIME_SCRIPT = ROOT / "src" / "_01_test" / "current_time.py"
VIETNAM = ZoneInfo("Asia/Ho_Chi_Minh")
DATE_PATTERN = r"\A\d{2}-\d{2}-\d{4}\Z"

sys.path.insert(0, str(ROOT / "tests"))
from _pps_env import ensure_pps_importable, pps_env  # noqa: E402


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


def _load():
    ensure_pps_importable()
    return runpy.run_path(str(SCRIPT), run_name="not_main")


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


class TodayDateInProcessTests(unittest.TestCase):
    def test_importing_module_does_not_print(self):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            _load()
        self.assertEqual(buf.getvalue(), "")

    def test_format_today_converts_across_midnight(self):
        fmt = _load()["format_today"]
        cases = [
            (datetime(2026, 12, 16, 18, 30, tzinfo=timezone.utc), "17-12-2026"),
            (datetime(2026, 12, 16, 16, 59, tzinfo=timezone.utc), "16-12-2026"),
            (datetime(2026, 12, 16, 17, 0, tzinfo=timezone.utc), "17-12-2026"),
        ]
        for now, expected in cases:
            with self.subTest(now=now.isoformat()):
                self.assertEqual(fmt(now), expected)

    def test_format_today_zero_pads(self):
        fmt = _load()["format_today"]
        self.assertEqual(fmt(datetime(2026, 1, 5, 12, tzinfo=VIETNAM)), "05-01-2026")

    def test_format_today_rejects_naive_datetime(self):
        fmt = _load()["format_today"]
        with self.assertRaises(ValueError):
            fmt(datetime(2026, 1, 5, 12))

    def test_timezone_matches_current_time_zone(self):
        self.assertEqual(_load()["TIMEZONE"].key, "Asia/Ho_Chi_Minh")
        self.assertIn("Asia/Ho_Chi_Minh", CURRENT_TIME_SCRIPT.read_text())

    def test_main_reports_error_via_pps_logger(self):
        ensure_pps_importable()
        spec = importlib.util.spec_from_file_location("td_live", SCRIPT)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        with mock.patch.object(
            mod, "format_today", side_effect=RuntimeError("boom")
        ), mock.patch.object(mod, "logger") as fake:
            with self.assertRaises(SystemExit) as ctx:
                mod.main()
        self.assertEqual(ctx.exception.code, 1)
        self.assertEqual(fake.Logger.call_args.kwargs.get("no_stdout"), False)
        calls = fake.Logger.return_value.method_calls
        self.assertEqual(len(calls), 1)
        self.assertIn("boom", str(calls[0]))


if __name__ == "__main__":
    unittest.main()
