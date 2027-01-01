"""Start the API after applying migrations. Used by the shell-free runtime image."""

from __future__ import annotations

import os

import uvicorn
from alembic import command
from alembic.config import Config


def main() -> None:
    config = Config(os.path.join(os.path.dirname(__file__), "..", "alembic.ini"))
    command.upgrade(config, "head")
    from app.db import SessionLocal
    from app.services.candidate_graph import backfill_candidate_graphs
    from app.services.profile_migrate import migrate_profiles

    db = SessionLocal()
    try:
        migrate_profiles(db)
        backfill_candidate_graphs(db)
    finally:
        db.close()
    # The container network reaches the API on every interface.
    uvicorn.run("app.main:app", host="0.0.0.0", port=8000)  # nosec B104


if __name__ == "__main__":
    main()
