import csv
import io
import logging
import sys
from pathlib import Path
from typing import Any, Optional

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import Response

from auth.security import get_current_user
from models import AnalysisResponse

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "packages" / "shared"))

from incidents_analysis import (
    INVALID_RULES,
    build_export_rows,
    calculate_metrics,
    find_missing_columns,
    parse_csv_text,
)


router = APIRouter(prefix="/api/incidents", tags=["incidents"])
logger = logging.getLogger(__name__)
last_analysis: Optional[dict[str, object]] = None


@router.post("/analyze", response_model=AnalysisResponse)
async def analyze(
    file: UploadFile = File(...),
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, object]:
    global last_analysis

    if not (file.filename or "").lower().endswith(".csv"):
        raise HTTPException(status_code=400, detail="El archivo debe terminar en .csv.")

    try:
        content = await file.read()
        text = content.decode("utf-8-sig")
    except OSError:
        logger.exception("No se pudo leer el archivo CSV subido.")
        raise HTTPException(
            status_code=500, detail="No se pudo leer el archivo. Inténtalo de nuevo."
        ) from None
    except UnicodeDecodeError:
        raise HTTPException(
            status_code=400, detail="El archivo debe ser texto con codificación UTF-8."
        ) from None

    if not text.strip():
        raise HTTPException(status_code=400, detail="El archivo est\u00e1 vac\u00edo.")

    try:
        missing_columns = find_missing_columns(text)
        if missing_columns:
            raise HTTPException(
                status_code=400,
                detail=f"Faltan columnas del CSV: {', '.join(missing_columns)}.",
            )
        records = parse_csv_text(text)
    except csv.Error:
        raise HTTPException(status_code=400, detail="El archivo CSV no es v\u00e1lido.") from None

    if not records:
        raise HTTPException(status_code=400, detail="El archivo CSV no contiene registros.")

    metrics = calculate_metrics(records)
    last_analysis = metrics
    return {
        "metrics": metrics,
        "invalid_rules": [
            {"code": code, "label": label} for code, label in INVALID_RULES
        ],
    }


@router.get(
    "/results/export",
    response_class=Response,
    response_model=None,
    responses={200: {"content": {"text/csv": {}}, "description": "Archivo CSV con el último análisis"}},
)
def export_results(
    current_user: dict[str, Any] = Depends(get_current_user),
) -> Response:
    if last_analysis is None:
        raise HTTPException(
            status_code=404, detail="Todav\u00eda no hay ning\u00fan an\u00e1lisis para exportar."
        )

    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(("metric", "value", "percentage"))
    writer.writerows(build_export_rows(last_analysis))
    return Response(
        content=output.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="results.csv"'},
    )