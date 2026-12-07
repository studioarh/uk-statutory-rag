from __future__ import annotations

import math
import re
from datetime import date, datetime
from typing import Final

_UNIT_DAYS: Final[dict[str, int]] = {
    "day": 1,
    "week": 7,
    "fortnight": 14,
    "month": 30,
    "quarter": 90,
    "year": 365,
    "yr": 365,
}

_WORD_NUMBERS: Final[dict[str, int]] = {
    "a": 1,
    "an": 1,
    "one": 1,
    "two": 2,
    "couple": 2,
    "three": 3,
    "few": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
    "eleven": 11,
    "twelve": 12,
}

_WORD_ALT: Final[str] = "|".join(_WORD_NUMBERS)

_WINDOW_PATTERN: Final[re.Pattern[str]] = re.compile(
    r"\b(?:last|past|previous)\s+(?:(\d{1,3})\s+)?(day|days|week|weeks|month|months|year|years|yr|yrs)\b",
    re.IGNORECASE,
)

_YESTERDAY_PATTERN: Final[re.Pattern[str]] = re.compile(r"\byesterday\b", re.IGNORECASE)

_HOURS_PATTERN: Final[re.Pattern[str]] = re.compile(
    r"\b(?:last|past|previous)\s+(\d{1,3})\s*(?:hours?|hrs?)\b",
    re.IGNORECASE,
)

_WORD_QUANTITY_PATTERN: Final[re.Pattern[str]] = re.compile(
    rf"\b(?:last|past|previous)\s+({_WORD_ALT})\s+(?:of\s+)?(days?|weeks?|months?|years?)\b",
    re.IGNORECASE,
)

_AGO_PATTERN: Final[re.Pattern[str]] = re.compile(
    rf"\b(?:(\d{{1,3}})|({_WORD_ALT}))\s+(?:of\s+)?(days?|weeks?|months?|years?)\s+ago\b",
    re.IGNORECASE,
)

_NAMED_PERIOD_PATTERN: Final[re.Pattern[str]] = re.compile(
    r"\b(?:this|last|past|previous)\s+(week|fortnight|month|quarter|year)\b",
    re.IGNORECASE,
)

# "today" on its own usually means "currently", so it only counts as a window
# when the question is clearly about something published today.
_TODAY_PATTERN: Final[re.Pattern[str]] = re.compile(
    r"\b(?:published|issued|released|announced|updated|changed|changes|new|news)\b[^.?!]*\btoday\b"
    r"|\btoday'?s\s+(?:publications?|updates?|changes|announcements?|news)\b",
    re.IGNORECASE,
)

_WEEKDAYS: Final[dict[str, int]] = {
    "monday": 0,
    "tuesday": 1,
    "wednesday": 2,
    "thursday": 3,
    "friday": 4,
    "saturday": 5,
    "weekend": 5,
    "sunday": 6,
}

_MONTHS: Final[dict[str, int]] = {
    "january": 1,
    "february": 2,
    "march": 3,
    "april": 4,
    "may": 5,
    "june": 6,
    "july": 7,
    "august": 8,
    "september": 9,
    "october": 10,
    "november": 11,
    "december": 12,
}

_QUALIFIER: Final[str] = r"(?:last|past|previous|this\s+past)"

# "last Friday", "since Monday", "on Friday", "last weekend". A bare weekday
# is not treated as a window.
_WEEKDAY_PATTERN: Final[re.Pattern[str]] = re.compile(
    rf"\b(?:(?:since|on|from)\s+(?:{_QUALIFIER}\s+)?|{_QUALIFIER}\s+)"
    rf"({'|'.join(_WEEKDAYS)})\b",
    re.IGNORECASE,
)

# "since March", "since the start of March 2026".
_SINCE_MONTH_PATTERN: Final[re.Pattern[str]] = re.compile(
    r"\bsince\s+(?:the\s+(?:start|beginning)\s+of\s+)?"
    rf"({'|'.join(_MONTHS)})(?:\s+((?:19|20)\d{{2}}))?\b",
    re.IGNORECASE,
)

# "since 2025", "since the start of 2025".
_SINCE_YEAR_PATTERN: Final[re.Pattern[str]] = re.compile(
    r"\bsince\s+(?:the\s+(?:start|beginning)\s+of\s+)?((?:19|20)\d{2})\b",
    re.IGNORECASE,
)

_TODAY_WORD: Final[re.Pattern[str]] = re.compile(r"\btoday(?:'s)?", re.IGNORECASE)

_LEADING_PREPOSITION: Final[re.Pattern[str]] = re.compile(
    r"(?:\b(?:in|within|over|during|for|from|since)\s+)?(?:\bthe\s+)?$",
    re.IGNORECASE,
)


