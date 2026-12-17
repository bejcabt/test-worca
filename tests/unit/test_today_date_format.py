import contextlib
import importlib.util
import io
import runpy
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "src" / "_01_test" / "today_date.py"
CURRENT_TIME_SCRIPT = ROOT / "src" / "_01_test" / "current_time.py"
VIETNAM = ZoneInfo("Asia/Ho_Chi_Minh")

sys.path.insert(0, str(ROOT / "tests" / "support"))
from _pps_env import ensure_pps_importable  # noqa: E402


def _load():
    ensure_pps_importable()
    return runpy.run_path(str(SCRIPT), run_name="not_main")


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
