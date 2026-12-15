from pydantic import BaseModel, ConfigDict


class SportRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    code: str
    name: str
    default_capacity: int
    min_players: int
    featured: bool
