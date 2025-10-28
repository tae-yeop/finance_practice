import time
import datetime
import numpy as np

FORMAT_DATE = "%Y%m%d"
FORMAT_DATETIME = "%Y%m%d%H%M%S"


def get_today_str():
    """
    20250306 처럼 출력
    """
    today = datetime.datetime.combine(
        datetime.date.today(), datetime.datetime.min.time())
    today_str = today.strftime('%Y%m%d')
    return today_str


def get_time_str():
    """
    20250306123456 처럼 출력
    """
    return datetime.datetime.fromtimestamp(
        int(time.time())).strftime(FORMAT_DATETIME)


def sigmoid(x):
    x = max(min(x, 10), -10)
    return 1. / (1. + np.exp(-x))


if __name__ == "__main__":
    print(get_today_str())
    print(get_time_str())
    print(sigmoid(10))
    print(sigmoid(-10))
    print(sigmoid(0))

