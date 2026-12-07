from __future__ import annotations

from datetime import date

import pytest

from uk_statutory_rag import (
    extract_requested_window_days,
    is_chunk_within_window,
    strip_time_window,
)

SECTION_138A = (
    "As a result of section 138A of the Act (Modification or waiver of rules) "
    "the FCA has power to do what? any updates"
)


@pytest.mark.parametrize(
    ("query", "expected_days"),
    [
        ("Changes published in the last 30 days for operational resilience", 30),
        ("FCA notices from the past 2 weeks", 14),
        ("Updates in the previous 3 months", 90),
        ("Give me answer in the last 10 years", 3650),
        ("Rules amended in the past 2 years", 730),
        ("Changes in the last month", 30),
        ("Updates in the last year", 365),
        ("What are the baseline Consumer Duty rules?", None),
        (f"{SECTION_138A} in the last 2 years?", 730),
        (f"{SECTION_138A} in the last 1 year?", 365),
        (f"{SECTION_138A} in the last 1 days?", 1),
        (f"{SECTION_138A} since yesterday?", 1),
        ("What did the FCA publish yesterday", 1),
        ("Updates in the past two months", 60),
        ("Anything in the last couple of weeks", 14),
        ("Notices from the last 48 hours", 2),
        ("What changed 3 days ago", 3),
        ("Updates this week", 7),
        ("Changes this quarter", 90),
        ("What was published today", 0),
        ("What is the current rule today", None),
        ("Updates in the last 0 days", None),
    ],
)
def test_extract_requested_window_days(query: str, expected_days: int | None) -> None:
    assert extract_requested_window_days(query) == expected_days


def test_is_chunk_within_window_marks_fresh_and_stale_chunks() -> None:
    ref_date = date(2026, 11, 1)
    query = "What changed in the last 30 days?"

    assert (
        is_chunk_within_window(
            publication_date=date(2026, 10, 20),
            query=query,
            reference_date=ref_date,
        )
        is True
    )
    assert (
        is_chunk_within_window(
            publication_date=date(2026, 5, 10),
            query=query,
            reference_date=ref_date,
        )
        is False
    )
    assert (
        is_chunk_within_window(
            publication_date=None,
            query=query,
            reference_date=ref_date,
        )
        is False
    )


@pytest.mark.parametrize(
    "window",
    [
        "in the last 2 years?",
        "in the last 1 year?",
        "in the last 1 days?",
        "since yesterday?",
        "in the past two months?",
        "this week?",
        "over the last 24 hours?",
    ],
)
def test_strip_time_window_gives_same_question_for_every_window(window: str) -> None:
    assert strip_time_window(f"{SECTION_138A} {window}") == f"{SECTION_138A}?"


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        (
            "What are the baseline Consumer Duty rules?",
            "What are the baseline Consumer Duty rules?",
        ),
        (
            "What changed in the last 30 days for operational resilience?",
            "What changed for operational resilience?",
        ),
        ("What is the current rule today?", "What is the current rule today?"),
        ("last 30 days", "last 30 days"),
    ],
)
def test_strip_time_window_edge_cases(query: str, expected: str) -> None:
    assert strip_time_window(query) == expected


@pytest.mark.parametrize("age_days", [0, 1, 2, 100, 365, 366, 400, 730, 731, 2000])
def test_wider_window_never_excludes_what_a_narrower_one_includes(age_days: int) -> None:
    ref_date = date(2026, 11, 17)
    published = date.fromordinal(ref_date.toordinal() - age_days)

    def within(window: str) -> bool:
        return is_chunk_within_window(
            published, f"{SECTION_138A} {window}", reference_date=ref_date
        )

    one_day = within("in the last 1 days?")
    yesterday = within("since yesterday?")
    one_year = within("in the last 1 year?")
    two_years = within("in the last 2 years?")

    assert one_day == yesterday == (age_days <= 1)
    assert one_year == (age_days <= 365)
    assert two_years == (age_days <= 730)
    assert not one_day or one_year
    assert not one_year or two_years


@pytest.mark.parametrize(
    ("query", "expected_days"),
    [
        (f"{SECTION_138A} last friday?", 4),
        (f"{SECTION_138A} since last Friday?", 4),
        (f"{SECTION_138A} on Friday?", 4),
        (f"{SECTION_138A} since Monday?", 1),
        (f"{SECTION_138A} last Tuesday?", 7),
        (f"{SECTION_138A} last weekend?", 3),
        (f"{SECTION_138A} since March?", 261),
        (f"{SECTION_138A} since December?", 351),
        (f"{SECTION_138A} since the start of March 2025?", 626),
        (f"{SECTION_138A} since 2025?", 685),
        ("Does the Friday deadline rule apply?", None),
    ],
)
def test_calendar_phrasing_resolves_against_reference_date(
    query: str, expected_days: int | None
) -> None:
    ref_date = date(2026, 11, 17)
    assert extract_requested_window_days(query, ref_date) == expected_days
    if expected_days is not None:
        assert strip_time_window(query) == f"{SECTION_138A}?"
        published = date.fromordinal(ref_date.toordinal() - expected_days)
        assert is_chunk_within_window(published, query, reference_date=ref_date)
        earlier = date.fromordinal(published.toordinal() - 1)
        assert not is_chunk_within_window(earlier, query, reference_date=ref_date)
