"""Requests and the short responses of the API."""

from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints

# REQ-21: a name the owner can read. Surrounding spaces are dropped: "a" and " a" are one name.
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]

# REQ-22: not blank, but otherwise kept as is: the exact string decides the variant (sha256).
UserId = Annotated[str, StringConstraints(pattern=r"\S")]


class VariantIn(BaseModel):
    name: Name
    weight: int = Field(ge=1, le=100)


class ExperimentCreate(BaseModel):
    name: Name
    variants: list[VariantIn]


class StoredVariant(BaseModel):
    """A variant as it was saved: the database may hold ones created before REQ-21."""

    name: str
    weight: int


class ExperimentOut(BaseModel):
    id: str
    name: str
    variants: list[StoredVariant]
    status: str


class ExperimentListItem(ExperimentOut):
    created_at: str
    users: int


class VariantOut(BaseModel):
    experiment_id: str
    user_id: str
    variant: str


class EventIn(BaseModel):
    experiment_id: str
    user_id: UserId
    event_type: Literal["conversion"]


class EventOut(BaseModel):
    status: str
