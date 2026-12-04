"""Automatic closed-period flag (decision 7: automatic date flag).

Members of the public cannot see the soil or land type, so the flag only ever
says "may be in a closed period". It never says "illegal".
"""
from datetime import date

from ..i18n import load


def _md(d: date) -> str:
    return f"{d.month:02d}-{d.day:02d}"


def in_period(day: date, start_md: str, end_md: str) -> bool:
    """True if day falls between start and end (inclusive), allowing periods
    that cross the new year, such as 15 Oct to 15 Jan."""
    md = _md(day)
    if start_md <= end_md:
        return start_md <= md <= end_md
    return md >= start_md or md <= end_md


def closed_period_flag(day: date, closed_periods, exemptions) -> dict:
    t = load("en")["flags"]
    matches = [
        {"land": p.land, "soil": p.soil, "from": p.start_md, "to": p.end_md}
        for p in closed_periods if in_period(day, p.start_md, p.end_md)
    ]
    exemption = next(
        ({"year": e.year, "from": e.start_date.isoformat(), "to": e.end_date.isoformat(), "note": e.note}
         for e in exemptions if e.start_date <= day <= e.end_date),
        None,
    )
    text = None
    if matches:
        text = t["closed_period"]
        if exemption:
            text += f" {t['exemption']} {exemption['note']}"
    return {"closed_period": {"may_apply": bool(matches), "date_checked": day.isoformat(),
                              "matches": matches, "exemption": exemption, "text": text}}


def describe_match(m: dict) -> str:
    t = load("en")["flags"]
    return f"{t['land'][m['land']]}, {t['soil'][m['soil']]} ({m['from']} to {m['to']})"
