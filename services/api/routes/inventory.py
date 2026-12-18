from typing import Any

import anyio
from fastapi import APIRouter, Depends, Header, HTTPException, status
from fastapi_cache import FastAPICache
from fastapi_cache.decorator import cache
from sqlalchemy import func
from sqlmodel import Session, select

from auth.security import get_current_user
from cache_keys import shared_key_builder
from inventory.database import get_db
from inventory.models import Ingredient, IngredientEntry, IngredientExit
from inventory.schemas import (
    IngredientCreate,
    IngredientEntryCreate,
    IngredientEntryRead,
    IngredientExitCreate,
    IngredientExitRead,
    IngredientRead,
    OrderRead,
)
from telemetry.service import emit_server_event

inventory_router = APIRouter(prefix="/inventory", tags=["inventory"])

# Mismos valores que STOCK_THRESHOLDS.low en uis/backoffice/app/(authenticated)/inventory/constants.ts.
STOCK_MIN_THRESHOLDS: dict[str, float] = {"kg": 10, "litro": 5, "unidad": 50}

# Campos de stock que no se aceptan al crear un producto (C5, direct_stock_edit_rejected).
STOCK_FIELD_NAMES = ("stock", "current_stock", "quantity")
# Definición de ingredient_price_variance_detected (docs/telemetry/telemetry-plan.md, evento 6).
PRICE_VARIANCE_THRESHOLD_PCT = 10
PRICE_VARIANCE_REFERENCE_SIZE = 5
PRICE_VARIANCE_MIN_HISTORY = 3


def compute_stock(session: Session, ingredient_id: int) -> float:
    """Calcula el stock disponible de un ingrediente.
    
    stock = SUMA(entradas) - SUMA(salidas)
    
    Usa coalesce para retornar 0 si no hay órdenes.
    """
    # Suma de entradas para este ingrediente
    stmt_entries = select(func.coalesce(func.sum(IngredientEntry.quantity), 0)).where(
        IngredientEntry.ingredient_id == ingredient_id
    )
    total_entries = session.exec(stmt_entries).one()

    # Suma de salidas para este ingrediente
    stmt_exits = select(func.coalesce(func.sum(IngredientExit.quantity), 0)).where(
        IngredientExit.ingredient_id == ingredient_id
    )
    total_exits = session.exec(stmt_exits).one()

    return float(total_entries) - float(total_exits)


def compute_stock_by_location(
    session: Session, ingredient_id: int, location_id: int
) -> float:
    """Calcula el stock de un ingrediente solo en un local: entradas - salidas de ese local."""
    stmt_entries = select(func.coalesce(func.sum(IngredientEntry.quantity), 0)).where(
        IngredientEntry.ingredient_id == ingredient_id,
        IngredientEntry.location_id == location_id,
    )
    total_entries = session.exec(stmt_entries).one()

    stmt_exits = select(func.coalesce(func.sum(IngredientExit.quantity), 0)).where(
        IngredientExit.ingredient_id == ingredient_id,
        IngredientExit.location_id == location_id,
    )
    total_exits = session.exec(stmt_exits).one()

    return float(total_entries) - float(total_exits)


def compute_reference_unit_cost(
    session: Session, ingredient_id: int, supplier_name: str
) -> float | None:
    """Promedio de unit_cost de las últimas entradas previas del mismo ingrediente y proveedor.

    Solo cuenta entradas con costo positivo. Retorna None si hay menos de
    PRICE_VARIANCE_MIN_HISTORY entradas, para no evaluar la variación.
    """
    stmt = (
        select(IngredientEntry.unit_cost)
        .where(
            IngredientEntry.ingredient_id == ingredient_id,
            IngredientEntry.supplier_name == supplier_name,
            IngredientEntry.unit_cost.is_not(None),
            IngredientEntry.unit_cost > 0,
        )
        .order_by(IngredientEntry.created_at.desc(), IngredientEntry.id.desc())
        .limit(PRICE_VARIANCE_REFERENCE_SIZE)
    )
    costs = session.exec(stmt).all()
    if len(costs) < PRICE_VARIANCE_MIN_HISTORY:
        return None
    return sum(costs) / len(costs)


# El stock no depende del usuario, por eso la clave es compartida entre usuarios.
@inventory_router.get("/products", response_model=list[IngredientRead])
@cache(expire=30, namespace="inventory", key_builder=shared_key_builder)
def list_products(session: Session = Depends(get_db)) -> list[IngredientRead]:
    """Lista todos los ingredientes con su stock calculado.
    
    Usa dos consultas agrupadas para obtener totales de entradas y salidas,
    evitando N+1 queries.
    """
    # Obtener todos los ingredientes
    ingredients = session.exec(select(Ingredient)).all()

    # Consulta agrupada: total de entradas por ingrediente
    stmt_entries = (
        select(IngredientEntry.ingredient_id, func.sum(IngredientEntry.quantity))
        .group_by(IngredientEntry.ingredient_id)
    )
    entries_data = {row[0]: row[1] for row in session.exec(stmt_entries).all()}

    # Consulta agrupada: total de salidas por ingrediente
    stmt_exits = (
        select(IngredientExit.ingredient_id, func.sum(IngredientExit.quantity))
        .group_by(IngredientExit.ingredient_id)
    )
    exits_data = {row[0]: row[1] for row in session.exec(stmt_exits).all()}

    # Construir respuesta con stock calculado
    result = []
    for ingredient in ingredients:
        total_entries = entries_data.get(ingredient.id, 0) or 0
        total_exits = exits_data.get(ingredient.id, 0) or 0
        current_stock = float(total_entries) - float(total_exits)

        result.append(
            IngredientRead(
                id=ingredient.id,
                name=ingredient.name,
                sku=ingredient.sku,
                unit=ingredient.unit,
                category=ingredient.category,
                country=ingredient.country,
                current_stock=current_stock,
            )
        )

    return result


