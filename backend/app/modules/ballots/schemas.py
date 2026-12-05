from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field


class BallotInput(BaseModel):
    ballot_id: UUID
    option_id: UUID
    token: str = Field(min_length=40, max_length=100)


class ReceiptInput(BaseModel):
    payload: dict[str, Any]
    signature: str
