import pytest
from sqlalchemy import select

from app.core.database import SessionLocal
from app.domain.areas import OKINAWA_MUNICIPALITIES
from app.models import Municipality

AREA_AT = "/api/v1/areas/at"


@pytest.mark.parametrize(
    ("lat", "lng", "area"),
    [
        pytest.param(26.2124, 127.6809, "那覇市", id="Naha city centre"),
        pytest.param(26.316, 127.757, "北谷町", id="American Village, on reclaimed land"),
        # North of 琉球大学 工学部, about 20 m from the 宜野湾市 boundary.
        pytest.param(26.256, 127.7655, "西原町", id="near a town boundary"),
        pytest.param(26.372, 127.142, "渡名喜村", id="a small island"),
        pytest.param(24.4675, 123.0045, "与那国町", id="the far west"),
    ],
)
async def test_area_at_names_the_municipality_the_pin_is_in(client, lat, lng, area):
    response = await client.get(AREA_AT, params={"lat": lat, "lng": lng})
    assert response.status_code == 200
    assert response.json() == {"area": area}


async def test_area_at_is_null_out_at_sea(client):
    response = await client.get(AREA_AT, params={"lat": 25.5, "lng": 126.0})
    assert response.json() == {"area": None}


async def test_area_at_rejects_a_point_outside_okinawa(client):
    response = await client.get(AREA_AT, params={"lat": 35.68, "lng": 139.76})
    assert response.status_code == 422


async def test_every_municipality_has_a_boundary():
    """The boundary file and the area list spell every town the same way."""
    async with SessionLocal() as session:
        names = set(await session.scalars(select(Municipality.name)))
    assert names == set(OKINAWA_MUNICIPALITIES)
