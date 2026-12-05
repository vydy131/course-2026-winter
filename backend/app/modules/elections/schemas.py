from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


class ElectionInput(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=10000)
    opens_at: datetime
    closes_at: datetime


class OptionInput(BaseModel):
    id: UUID | None = None
    label: str = Field(min_length=1, max_length=300)
    position: int = Field(ge=1)


class OptionsInput(BaseModel):
    options: list[OptionInput] = Field(min_length=2, max_length=100)


class EligibilityInput(BaseModel):
    user_ids: list[UUID] = Field(min_length=1, max_length=1000)


class CancelInput(BaseModel):
    reason: str = Field(min_length=3, max_length=1000)
