from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class TelemetryEvent(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "example": {
                "eventId": "3f2b8c1e-5d4a-4e7b-9c1a-2b6f0d8e7a11",
                "timestamp": "2026-12-18T04:50:00Z",
                "sessionId": "sess-7d2f",
                "userId": "9b1e4c2a-8f3d-4a6b-b0e5-1c2d3e4f5a6b",
                "event_type": "inbound_order_created",
                "schemaVersion": "1.0.0",
                "requestId": "req-0001",
                "properties": {
                    "location_id": 1,
                    "country": "CO",
                    "product_id": 1,
                    "product_category": "meat",
                    "quantity": 50,
                    "unit": "kg",
                    "currency": "COP",
                    "order_id": 12,
                    "supplier_name": "Carnes del Valle S.A.",
                    "unit_cost": 25000.0,
                },
            }
        },
    )

    eventId: UUID
    timestamp: datetime
    sessionId: str = Field(min_length=1)
    userId: str = Field(min_length=1)
    event_type: str = Field(
        pattern=r"^[a-z]+(_[a-z]+)+$",
        examples=["inbound_order_created"],
    )
    schemaVersion: str = Field(
        pattern=r"^\d+\.\d+\.\d+$",
        examples=["1.0.0"],
    )
    requestId: str = Field(min_length=1)
    properties: dict[str, Any]


class TelemetryBatch(BaseModel):
    events: list[TelemetryEvent]


class TelemetryReceived(BaseModel):
    received: int
