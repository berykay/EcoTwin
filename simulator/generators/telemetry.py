"""Telemetry generation and bounded command decoding for demo-v1."""

import json
import uuid

from models.room import RoomModel
from scenarios.demo_v1 import ROOM_ID, SCHEMA_VERSION

MAX_COMMAND_BYTES = 4096
MAX_COMMAND_ID_LENGTH = 36


def decode_command(payload):
    """Validate a command payload and return (command_id, enabled), or None."""
    if not isinstance(payload, (bytes, bytearray)) or len(payload) > MAX_COMMAND_BYTES:
        return None
    try:
        command = json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None
    if not isinstance(command, dict):
        return None
    schema_version = command.get("schema_version")
    if type(schema_version) is not int or schema_version != SCHEMA_VERSION:
        return None
    if command.get("room_id") != ROOM_ID:
        return None
    command_id = command.get("command_id")
    if not isinstance(command_id, str) or len(command_id) > MAX_COMMAND_ID_LENGTH:
        return None
    try:
        parsed_id = uuid.UUID(command_id)
    except (ValueError, AttributeError):
        return None
    if str(parsed_id) != command_id.lower():
        return None
    enabled = command.get("enabled")
    if type(enabled) is not bool:
        return None
    return command_id, enabled


class TelemetryGenerator:
    def __init__(self, run_id=None, now=None):
        self.run_id = run_id or str(uuid.uuid4())
        self.room = RoomModel(self.run_id, now=now)

    def apply_command(self, payload):
        decoded = decode_command(payload)
        if decoded is None:
            return "invalid"
        command_id, enabled = decoded
        return self.room.apply_command(command_id, enabled)

    def advance(self):
        return self.room.advance()
