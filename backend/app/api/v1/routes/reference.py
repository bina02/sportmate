"""Reference data the sign-up and profile screens offer as choices."""

from fastapi import APIRouter

from app.api.deps import UserServiceDep
from app.domain.areas import OKINAWA_MUNICIPALITIES
from app.schemas.sport import SportRead

router = APIRouter(tags=["reference"])


@router.get("/sports", response_model=list[SportRead])
async def list_sports(service: UserServiceDep) -> list[SportRead]:
    return [SportRead.model_validate(s) for s in await service.list_sports()]


@router.get("/areas", response_model=list[str])
async def list_areas() -> list[str]:
    """Okinawa municipalities accepted as a home area."""
    return list(OKINAWA_MUNICIPALITIES)
