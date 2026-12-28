from enum import StrEnum

from sqlalchemy import Enum, TextClause, text
from sqlalchemy.types import UserDefinedType


def pg_enum(enum_cls: type[StrEnum], name: str) -> Enum:
    """Store a StrEnum as a native PostgreSQL enum, using the member values."""
    return Enum(
        enum_cls,
        name=name,
        values_callable=lambda members: [member.value for member in members],
        validate_strings=True,
    )


def geography_point(lng_column: str, lat_column: str) -> TextClause:
    """Expression for a PostGIS geography point, used by GiST indexes on lng/lat columns."""
    return text(f"(ST_SetSRID(ST_MakePoint({lng_column}, {lat_column}), 4326)::geography)")


class Geography(UserDefinedType):
    """PostGIS `geography`: bare for casts in queries, `Geography("MultiPolygon")` for a column."""

    cache_ok = True

    def __init__(self, shape: str | None = None) -> None:
        self.shape = shape

    def get_col_spec(self, **kw: object) -> str:
        return f"geography({self.shape},4326)" if self.shape else "geography"
