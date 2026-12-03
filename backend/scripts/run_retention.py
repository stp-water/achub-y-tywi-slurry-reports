"""Run the clean-up job once (schedule it daily on the host).

Does nothing unless RETENTION_ENABLED=true. Usage: python -m scripts.run_retention
"""
from app.db import init_db, make_engine
from app.services import retention
from app.settings import Settings

if __name__ == "__main__":
    s = Settings()
    with init_db(make_engine(s.database_url))() as db:
        print(retention.run(db, s))
