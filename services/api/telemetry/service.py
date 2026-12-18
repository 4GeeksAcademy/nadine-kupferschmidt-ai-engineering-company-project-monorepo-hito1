import logging
from datetime import datetime, timezone
from uuid import uuid4

from telemetry.config import TELEMETRY_ENDPOINT
from telemetry.schemas import TelemetryEvent


logger = logging.getLogger("api.telemetry")
if not logger.handlers:
    logger.addHandler(logging.StreamHandler())
logger.setLevel(logging.INFO)
logger.info("Telemetría: endpoint configurado en %s", TELEMETRY_ENDPOINT)

SCHEMA_VERSION = "1.0.0"
SERVER_SESSION_ID = "server"
ANONYMOUS_USER_ID = "anonymous"


def process_events(events: list[TelemetryEvent]) -> int:
    logger.info("Lote de telemetría recibido: %d eventos", len(events))
    for event in events:
        logger.info("Evento de telemetría: %s", event.event_type)
    return len(events)


def emit_server_event(
    event_type: str,
    properties: dict,
    user_id: str | None,
    request_id: str | None,
    session_id: str | None = None,
) -> None:
    # Un fallo de telemetría no debe romper la respuesta de la API.
    try:
        event = TelemetryEvent(
            eventId=uuid4(),
            timestamp=datetime.now(timezone.utc),
            sessionId=session_id or SERVER_SESSION_ID,
            userId=user_id or ANONYMOUS_USER_ID,
            event_type=event_type,
            schemaVersion=SCHEMA_VERSION,
            requestId=request_id or str(uuid4()),
            properties=properties,
        )
        process_events([event])
    except Exception:
        logger.exception("No se pudo emitir el evento de telemetría %s", event_type)
