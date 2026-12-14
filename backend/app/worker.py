"""Background worker: jobs that run on the clock instead of on a request.

Run with `python -m app.worker`. Every job is idempotent and safe to run from several
workers at once, so the process can simply be restarted or scaled.
"""

import asyncio
import logging

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.repositories.game_repository import GameRepository
from app.repositories.participation_repository import ParticipationRepository
from app.services.game_lifecycle_service import GameLifecycleService
from app.services.notifications import LogNotifier

logger = logging.getLogger(__name__)


async def run_once() -> None:
    async with SessionLocal() as session:
        service = GameLifecycleService(
            session, GameRepository(session), ParticipationRepository(session), LogNotifier()
        )
        cancelled = await service.cancel_underfilled_games()
    if cancelled:
        logger.info("cancelled %d game(s) below their minimum: %s", len(cancelled), cancelled)


async def run_forever(interval_seconds: float) -> None:
    logger.info("worker started, running every %ss", interval_seconds)
    while True:
        try:
            await run_once()
        except Exception:
            # Keep the loop alive through a database restart; the next run catches up.
            logger.exception("worker run failed")
        await asyncio.sleep(interval_seconds)


def main() -> None:
    settings = get_settings()
    logging.basicConfig(level=settings.log_level)
    asyncio.run(run_forever(settings.worker_interval_seconds))


if __name__ == "__main__":
    main()
