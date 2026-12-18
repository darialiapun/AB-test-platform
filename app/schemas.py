"""Requests and the short responses of the API."""

import unicodedata
from typing import Annotated, Any, Literal

from pydantic import AfterValidator, BaseModel, Field, StringConstraints

MAX_LENGTH = 200  # REQ-26: for names and user ids

CONTROL = {"Cc", "Zl", "Zp"}  # Unicode categories: control characters and line separators
VISIBLE = {"L", "N", "P", "S"}  # letters, numbers, punctuation, symbols


def readable(name: str) -> str:
    """Checked in code, not by `pattern`: many clients of /openapi.json cannot read such a regex."""
    categories = {unicodedata.category(char) for char in name}
    if categories & CONTROL:
        raise ValueError("a name must be one line without control characters")
    if not {category[0] for category in categories} & VISIBLE:
        raise ValueError("a name must have at least one visible character")
    return name


# REQ-21, REQ-26: a name the owner can read. Surrounding spaces are dropped: "a" and " a" are one name.
Name = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_LENGTH),
    AfterValidator(readable),
]

# REQ-22: not blank, but otherwise kept as is: the exact string decides the variant (sha256).
UserId = Annotated[str, StringConstraints(pattern=r"\S", max_length=MAX_LENGTH)]


def visible_name(name: str) -> str:
    """The name without what the eye cannot see; used only to find look-alike variants (REQ-26)."""
    composed = unicodedata.normalize("NFC", name)
    return "".join(char for char in composed if unicodedata.category(char) != "Cf")


class ErrorOut(BaseModel):
    detail: str


# Documented next to the endpoints in /docs.
NOT_FOUND: dict[int | str, dict[str, Any]] = {404: {"model": ErrorOut, "description": "No such experiment"}}
BAD_BODY: dict[int | str, dict[str, Any]] = {400: {"model": ErrorOut, "description": "Unreadable body"}}
BAD_VARIANTS: dict[int | str, dict[str, Any]] = {
    400: {
        "model": ErrorOut,
        "description": "Unreadable body, fewer than two variants, duplicate names or weights not 100",
    }
}


class VariantIn(BaseModel):
    name: Name
    weight: int = Field(ge=1, le=100)


def variants_problem(variants: list[VariantIn]) -> str | None:
    """Rules about the variants as a whole (REQ-14, REQ-21, REQ-26); each field is checked by its schema."""
    if len(variants) < 2:
        return "At least two variants (control + one treatment) are required to create an experiment"
    if len({visible_name(v.name) for v in variants}) < len(variants):
        return "Variant names must be unique within an experiment"
    if sum(v.weight for v in variants) != 100:
        return "Sum of variant weights must equal 100"
    return None


class ExperimentCreate(BaseModel):
    name: Name
    # Described here, checked in variants_problem(): the answer is 400 with a reason (REQ-14).
    variants: list[VariantIn] = Field(json_schema_extra={"minItems": 2})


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