def _unit_days(unit: str) -> int:
    key = unit.lower()
    if key not in _UNIT_DAYS:
        key = key.removesuffix("s")
    return _UNIT_DAYS.get(key, 1)


def _find_window(query: str, today: date | None = None) -> tuple[int, int, int] | None:
    """Locate a relative time window: (lookback days, phrase start, phrase end)."""
    today = today or date.today()

    match = _WINDOW_PATTERN.search(query)
    if match is not None:
        quantity = int(match.group(1)) if match.group(1) is not None else 1
        if quantity > 0:
            return quantity * _unit_days(match.group(2)), match.start(), match.end()

    match = _YESTERDAY_PATTERN.search(query)
    if match is not None:
        return 1, match.start(), match.end()

    match = _HOURS_PATTERN.search(query)
    if match is not None:
        return max(1, math.ceil(int(match.group(1)) / 24)), match.start(), match.end()

    match = _WORD_QUANTITY_PATTERN.search(query)
    if match is not None:
        quantity = _WORD_NUMBERS.get(match.group(1).lower(), 1)
        return quantity * _unit_days(match.group(2)), match.start(), match.end()

    match = _AGO_PATTERN.search(query)
    if match is not None:
        if match.group(1) is not None:
            quantity = int(match.group(1))
        else:
            quantity = _WORD_NUMBERS.get(match.group(2).lower(), 1)
        if quantity > 0:
            return quantity * _unit_days(match.group(3)), match.start(), match.end()

    match = _NAMED_PERIOD_PATTERN.search(query)
    if match is not None:
        return _unit_days(match.group(1)), match.start(), match.end()

    match = _WEEKDAY_PATTERN.search(query)
    if match is not None:
        # Most recent such day strictly before today ("last Friday" on a Friday is 7 days).
        days_back = (today.weekday() - _WEEKDAYS[match.group(1).lower()] - 1) % 7 + 1
        return days_back, match.start(), match.end()

    match = _SINCE_MONTH_PATTERN.search(query)
    if match is not None:
        month = _MONTHS[match.group(1).lower()]
        if match.group(2) is not None:
            year = int(match.group(2))
        else:
            year = today.year if month <= today.month else today.year - 1
        return max(0, (today - date(year, month, 1)).days), match.start(), match.end()

    match = _SINCE_YEAR_PATTERN.search(query)
    if match is not None:
        return max(0, (today - date(int(match.group(1)), 1, 1)).days), match.start(), match.end()

    match = _TODAY_PATTERN.search(query)
    if match is not None:
        word = _TODAY_WORD.search(query, match.start())
        if word is not None:
            return 0, word.start(), word.end()

    return None


def extract_requested_window_days(query: str, reference_date: date | None = None) -> int | None:
    """Extract an explicit lookback window in days from a user query."""
    window = _find_window(query, reference_date)
    return window[0] if window is not None else None


def strip_time_window(query: str) -> str:
    """Return the query without its relative time-window phrase.

    The window decides how evidence is labelled, never which evidence is
    relevant, so retrieval and generation see the same text regardless of
    the window size.
    """
    window = _find_window(query)
    if window is None:
        return query

    _, start, end = window
    prefix = query[:start]
    lead = _LEADING_PREPOSITION.search(prefix)
    if lead is not None:
        prefix = prefix[: lead.start()]

    stripped = f"{prefix} {query[end:]}"
    stripped = re.sub(r"\s+", " ", stripped)
    stripped = re.sub(r"\s+([,.;:?!])", r"\1", stripped)
    stripped = stripped.strip(" ,;:-")

    if not re.search(r"[A-Za-z0-9]", stripped):
        return query
    return stripped


def is_chunk_within_window(
    publication_date: date | datetime | str | None,
    query: str,
    reference_date: date | None = None,
    default_staleness_days: int = 365,
) -> bool:
    """Return True if chunk publication_date is within the query or default window.

    If publication_date is None, returns False so the chunk cannot masquerade
    as fresh evidence when a time window is requested.
    """
    if publication_date is None:
        return False

    if isinstance(publication_date, str):
        try:
            pub_date = date.fromisoformat(publication_date.strip()[:10])
        except ValueError:
            return False
    elif isinstance(publication_date, datetime):
        pub_date = publication_date.date()
    else:
        pub_date = publication_date

    effective_today = reference_date or date.today()
    requested_window = extract_requested_window_days(query, effective_today)
    threshold_days = requested_window if requested_window is not None else default_staleness_days

    age_days = max(0, (effective_today - pub_date).days)
    return age_days <= threshold_days
