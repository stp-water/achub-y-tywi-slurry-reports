"""Checks on incoming data. Every field is validated on the server."""
import re
import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .i18n import all_sign_codes

_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class LatLng(Strict):
    lat: float = Field(ge=-90, le=90)
    lng: float = Field(ge=-180, le=180)


class Location(LatLng):
    source: Literal["gps", "pin"]
    accuracy_m: float | None = Field(default=None, ge=0, le=100_000)


class ReportIn(Strict):
    client_submission_id: uuid.UUID
    location: Location
    site_location: LatLng | None = None
    observed_at: datetime | None = None
    device_time: datetime | None = None
    signs: list[str] = Field(default_factory=list, max_length=12)
    still_happening: Literal["yes", "no", "not_sure"] | None = None
    comments: str | None = None

    @field_validator("signs")
    @classmethod
    def _signs(cls, v: list[str]) -> list[str]:
        allowed = set(all_sign_codes())
        if any(code not in allowed for code in v):
            raise ValueError("unknown sign code")
        if len(set(v)) != len(v):
            raise ValueError("repeated sign code")
        return v

    @field_validator("comments")
    @classmethod
    def _comments(cls, v: str | None) -> str | None:
        if v is None:
            return None
        v = _CONTROL.sub("", v).strip()
        return v or None


class StatusIn(Strict):
    status: Literal["new", "reviewed", "ignored"]


class LoginIn(Strict):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=256)


class NewAdminIn(Strict):
    username: str = Field(min_length=3, max_length=64, pattern=r"^[A-Za-z0-9._@-]+$")
    password: str = Field(max_length=256)


class AdminPatchIn(Strict):
    is_active: bool | None = None
    password: str | None = Field(default=None, max_length=256)


class OwnPasswordIn(Strict):
    current_password: str = Field(max_length=256)
    new_password: str = Field(max_length=256)


_MD = re.compile(r"^(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])$")


class ClosedPeriodIn(Strict):
    land: Literal["grassland", "tillage"]
    soil: Literal["sandy_or_shallow", "other"]
    start_md: str
    end_md: str
    regulation: str = Field(default="", max_length=80)

    @field_validator("start_md", "end_md")
    @classmethod
    def _md(cls, v: str) -> str:
        if not _MD.match(v):
            raise ValueError("use MM-DD")
        date(2024, int(v[:2]), int(v[3:]))  # 2024 is a leap year, so 02-29 is allowed
        return v


class ExemptionIn(Strict):
    year: int = Field(ge=2021, le=2100)
    start_date: date
    end_date: date
    note: str = Field(default="", max_length=1000)


class ClosedPeriodsIn(Strict):
    closed_periods: list[ClosedPeriodIn] = Field(max_length=50)
    exemptions: list[ExemptionIn] = Field(max_length=50)
