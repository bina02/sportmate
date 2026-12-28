from sqlalchemy import Index, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models._types import Geography
from app.models.base import Base


class Municipality(Base):
    """One of Okinawa's 41 municipalities and its boundary, for finding a pin's area.

    Loaded once by migration 0032 from data/okinawa_municipalities.geojson (国土数値情報
    行政区域データ, simplified to about 10 m). Read-only at runtime.
    """

    __tablename__ = "municipalities"
    __table_args__ = (Index("ix_municipalities_boundary", "boundary", postgresql_using="gist"),)

    # 全国地方公共団体コード without the check digit, e.g. 47329 for 西原町.
    code: Mapped[str] = mapped_column(String(5), primary_key=True)
    # The same spelling as OKINAWA_MUNICIPALITIES, which games.area and users.home_area use.
    name: Mapped[str] = mapped_column(String(50), unique=True)
    boundary: Mapped[object] = mapped_column(Geography("MultiPolygon"))
