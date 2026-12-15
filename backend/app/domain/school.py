"""Age group from a birth date, by the Japanese school year.

Children born from April 2 to April 1 of the next year are in the same grade, and a
grade's school year starts on April 1. The group is worked out from today's date on
every read and never stored, so it moves up by itself each April.
"""

from datetime import date

from app.domain.enums import AgeGroup

# Age on April 1 of the school year: 12–14 is 中学1–3年, 15–17 is 高校1–3年. Everyone
# older is past high-school age, and Japan's age of majority is 18.
_HIGH_SCHOOL_AGES = range(15, 18)


def school_year_start(today: date) -> date:
    year = today.year if (today.month, today.day) >= (4, 1) else today.year - 1
    return date(year, 4, 1)


def age_group(birth_date: date | None, today: date | None = None) -> AgeGroup:
    if birth_date is None:
        # Only a deleted account has no birth date; it is shown without a minor's tag.
        return AgeGroup.ADULT
    april_1 = school_year_start(today or date.today())
    # Born on April 1: legally a year older that day, so in the older grade.
    had_birthday = (april_1.month, april_1.day) >= (birth_date.month, birth_date.day)
    age = april_1.year - birth_date.year - (0 if had_birthday else 1)
    if age >= _HIGH_SCHOOL_AGES.stop:
        return AgeGroup.ADULT
    if age in _HIGH_SCHOOL_AGES:
        return AgeGroup.HIGH_SCHOOL
    # Sign-up needs age 13, so nobody here is below junior-high age.
    return AgeGroup.JUNIOR_HIGH
