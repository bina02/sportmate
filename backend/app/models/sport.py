from sqlalchemy import Boolean, SmallInteger, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class Sport(Base):
    __tablename__ = "sports"

    id: Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    code: Mapped[str] = mapped_column(String(30), unique=True)
    name: Mapped[str] = mapped_column(String(50))
    default_capacity: Mapped[int] = mapped_column(SmallInteger)
    min_players: Mapped[int] = mapped_column(SmallInteger)
    # Shown as a button on the game form; the others are found by search.
    featured: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
