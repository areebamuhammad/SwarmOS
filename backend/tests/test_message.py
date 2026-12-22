import math

import pytest
from pydantic import ValidationError

from backend.app.communication.message import (
    MAX_PAYLOAD_BYTES,
    CommunicationMessage,
    MessageType,
)


def test_message_generates_unique_ids():
    first = CommunicationMessage(
        sender_id="drone_01",
        message_type=MessageType.HEARTBEAT,
    )
    second = CommunicationMessage(
        sender_id="drone_01",
        message_type=MessageType.HEARTBEAT,
    )

    assert first.message_id != second.message_id


def test_message_has_utc_timestamp():
    message = CommunicationMessage(
        sender_id="drone_01",
        message_type=MessageType.HEARTBEAT,
    )

    assert message.created_at.tzinfo is not None
    assert message.created_at.utcoffset().total_seconds() == 0


def test_message_default_payload_is_empty():
    message = CommunicationMessage(
        sender_id="drone_01",
        message_type=MessageType.HEARTBEAT,
    )

    assert message.payload == {}


def test_message_supports_direct_receiver():
    message = CommunicationMessage(
        sender_id="drone_01",
        receiver_id="robot_01",
        message_type=MessageType.STATUS_UPDATE,
    )

    assert message.receiver_id == "robot_01"


def test_message_supports_broadcast():
    message = CommunicationMessage(
        sender_id="drone_01",
        message_type=MessageType.EMERGENCY_ALERT,
    )

    assert message.receiver_id is None


def test_message_rejects_empty_sender():
    with pytest.raises(ValidationError):
        CommunicationMessage(
            sender_id="",
            message_type=MessageType.HEARTBEAT,
        )


def test_message_rejects_whitespace_sender():
    with pytest.raises(ValidationError):
        CommunicationMessage(
            sender_id="   ",
            message_type=MessageType.HEARTBEAT,
        )


def test_message_rejects_invalid_message_type():
    with pytest.raises(ValidationError):
        CommunicationMessage(
            sender_id="drone_01",
            message_type="invalid_type",
        )


def test_message_rejects_unknown_fields():
    with pytest.raises(ValidationError):
        CommunicationMessage(
            sender_id="drone_01",
            message_type=MessageType.HEARTBEAT,
            unknown_field="unexpected",
        )


def test_message_preserves_payload():
    payload = {
        "battery": 85,
        "status": "moving",
    }

    message = CommunicationMessage(
        sender_id="drone_01",
        message_type=MessageType.STATUS_UPDATE,
        payload=payload,
    )

    assert message.payload == payload


def test_message_accepts_payload_within_size_limit():
    message = CommunicationMessage(
        sender_id="drone_01",
        message_type=MessageType.STATUS_UPDATE,
        payload={"status": "moving"},
    )

    assert message.payload == {"status": "moving"}


def test_message_rejects_oversized_payload():
    with pytest.raises(ValidationError):
        CommunicationMessage(
            sender_id="drone_01",
            message_type=MessageType.STATUS_UPDATE,
            payload={"data": "x" * MAX_PAYLOAD_BYTES},
        )


@pytest.mark.parametrize("invalid_number", [math.nan, math.inf, -math.inf])
def test_message_rejects_non_finite_numbers(invalid_number):
    with pytest.raises(ValidationError):
        CommunicationMessage(
            sender_id="drone_01",
            message_type=MessageType.STATUS_UPDATE,
            payload={"value": invalid_number},
        )


def test_message_rejects_non_json_payload():
    with pytest.raises(ValidationError):
        CommunicationMessage(
            sender_id="drone_01",
            message_type=MessageType.STATUS_UPDATE,
            payload={"value": object()},
        )