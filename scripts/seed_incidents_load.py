import random
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from tinydb import Query

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packages" / "shared"))
sys.path.insert(0, str(ROOT / "services" / "api"))

from database import incidents  # noqa: E402
from incident_manager import (  # noqa: E402
    CATEGORIES,
    LOCATION_TO_BRANCH,
    ORIGINS,
    validate_incident,
)

SEED = 42
ID_PREFIX = "LOAD-"
INCIDENT_COUNT = 10_000
REFERENCE_DATE = datetime(2026, 12, 1, tzinfo=timezone.utc)
DAYS = 730

BRANCHES = sorted(set(LOCATION_TO_BRANCH.values()))
STATUS_WEIGHTS = {"resolved": 70, "discarded": 10, "in_progress": 12, "open": 8}

SLOTS = {
    "equipo": ["la plancha", "el horno de brasa", "el freidor", "la nevera de carnes", "el extractor", "la cámara fría", "la licuadora industrial"],
    "area": ["la parrilla", "la cocina caliente", "el área de frío", "la barra", "el salón", "el lavaplatos", "la bodega"],
    "turno": ["almuerzo", "cena", "domingo", "apertura", "cierre"],
    "proveedor": ["Carnes del Valle", "Distribuidora Mercar", "Verduras La Huerta", "Bebidas del Norte", "Empaques Andinos", "Fresh Produce Florida"],
    "producto": ["el lomo de cerdo", "la costilla", "las papas criollas", "el pollo entero", "la salsa chimichurri", "las cervezas", "las cajas para llevar"],
    "caja": ["caja 1", "caja 2", "caja principal", "caja del salón"],
    "defecto": ["frío", "pasado de cocción", "sin sal", "con grasa en exceso", "con el punto equivocado"],
    "minutos": ["25", "30", "40", "50"],
    "cantidad": ["dos kilos", "la mitad del pedido", "cinco cajas", "todas las bebidas"],
}

TEMPLATES = {
    "equipment_failure": [
        "{equipo} dejó de calentar durante el turno de {turno}.",
        "Se cayó la presión de {equipo} y hubo que apagar la línea de {area}.",
        "{equipo} hace un ruido fuerte al encenderse; cocina no puede usarlo.",
        "La campana extractora de {area} se detuvo y el humo llegó al salón.",
    ],
    "supply_issue": [
        "El proveedor {proveedor} entregó {producto} incompleto; faltaron {cantidad}.",
        "No llegó el pedido de {producto} programado para hoy; se usó stock de reserva.",
        "{producto} llegó con el empaque dañado y se rechazó la entrega.",
    ],
    "customer_complaint": [
        "Un cliente se quejó porque {producto} llegó {defecto} a la mesa.",
        "Un cliente reportó un cobro duplicado en la factura del turno de {turno}.",
        "Queja por el tiempo de espera: más de {minutos} minutos para recibir el pedido.",
    ],
    "staff_issue": [
        "Faltó personal en {area} durante el turno de {turno}; se cubrió con refuerzos.",
        "Un integrante de {area} llegó tarde tres veces esta semana.",
        "Conflicto en {area} durante el turno de {turno} por el orden de la cocina.",
    ],
    "facility_issue": [
        "Fuga de agua en el baño de clientes; se colocó señalización.",
        "El piso de {area} quedó resbaloso por aceite y se limpió de inmediato.",
        "Filtración en el techo sobre {area}.",
    ],
    "pos_system": [
        "El datáfono de {caja} no responde y los pagos quedaron en espera.",
        "El sistema de pedidos dejó de sincronizar con la cocina durante el turno de {turno}.",
        "Diferencia en el arqueo de {caja} al cierre del turno de {turno}.",
    ],
    "delivery_issue": [
        "Un domiciliario entregó el pedido frío y el cliente pidió reembolso.",
        "El pedido de domicilio llegó sin {producto}; se contactó al cliente.",
        "La plataforma de domicilios marcó el pedido como entregado antes de salir de la sede.",
    ],
    "other": [
        "Se reportó olor a gas cerca de {area}; se revisó la instalación.",
        "Moscas alrededor del contenedor de basura; se programó fumigación.",
        "Vecinos reclamaron por el ruido de la extracción después de las 22:00.",
    ],
}


def build_description(category: str) -> str:
    values = {slot: random.choice(options) for slot, options in SLOTS.items()}
    text = random.choice(TEMPLATES[category]).format(**values)
    return text[:1].upper() + text[1:]


def build_incidents() -> list[dict]:
    records = []
    statuses = list(STATUS_WEIGHTS)
    weights = list(STATUS_WEIGHTS.values())
    for index in range(1, INCIDENT_COUNT + 1):
        category = random.choice(CATEGORIES)
        description = build_description(category)
        created_at = (REFERENCE_DATE - timedelta(days=random.randrange(DAYS))).isoformat()
        records.append({
            "incident_id": f"{ID_PREFIX}{index:06d}",
            "title": description[:120].strip(),
            "description": description,
            "category": category,
            "status": random.choices(statuses, weights=weights)[0],
            "origin": random.choice(ORIGINS),
            "branch": random.choice(BRANCHES),
            "created_at": created_at,
            "updated_at": created_at,
        })
    return records


def main() -> None:
    """Carga 10.000 incidentes de prueba para medir el rendimiento de GET /api/incidents/summary."""
    if incidents.contains(Query().incident_id.matches(ID_PREFIX)):
        print(f"Ya existen incidentes con ID que empieza con '{ID_PREFIX}'; no se cargó nada.")
        return

    random.seed(SEED)
    records = build_incidents()

    for record in records:
        errors = validate_incident(record)
        if errors:
            print(f"Registro inválido {record['incident_id']}: {errors}", file=sys.stderr)
            sys.exit(1)

    incidents.insert_multiple(records)

    print(f"Incidentes creados: {len(records)}")
    print(f"Total en la tabla incidents: {len(incidents)}")


if __name__ == "__main__":
    main()
