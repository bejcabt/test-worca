import sys
from datetime import datetime
from zoneinfo import ZoneInfo

from pps._core import logger

TIMEZONE = ZoneInfo("Asia/Ho_Chi_Minh")
DATE_FORMAT = "%d-%m-%Y"


def format_today(now: datetime) -> str:
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("now must be timezone-aware")
    return now.astimezone(TIMEZONE).strftime(DATE_FORMAT)


def main() -> None:
    try:
        print(format_today(datetime.now(TIMEZONE)))
    except Exception as exc:
        logger.Logger(no_stdout=False, no_log=True).error(str(exc))
        sys.exit(1)


if __name__ == "__main__":
    main()
