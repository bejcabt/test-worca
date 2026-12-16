from datetime import datetime
from zoneinfo import ZoneInfo


def main() -> None:
    print(datetime.now(ZoneInfo("Asia/Ho_Chi_Minh")).strftime("%H:%M:%S"))


if __name__ == "__main__":
    main()
