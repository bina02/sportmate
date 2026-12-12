from fastapi import APIRouter
from sqlalchemy import text

from app.api.deps import RedisDep, SessionDep
from app.schemas.health import HealthRead

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthRead)
async def health(session: SessionDep, redis: RedisDep) -> HealthRead:
    try:
        await session.execute(text("SELECT 1"))
        database_ok = True
    except Exception:
        database_ok = False
    try:
        redis_ok = bool(await redis.ping())
    except Exception:
        redis_ok = False
    status = "ok" if database_ok and redis_ok else "degraded"
    return HealthRead(status=status, database=database_ok, redis=redis_ok)
