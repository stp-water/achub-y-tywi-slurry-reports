"""Database tables. See docs/data-model.md for the plain-English description."""
import uuid
from datetime import date, datetime

from sqlalchemy import JSON, Boolean, Date, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def new_id() -> str:
    return str(uuid.uuid4())


class Base(DeclarativeBase):
    pass


class MergeGroup(Base):
    __tablename__ = "merge_groups"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    created_at: Mapped[datetime] = mapped_column(DateTime)


class Report(Base):
    __tablename__ = "reports"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    reference: Mapped[str] = mapped_column(String(16), unique=True, index=True)
    client_submission_id: Mapped[str] = mapped_column(String(36), unique=True, index=True)
    received_at: Mapped[datetime] = mapped_column(DateTime, index=True)
    observed_at: Mapped[datetime | None] = mapped_column(DateTime)
    device_time: Mapped[datetime | None] = mapped_column(DateTime)
    event_time: Mapped[datetime] = mapped_column(DateTime, index=True)

    lat: Mapped[float] = mapped_column(Float)
    lng: Mapped[float] = mapped_column(Float)
    location_source: Mapped[str] = mapped_column(String(8))
    accuracy_m: Mapped[float | None] = mapped_column(Float)
    site_lat: Mapped[float | None] = mapped_column(Float)
    site_lng: Mapped[float | None] = mapped_column(Float)

    still_happening: Mapped[str | None] = mapped_column(String(10))
    comments: Mapped[str | None] = mapped_column(Text)

    status: Mapped[str] = mapped_column(String(10), default="new", index=True)
    status_changed_at: Mapped[datetime | None] = mapped_column(DateTime)
    status_changed_by: Mapped[str | None] = mapped_column(String(64))

    weather_status: Mapped[str] = mapped_column(String(16), default="pending")
    weather_json: Mapped[dict | None] = mapped_column(JSON)
    river_level_status: Mapped[str] = mapped_column(String(16), default="pending")
    river_level_json: Mapped[dict | None] = mapped_column(JSON)

    place_status: Mapped[str] = mapped_column(String(16), default="pending")
    grid_ref: Mapped[str | None] = mapped_column(String(20))
    operational_catchment: Mapped[str | None] = mapped_column(String(120))
    water_body_id: Mapped[str | None] = mapped_column(String(40))
    water_body_name: Mapped[str | None] = mapped_column(String(120))
    watercourse_name: Mapped[str | None] = mapped_column(String(120))
    os_river_id: Mapped[str | None] = mapped_column(String(60))
    watercourse_distance_m: Mapped[float | None] = mapped_column(Float)

    flags_json: Mapped[dict | None] = mapped_column(JSON)
    merge_group_id: Mapped[str | None] = mapped_column(ForeignKey("merge_groups.id"), index=True)
    email_status: Mapped[str] = mapped_column(String(10), default="pending")
    personal_data_cleared_at: Mapped[datetime | None] = mapped_column(DateTime)

    signs: Mapped[list["ReportSign"]] = relationship(back_populates="report", cascade="all, delete-orphan", lazy="selectin")
    photos: Mapped[list["Photo"]] = relationship(back_populates="report", cascade="all, delete-orphan", lazy="selectin")

    @property
    def sign_codes(self) -> list[str]:
        return sorted(s.code for s in self.signs)


class ReportSign(Base):
    __tablename__ = "report_signs"
    __table_args__ = (UniqueConstraint("report_id", "code"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    report_id: Mapped[str] = mapped_column(ForeignKey("reports.id", ondelete="CASCADE"), index=True)
    code: Mapped[str] = mapped_column(String(4), index=True)
    report: Mapped[Report] = relationship(back_populates="signs")


class Photo(Base):
    __tablename__ = "photos"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    report_id: Mapped[str] = mapped_column(ForeignKey("reports.id", ondelete="CASCADE"), index=True)
    file_name: Mapped[str] = mapped_column(String(80))
    width: Mapped[int] = mapped_column(Integer)
    height: Mapped[int] = mapped_column(Integer)
    size_bytes: Mapped[int] = mapped_column(Integer)
    sha256: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime)
    report: Mapped[Report] = relationship(back_populates="photos")


class ClosedPeriod(Base):
    __tablename__ = "closed_periods"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    land: Mapped[str] = mapped_column(String(12))
    soil: Mapped[str] = mapped_column(String(20))
    start_md: Mapped[str] = mapped_column(String(5))
    end_md: Mapped[str] = mapped_column(String(5))
    regulation: Mapped[str] = mapped_column(String(80), default="")


class Exemption(Base):
    __tablename__ = "exemptions"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    year: Mapped[int] = mapped_column(Integer)
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date] = mapped_column(Date)
    note: Mapped[str] = mapped_column(Text, default="")


class Admin(Base):
    __tablename__ = "admins"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime)


class AdminSession(Base):
    __tablename__ = "sessions"
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    admin_id: Mapped[int] = mapped_column(ForeignKey("admins.id", ondelete="CASCADE"), index=True)
    csrf_token: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime)
    expires_at: Mapped[datetime] = mapped_column(DateTime)
