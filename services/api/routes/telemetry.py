import logging

from fastapi import APIRouter

from telemetry.config import TELEMETRY_ENDPOINT
from telemetry.schemas import TelemetryBatch, TelemetryReceived


logger = logging.getLogger("api.telemetry")
if not logger.handlers:
    logger.addHandler(logging.StreamHandler())
logger.setLevel(logging.INFO)
logger.info("Telemetría: endpoint configurado en %s", TELEMETRY_ENDPOINT)

telemetry_router = APIRouter(prefix="/telemetry", tags=["telemetry"])


# Sin autenticación: el frontend envía los lotes con sendBeacon, que no puede mandar el token.
@telemetry_router.post("/events", response_model=TelemetryReceived)
def receive_events(batch: TelemetryBatch) -> TelemetryReceived:
    logger.info("Lote de telemetría recibido: %d eventos", len(batch.events))
    for event in batch.events:
        logger.info("Evento de telemetría: %s", event.event_type)
    return TelemetryReceived(received=len(batch.events))
