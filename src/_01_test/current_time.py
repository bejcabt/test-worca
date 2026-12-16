import sys
from datetime import datetime
from zoneinfo import ZoneInfo

from pps._core import logger


def main() -> None:
    try:
        print(datetime.now(ZoneInfo("Asia/Ho_Chi_Minh")).strftime("%H:%M:%S"))
    except Exception as exc:
        logger.Logger(no_stdout=False, no_log=True).error(str(exc))
        sys.exit(1)


if __name__ == "__main__":
    main()