@inventory_router.post(
    "/products", response_model=IngredientRead, status_code=status.HTTP_201_CREATED
)
def create_product(
    data: IngredientCreate,
    session: Session = Depends(get_db),
    current_user: dict[str, Any] = Depends(get_current_user),
    x_request_id: str | None = Header(default=None, alias="X-Request-Id"),
    x_session_id: str | None = Header(default=None, alias="X-Session-Id"),
) -> IngredientRead:
    """Crea un nuevo ingrediente.
    
    Requiere autenticación. Si el SKU ya existe, retorna 409 (Conflict).
    El stock inicial es 0. Si el body trae stock, retorna 422: el stock solo cambia con órdenes de entrada.
    """
    if any(field in (data.model_extra or {}) for field in STOCK_FIELD_NAMES):
        emit_server_event(
            "direct_stock_edit_rejected",
            {
                "attempt_type": "stock_field_in_body",
                "http_method": "POST",
                "http_status": status.HTTP_422_UNPROCESSABLE_ENTITY,
                "product_category": data.category,
                "country": data.country,
            },
            user_id=current_user["id"],
            request_id=x_request_id,
            session_id=x_session_id,
        )
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="El stock no se puede enviar al crear un producto. Usa una orden de entrada.",
        )

    # Verificar que el SKU no exista
    existing = session.exec(select(Ingredient).where(Ingredient.sku == data.sku)).first()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"El SKU '{data.sku}' ya existe.",
        )

    # Crear ingrediente
    ingredient = Ingredient(
        name=data.name,
        sku=data.sku,
        unit=data.unit,
        category=data.category,
        country=data.country,
    )
    session.add(ingredient)
    session.commit()
    session.refresh(ingredient)
    anyio.from_thread.run(FastAPICache.clear, "inventory")

    return IngredientRead(
        id=ingredient.id,
        name=ingredient.name,
        sku=ingredient.sku,
        unit=ingredient.unit,
        category=ingredient.category,
        country=ingredient.country,
        current_stock=0.0,
    )


@inventory_router.get("/products/{ingredient_id}", response_model=IngredientRead)
def get_product(
    ingredient_id: int, session: Session = Depends(get_db)
) -> IngredientRead:
    """Obtiene un ingrediente por su ID con su stock calculado.
    
    Si no existe, retorna 404 (Not Found).
    """
    ingredient = session.get(Ingredient, ingredient_id)
    if ingredient is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Ingrediente con ID {ingredient_id} no encontrado.",
        )

    current_stock = compute_stock(session, ingredient_id)

    return IngredientRead(
        id=ingredient.id,
        name=ingredient.name,
        sku=ingredient.sku,
        unit=ingredient.unit,
        category=ingredient.category,
        country=ingredient.country,
        current_stock=current_stock,
    )


@inventory_router.post(
    "/orders/inbound",
    response_model=IngredientEntryRead,
    status_code=status.HTTP_201_CREATED,
)
def create_inbound_order(
    data: IngredientEntryCreate,
    session: Session = Depends(get_db),
    current_user: dict[str, Any] = Depends(get_current_user),
) -> IngredientEntryRead:
    """Registra una entrega de proveedor (entrada de ingrediente).
    
    Requiere autenticación. Si el ingrediente no existe, retorna 404.
    Guarda el UUID del usuario autenticado.
    """
    # Verificar que el ingrediente existe
    ingredient = session.get(Ingredient, data.ingredient_id)
    if ingredient is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Ingrediente con ID {data.ingredient_id} no encontrado.",
        )

    # Calcular la referencia antes de guardar la entrada nueva
    reference_unit_cost = compute_reference_unit_cost(
        session, data.ingredient_id, data.supplier_name
    )
    variance_pct: float | None = None
    price_variance_detected = False
    if reference_unit_cost is not None:
        raw_variance_pct = (
            (data.unit_cost - reference_unit_cost) / reference_unit_cost * 100
        )
        variance_pct = round(raw_variance_pct, 2)
        price_variance_detected = abs(raw_variance_pct) > PRICE_VARIANCE_THRESHOLD_PCT

    # Crear entrada
    entry = IngredientEntry(
        ingredient_id=data.ingredient_id,
        quantity=data.quantity,
        supplier_name=data.supplier_name,
        location_id=data.location_id,
        user_uuid=current_user["id"],
        unit_cost=data.unit_cost,
    )
    session.add(entry)
    session.commit()
    session.refresh(entry)
    anyio.from_thread.run(FastAPICache.clear, "inventory")

    return IngredientEntryRead(
        id=entry.id,
        ingredient_id=entry.ingredient_id,
        quantity=entry.quantity,
        supplier_name=entry.supplier_name,
        location_id=entry.location_id,
        created_at=entry.created_at,
        user_uuid=entry.user_uuid,
        unit_cost=entry.unit_cost,
        reference_unit_cost=reference_unit_cost,
        variance_pct=variance_pct,
        price_variance_detected=price_variance_detected,
    )


