from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class TelemetryEvent(BaseModel):
    model_config = ConfigDict(extra="forbid")

    eventId: UUID
    timestamp: datetime
    sessionId: str = Field(min_length=1)
    userId: str = Field(min_length=1)
    event_type: str = Field(pattern=r"^[a-z]+(_[a-z]+)+$")
    schemaVersion: str = Field(pattern=r"^\d+\.\d+\.\d+$")
    requestId: str = Field(min_length=1)
    properties: dict[str, Any]


class TelemetryBatch(BaseModel):
    events: list[TelemetryEvent]


class TelemetryReceived(BaseModel):
    received: int
