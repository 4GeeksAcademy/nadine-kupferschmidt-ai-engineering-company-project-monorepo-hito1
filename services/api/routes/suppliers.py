import logging
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import ValidationError
from tinydb.table import Document

from auth.models import MessageResponse
from auth.security import get_current_user
from database import suppliers
from models import (
    Category,
    Country,
    RateUpdate,
    StatusUpdate,
    SupplierCreate,
    SupplierListItem,
    SupplierResponse,
)

router = APIRouter(prefix="/suppliers", tags=["suppliers"])
logger = logging.getLogger(__name__)


def document_to_supplier(doc: Document) -> SupplierResponse:
    """Convierte un documento de TinyDB al modelo de respuesta."""
    try:
        return SupplierResponse(id=doc.doc_id, **dict(doc))
    except ValidationError:
        logger.exception("Documento de proveedor incompleto: id=%s", doc.doc_id)
        raise HTTPException(status_code=500, detail="No se pudo leer el proveedor.") from None


@router.post("", response_model=SupplierResponse, status_code=201)
def create_supplier(
    supplier: SupplierCreate,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> SupplierResponse:
    """Crea un proveedor con su fecha de actualización."""
    record = supplier.model_dump(mode="json")
    record["updated_at"] = datetime.now(timezone.utc).isoformat()
    doc_id = suppliers.insert(record)
    return document_to_supplier(suppliers.get(doc_id=doc_id))


@router.get("", response_model=list[SupplierListItem])
def list_suppliers(
    country: Country | None = None,
    category: Category | None = None,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> list[SupplierListItem]:
    """Lista proveedores aplicando los filtros opcionales."""
    documents = suppliers.all()

    if country is not None:
        documents = [doc for doc in documents if doc.get("country") == country.value]
    if category is not None:
        documents = [
            doc for doc in documents if category.value in doc.get("categories", [])
        ]

    return [
        SupplierListItem(**document_to_supplier(doc).model_dump(exclude={"notes"}))
        for doc in documents
    ]


@router.get("/{id}", response_model=SupplierResponse)
def get_supplier(
    id: int,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> SupplierResponse:
    """Obtiene un proveedor por su identificador."""
    doc = suppliers.get(doc_id=id)
    if doc is None:
        raise HTTPException(status_code=404, detail="Proveedor no encontrado.")
    return document_to_supplier(doc)


@router.patch("/{id}/rate", response_model=SupplierResponse)
def update_supplier_rate(
    id: int,
    update: RateUpdate,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> SupplierResponse:
    """Actualiza la tarifa y su fecha de modificación."""
    doc = suppliers.get(doc_id=id)
    if doc is None:
        raise HTTPException(status_code=404, detail="Proveedor no encontrado.")

    suppliers.update(
        {
            "rate_per_unit": update.rate_per_unit,
            "updated_at": datetime.now(timezone.utc).isoformat(),
        },
        doc_ids=[id],
    )
    return document_to_supplier(suppliers.get(doc_id=id))


@router.patch("/{id}/status", response_model=SupplierResponse)
def update_supplier_status(
    id: int,
    update: StatusUpdate,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> SupplierResponse:
    """Actualiza solo el estado del proveedor."""
    doc = suppliers.get(doc_id=id)
    if doc is None:
        raise HTTPException(status_code=404, detail="Proveedor no encontrado.")

    suppliers.update(
        {"status": update.model_dump(mode="json")["status"]},
        doc_ids=[id],
    )
    return document_to_supplier(suppliers.get(doc_id=id))


@router.delete("/{id}", response_model=MessageResponse)
def delete_supplier(
    id: int,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> MessageResponse:
    """Elimina el proveedor indicado."""
    doc = suppliers.get(doc_id=id)
    if doc is None:
        raise HTTPException(status_code=404, detail="Proveedor no encontrado.")

    suppliers.remove(doc_ids=[id])
    return MessageResponse(message="Proveedor eliminado correctamente.")
