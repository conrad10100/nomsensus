from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints, field_validator

from app.places.models import Restaurant, SearchFilters
from app.voting.scoring import MAX_PICKS, Result

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=30)]


class Participant(BaseModel):
    id: str
    name: str
    has_voted: bool


class RoomState(BaseModel):
    """Everything a client needs to render a room. Ballot contents stay private."""

    code: str
    status: Literal["voting", "closed"]
    min_votes: int
    filters: SearchFilters
    restaurants: list[Restaurant]
    participants: list[Participant]
    results: list[Result] | None = None


class CreateRoomRequest(BaseModel):
    host_name: Name
    filters: SearchFilters


class JoinRoomRequest(BaseModel):
    name: Name


class JoinRoomResponse(BaseModel):
    participant_id: str
    # Secret for this participant only; required to submit a ballot.
    token: str
    room: RoomState


class CreateRoomResponse(JoinRoomResponse):
    host_token: str


class BallotRequest(BaseModel):
    token: str
    picks: list[str] = Field(min_length=1, max_length=MAX_PICKS)

    @field_validator("picks")
    @classmethod
    def unique(cls, v: list[str]) -> list[str]:
        if len(set(v)) != len(v):
            raise ValueError("picks must be unique")
        return v


class CloseRoomRequest(BaseModel):
    host_token: str
