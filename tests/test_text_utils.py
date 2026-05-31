import datetime as dt

from siff_scheduler.text_utils import normalize_title, parse_local_time, parse_schedule_date, parse_target_date


def test_normalize_title_versions_and_separators():
    assert normalize_title("梦 (4K)") == "梦"
    assert normalize_title("巴里·林登 (4K)") == "巴里林登"
    assert normalize_title("香港四径大步走 (4K)") == "香港四径大步走"
    assert normalize_title("阿涅斯·瓦尔达短片精选集") == "瓦尔达短片精选集"


def test_date_parsing():
    assert parse_target_date("2025.6.13") == "2025-06-13"
    assert parse_schedule_date(2025, "6月13日") == dt.date(2025, 6, 13)


def test_cross_midnight_time():
    day = dt.date(2025, 6, 21)
    assert parse_local_time(day, "23:00") == dt.datetime(2025, 6, 21, 23, 0)
    assert parse_local_time(day, "05:12") == dt.datetime(2025, 6, 22, 5, 12)

