import os
from pathlib import Path

from dotenv import load_dotenv


# Cargar variables de entorno desde .env (mismo patrón que inventory/database.py)
load_dotenv(Path(__file__).resolve().parent.parent / ".env")


TELEMETRY_ENDPOINT = os.getenv("TELEMETRY_ENDPOINT", "http://localhost:8000/telemetry/events")
