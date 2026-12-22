import json
from datetime import datetime, timezone
from enum import Enum
from typing import Any
from uuid import uuid4

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
)


MAX_PAYLOAD_BYTES = 16 * 1024


class MessageType(str, Enum):
    TASK_PROPOSAL = "task_proposal"
    TASK_ACCEPTANCE = "task_acceptance"
    TASK_REJECTION = "task_rejection"
    STATUS_UPDATE = "status_update"
    HEARTBEAT = "heartbeat"
    EMERGENCY_ALERT = "emergency_alert"
    ACKNOWLEDGEMENT = "acknowledgement"


class CommunicationMessage(BaseModel):
    """Validated message exchanged between simulation agents."""

    model_config = ConfigDict(extra="forbid")

    message_id: str = Field(default_factory=lambda: str(uuid4()))
    sender_id: str = Field(min_length=1, max_length=100)
    receiver_id: str | None = Field(default=None, max_length=100)
    message_type: MessageType
    payload: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc)
    )

    @field_validator("sender_id", "receiver_id")
    @classmethod
    def validate_agent_ids(cls, value: str | None) -> str | None:
        if value is not None and not value.strip():
            raise ValueError("Agent ID cannot be empty or whitespace.")

        return value.strip() if value is not None else None

    @field_validator("payload")
    @classmethod
    def validate_payload(cls, value: dict[str, Any]) -> dict[str, Any]:
        try:
            serialized = json.dumps(
                value,
                ensure_ascii=False,
                allow_nan=False,
                separators=(",", ":"),
            )
        except (TypeError, ValueError, OverflowError, RecursionError) as exc:
            raise ValueError(
                "Payload must contain valid JSON-compatible data."
            ) from exc

        payload_size = len(serialized.encode("utf-8"))

        if payload_size > MAX_PAYLOAD_BYTES:
            raise ValueError(
                f"Payload exceeds the {MAX_PAYLOAD_BYTES}-byte limit."
            )

        return value