from datetime import date

import pytest

from app.domain.enums import AgeGroup
from app.domain.school import age_group, school_year_start
from tests.conftest import bearer


@pytest.mark.parametrize(
    ("today", "start"),
    [
        (date(2026, 3, 31), date(2025, 4, 1)),
        (date(2026, 4, 1), date(2026, 4, 1)),
        (date(2026, 12, 15), date(2026, 4, 1)),
    ],
)
def test_school_year_starts_on_april_1(today, start):
    assert school_year_start(today) == start


@pytest.mark.parametrize(
    ("birth_date", "group"),
    [
        # School year 2026 (April 2026 – March 2027).
        (date(2014, 4, 1), AgeGroup.JUNIOR_HIGH),  # 中1: April 1 joins the older grade
        (date(2011, 4, 2), AgeGroup.JUNIOR_HIGH),  # 中3
        (date(2011, 4, 1), AgeGroup.HIGH_SCHOOL),  # 高1
        (date(2008, 4, 2), AgeGroup.HIGH_SCHOOL),  # 高3, turns 18 during the year
        (date(2008, 4, 1), AgeGroup.ADULT),  # graduated in March 2026
        (date(1990, 6, 1), AgeGroup.ADULT),
    ],
)
def test_age_group_follows_the_japanese_school_year(birth_date, group):
    assert age_group(birth_date, today=date(2026, 12, 15)) == group


def test_age_group_moves_up_in_april_without_any_update():
    born = date(2010, 9, 1)  # 中3 in school year 2025
    assert age_group(born, today=date(2026, 3, 31)) == AgeGroup.JUNIOR_HIGH
    assert age_group(born, today=date(2026, 4, 1)) == AgeGroup.HIGH_SCHOOL


async def test_profile_shows_age_group_and_ignores_a_sent_student_type(client, signup):
    account = await signup(birth_date="2010-08-01", student_type="UNIVERSITY")
    me = account["user"]
    assert "student_type" not in me
    assert me["age_group"] == age_group(date(2010, 8, 1))

    r = await client.patch(
        "/api/v1/users/me",
        headers=bearer(account["access_token"]),
        json={"student_type": "UNIVERSITY"},
    )
    assert r.status_code == 200
    assert r.json()["age_group"] == me["age_group"]
