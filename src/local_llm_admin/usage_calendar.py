"""Date validation shared by local and proxy reports."""

import re
from datetime import date, timedelta

MAX_RANGE_DAYS = 90
DEFAULT_RANGE_DAYS = 30
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def validate_range(start: str | None, end: str | None, today: date) -> tuple[date, date]:
    """ISO dates only, start <= end, at most 90 days. Defaults to the last 30 days."""

    def parse(s: str) -> date:
        if not _DATE_RE.fullmatch(s):
            raise ValueError("dates must be YYYY-MM-DD")
        return date.fromisoformat(s)

    to = parse(end) if end else today
    frm = parse(start) if start else to - timedelta(days=DEFAULT_RANGE_DAYS - 1)
    if frm > to:
        raise ValueError("from must not be after to")
    if (to - frm).days + 1 > MAX_RANGE_DAYS:
        raise ValueError(f"range is limited to {MAX_RANGE_DAYS} days")
    return frm, to
