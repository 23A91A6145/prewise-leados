"""CLI entrypoint for running the simulated follow-up delivery worker locally."""

import json
import logging

from app.database import SessionLocal
from app.followups import deliver_pending_outbox


def run_worker_once() -> dict[str, object]:
    """Execute one bounded pass of the simulated outbox worker."""
    db = SessionLocal()
    try:
        summary = deliver_pending_outbox(db)
        return summary.model_dump()
    finally:
        db.close()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    result = run_worker_once()
    print(json.dumps(result, indent=2, default=str))
