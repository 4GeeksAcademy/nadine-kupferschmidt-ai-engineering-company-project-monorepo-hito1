from fastapi import APIRouter

from telemetry.schemas import TelemetryBatch, TelemetryReceived
from telemetry.service import process_events


telemetry_router = APIRouter(prefix="/telemetry", tags=["telemetry"])


# Sin autenticación: el frontend envía los lotes con sendBeacon, que no puede mandar el token.
@telemetry_router.post("/events", response_model=TelemetryReceived)
def receive_events(batch: TelemetryBatch) -> TelemetryReceived:
    return TelemetryReceived(received=process_events(batch.events))
