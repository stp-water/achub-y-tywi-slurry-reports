"""Database connection and first-time set-up (tables + default closed periods)."""
from datetime import date

from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import sessionmaker

from .models import Base, ClosedPeriod, Exemption

# Seeded from SI 2021/77 reg. 18 (checked on legislation.gov.uk, 3 Dec 2026).
DEFAULT_CLOSED_PERIODS = [
    ("grassland", "sandy_or_shallow", "09-01", "12-31"),
    ("grassland", "other", "10-15", "01-15"),
    ("tillage", "sandy_or_shallow", "08-01", "12-31"),
    ("tillage", "other", "10-01", "01-31"),
]
# Seeded from SI 2021/77 reg. 18A, inserted by SI 2026/121 (checked 3 Dec 2026).
DEFAULT_EXEMPTIONS = [
    (2026, date(2026, 10, 15), date(2026, 11, 15),
     "Reg. 18A (SI 2026/121): all soils and crops; max 30 m³/ha at any one time; "
     "at least 3 weeks between spreadings; does not apply to poultry manure."),
]


def make_engine(database_url: str):
    connect_args = {"check_same_thread": False} if database_url.startswith("sqlite") else {}
    engine = create_engine(database_url, connect_args=connect_args)
    if database_url.startswith("sqlite"):
        @event.listens_for(engine, "connect")
        def _sqlite_pragmas(dbapi_conn, _record):
            cur = dbapi_conn.cursor()
            cur.execute("PRAGMA foreign_keys=ON")
            cur.execute("PRAGMA journal_mode=WAL")
            cur.close()
    return engine


def init_db(engine) -> sessionmaker:
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)
    with SessionLocal() as db:
        if db.scalar(select(ClosedPeriod).limit(1)) is None:
            for land, soil, start, end in DEFAULT_CLOSED_PERIODS:
                db.add(ClosedPeriod(land=land, soil=soil, start_md=start, end_md=end, regulation="SI 2021/77 reg. 18"))
            for year, start, end, note in DEFAULT_EXEMPTIONS:
                db.add(Exemption(year=year, start_date=start, end_date=end, note=note))
            db.commit()
    return SessionLocal
