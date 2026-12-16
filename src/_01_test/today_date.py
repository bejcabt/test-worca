from datetime import datetime
from zoneinfo import ZoneInfo

TIMEZONE = ZoneInfo("Asia/Ho_Chi_Minh")
DATE_FORMAT = "%d-%m-%Y"


def format_today(now: datetime) -> str:
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("now must be timezone-aware")
    return now.astimezone(TIMEZONE).strftime(DATE_FORMAT)


def main() -> None:
    print(format_today(datetime.now(TIMEZONE)))


if __name__ == "__main__":
    main()
