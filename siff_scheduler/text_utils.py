from __future__ import annotations

import datetime as dt
import re


VERSION_RE = re.compile(
    r"\s*[（(][^）)]*(?:4K|IMAX|杜比|CINITY|修复|加长版|方言|版)[^）)]*[）)]\s*",
    re.IGNORECASE,
)


def normalize_title(title: str) -> str:
    value = title.strip().replace("\ufeff", "")
    value = VERSION_RE.sub("", value)
    value = value.replace("·", "")
    value = re.sub(r"^阿涅斯瓦尔达", "瓦尔达", value)
    value = re.sub(r"\s+", "", value)
    return value


def normalize_venue_name(name: str) -> str:
    return re.sub(r"\s+", "", name.strip())


def parse_target_date(value: str) -> str:
    match = re.fullmatch(r"(\d{4})\.(\d{1,2})\.(\d{1,2})", value.strip())
    if not match:
        raise ValueError(f"Invalid target date: {value}")
    year, month, day = map(int, match.groups())
    return dt.date(year, month, day).isoformat()


def parse_schedule_date(year: int, value: str) -> dt.date:
    match = re.fullmatch(r"\s*(\d{1,2})月(\d{1,2})日\s*", value)
    if not match:
        raise ValueError(f"Invalid schedule date: {value}")
    month, day = map(int, match.groups())
    return dt.date(year, month, day)


def parse_local_time(screening_date: dt.date, value: str) -> dt.datetime:
    match = re.fullmatch(r"\s*(\d{1,2}):(\d{2})\s*", value)
    if not match:
        raise ValueError(f"Invalid local time: {value}")
    hour, minute = map(int, match.groups())
    timestamp = dt.datetime.combine(screening_date, dt.time(hour, minute))
    if hour < 6:
        timestamp += dt.timedelta(days=1)
    return timestamp


def iso_now() -> str:
    return dt.datetime.now().replace(microsecond=0).isoformat()