@inventory_router.post(
    "/orders/outbound",
    response_model=IngredientExitRead,
    status_code=status.HTTP_201_CREATED,
)
def create_outbound_order(
    data: IngredientExitCreate,
    session: Session = Depends(get_db),
    current_user: dict[str, Any] = Depends(get_current_user),
) -> IngredientExitRead:
    """Registra un consumo o merma (salida de ingrediente).
    
    Requiere autenticación. Si el ingrediente no existe, retorna 404.
    Verifica que haya stock disponible antes de registrar; si no, retorna 400.
    Guarda el UUID del usuario autenticado.
    """
    # Verificar que el ingrediente existe
    ingredient = session.get(Ingredient, data.ingredient_id)
    if ingredient is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Ingrediente con ID {data.ingredient_id} no encontrado.",
        )

    # Calcular stock disponible
    available_stock = compute_stock(session, data.ingredient_id)

    # Verificar que hay stock suficiente
    if data.quantity > available_stock:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Insufficient stock for ingredient '{ingredient.name}'. "
                f"Available: {available_stock}, requested: {data.quantity}."
            ),
        )

    stock_before = compute_stock_by_location(session, data.ingredient_id, data.location_id)

    # Crear salida
    exit_record = IngredientExit(
        ingredient_id=data.ingredient_id,
        quantity=data.quantity,
        reason=data.reason,
        location_id=data.location_id,
        user_uuid=current_user["id"],
        waste_reason=data.waste_reason,
    )
    session.add(exit_record)
    session.commit()
    session.refresh(exit_record)
    anyio.from_thread.run(FastAPICache.clear, "inventory")

    stock_after = compute_stock_by_location(session, data.ingredient_id, data.location_id)
    min_threshold = STOCK_MIN_THRESHOLDS[ingredient.unit]
    threshold_triggered = stock_before > min_threshold and stock_after <= min_threshold

    return IngredientExitRead(
        id=exit_record.id,
        ingredient_id=exit_record.ingredient_id,
        quantity=exit_record.quantity,
        reason=exit_record.reason,
        location_id=exit_record.location_id,
        created_at=exit_record.created_at,
        user_uuid=exit_record.user_uuid,
        waste_reason=exit_record.waste_reason,
        stock_after=stock_after,
        min_threshold=min_threshold,
        threshold_triggered=threshold_triggered,
    )


@inventory_router.get("/orders", response_model=list[OrderRead])
def list_orders(session: Session = Depends(get_db)) -> list[OrderRead]:
    """Lista todas las órdenes (entradas y salidas) ordenadas por fecha descendente.
    
    Mezcla IngredientEntry e IngredientExit con información del ingrediente asociado.
    Usa lazy="selectin" para evitar N+1 queries al acceder a ingredient.
    """
    # Obtener todas las entradas con su ingrediente
    entries = session.exec(select(IngredientEntry)).all()
    entries_orders = [
        OrderRead(
            id=entry.id,
            order_type="inbound",
            ingredient_name=entry.ingredient.name,
            ingredient_sku=entry.ingredient.sku,
            unit=entry.ingredient.unit,
            quantity=entry.quantity,
            location_id=entry.location_id,
            supplier_name=entry.supplier_name,
            unit_cost=entry.unit_cost,
            reason=None,
            waste_reason=None,
            user_uuid=entry.user_uuid,
            created_at=entry.created_at,
        )
        for entry in entries
    ]

    # Obtener todas las salidas con su ingrediente
    exits = session.exec(select(IngredientExit)).all()
    exits_orders = [
        OrderRead(
            id=exit_record.id,
            order_type="outbound",
            ingredient_name=exit_record.ingredient.name,
            ingredient_sku=exit_record.ingredient.sku,
            unit=exit_record.ingredient.unit,
            quantity=exit_record.quantity,
            location_id=exit_record.location_id,
            supplier_name=None,
            unit_cost=None,
            reason=exit_record.reason,
            waste_reason=exit_record.waste_reason,
            user_uuid=exit_record.user_uuid,
            created_at=exit_record.created_at,
        )
        for exit_record in exits
    ]

    # Combinar y ordenar por fecha descendente
    all_orders = entries_orders + exits_orders
    all_orders.sort(key=lambda o: o.created_at, reverse=True)

    return all_orders
