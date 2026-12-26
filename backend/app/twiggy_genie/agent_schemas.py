"""HTTP schemas for the Genie conversation endpoint."""

from uuid import UUID

from pydantic import BaseModel, Field, field_validator


class ChatTurnInput(BaseModel):
    conversation_id: UUID | None = None
    message: str = Field(min_length=1, max_length=4000)

    @field_validator("message")
    @classmethod
    def trim_message(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("message must not be empty")
        return value
