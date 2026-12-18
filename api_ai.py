"""AI endpoints - fair price check + shortage forecast (the project's highlight)."""
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.ai_price import expected_price_model
from app.config import CRITICAL_DAYS, OVERCHARGE_PERCENT, WARNING_DAYS
from app.database import get_db
from app.models import Medicine
from app.services import (all_critical_forecasts, analyse_listings,
                          all_reference_rows, forecast_for_medicine,
                          record_alerts)

router = APIRouter(prefix="/api/ai", tags=["AI Modules"])


@router.get("/price-check/{medicine_id}")
def price_check(medicine_id: int, db: Session = Depends(get_db)):
    """Is every pharmacy selling this medicine at a fair price? (AI analysis)"""
    med = db.get(Medicine, medicine_id)
    if not med:
        raise HTTPException(404, "Medicine not found")
    rows = analyse_listings(db, medicine_id)
    record_alerts(db, medicine_id, rows)
    model = expected_price_model(all_reference_rows(db))
    return {
        "medicine": {"id": med.id, "brand_name": med.brand_name, "generic_name": med.generic_name,
                     "reference_price": med.reference_price},
        "overcharge_threshold_percent": OVERCHARGE_PERCENT,
        "ml_model": "LinearRegression(reference_price -> market price)",
        "ml_trained_on_listings": len(all_reference_rows(db)),
        "summary": {
            "listings": len(rows),
            "fair": sum(1 for r in rows if r["status"] == "fair"),
            "overcharge": sum(1 for r in rows if r["status"] == "overcharge"),
            "market_median": rows[0]["expected_price"] if rows else None,
        },
        "listings": rows,
    }


@router.get("/shortage-forecast")
def shortage_forecast(
    medicine_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
):
    """Predict stock-outs. Pass medicine_id for one medicine, or get the most
    urgent predictions across all pharmacies (risk levels: critical <= 7 days,
    warning <= 14 days)."""
    if medicine_id:
        med = db.get(Medicine, medicine_id)
        if not med:
            raise HTTPException(404, "Medicine not found")
        rows = forecast_for_medicine(db, medicine_id)
        return {
            "medicine": {"id": med.id, "brand_name": med.brand_name},
            "critical_days": CRITICAL_DAYS, "warning_days": WARNING_DAYS,
            "forecasts": rows,
        }
    return {
        "critical_days": CRITICAL_DAYS, "warning_days": WARNING_DAYS,
        "most_urgent": all_critical_forecasts(db, limit=10),
    }
