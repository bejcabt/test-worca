import os
from datetime import datetime, timedelta
from pathlib import Path
import subprocess
import sys
import unittest
from zoneinfo import ZoneInfo


ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "src" / "_01_test" / "current_time.py"
VIETNAM = ZoneInfo("Asia/Ho_Chi_Minh")

sys.path.insert(0, str(ROOT / "tests" / "support"))
from _pps_env import pps_env  # noqa: E402


class CurrentTimeTests(unittest.TestCase):
    def test_output_is_vietnam_time_when_host_timezone_is_utc(self) -> None:
        start = datetime.now(VIETNAM)
        env = os.environ.copy()
        env["TZ"] = "UTC"
        env = pps_env(env)
        result = subprocess.run(
            [sys.executable, str(SCRIPT)],
            capture_output=True,
            text=True,
            env=env,
            check=False,
        )
        end = datetime.now(VIETNAM)

        self.assertEqual(result.returncode, 0, result.stderr)
        lines = result.stdout.splitlines()
        self.assertEqual(len(lines), 1, result.stdout)
        self.assertRegex(lines[0], r"\A\d{2}:\d{2}:\d{2}\Z")

        displayed_time = datetime.strptime(lines[0], "%H:%M:%S").time()
        start_bound = start.replace(microsecond=0)
        end_bound = end.replace(microsecond=0)
        candidate_dates = (start.date(), start.date() + timedelta(days=1))
        displayed_datetimes = (
            datetime.combine(date, displayed_time, tzinfo=VIETNAM)
            for date in candidate_dates
        )
        self.assertTrue(
            any(
                start_bound <= displayed <= end_bound
                for displayed in displayed_datetimes
            ),
            f"{lines[0]} was not between {start_bound} and {end_bound}",
        )


if __name__ == "__main__":
    unittest.main()
