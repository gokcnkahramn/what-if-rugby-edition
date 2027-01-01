"""Dates the way the fixture lists write them: YYYYMMDD."""

from __future__ import annotations

from datetime import date, datetime, timedelta

A_WEEK = 7


def days_after(day: str, days: int) -> str:
    return f"{_read(day) + timedelta(days=days):%Y%m%d}"


def days_between(earlier: str, later: str) -> int:
    return (_read(later) - _read(earlier)).days


def years_after(day: str, years: int) -> str:
    """About the same day so many years later, on the same day of the week."""
    later = _read(day)
    target = later.replace(year=later.year + years, day=min(later.day, 28) if later.month == 2 else later.day)
    off = (later.weekday() - target.weekday() + 3) % 7 - 3
    return f"{target + timedelta(days=off):%Y%m%d}"


def _read(day: str) -> date:
    return datetime.strptime(day, "%Y%m%d").date()
