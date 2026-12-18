"""Pharmacy API - JWT protected: manage own stock, see own alerts."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.auth import require_pharmacy
from app.database import get_db
from app.models import Medicine, PriceAlert, Stock
from app.schemas import StockIn
from app.services import record_alerts, analyse_listings, upsert_stock

router = APIRouter(prefix="/api/pharmacy", tags=["Pharmacy API"])


def _own_pharmacy_id(user) -> int | None:
    return user.pharmacy_id if user.role == "pharmacy" else None


@router.get("/stocks")
def my_stocks(db: Session = Depends(get_db), user=Depends(require_pharmacy)):
    ph_id = _own_pharmacy_id(user)
    if not ph_id:
        raise HTTPException(400, "Admin has no pharmacy - use the admin API")
    rows = (
        db.query(Stock, Medicine)
        .join(Medicine, Stock.medicine_id == Medicine.id)
        .filter(Stock.pharmacy_id == ph_id)
        .order_by(Medicine.brand_name.asc())
        .all()
    )
    return [
        {"medicine_id": m.id, "brand_name": m.brand_name, "generic_name": m.generic_name,
         "strength": m.strength, "reference_price": m.reference_price,
         "qty": s.qty, "price": s.price}
        for s, m in rows
    ]


@router.post("/stocks")
def update_stock(body: StockIn, db: Session = Depends(get_db), user=Depends(require_pharmacy)):
    """Add or update one listing. The AI price-check runs automatically and a
    PriceAlert is created if the new price is too high."""
    ph_id = _own_pharmacy_id(user)
    if not ph_id:
        raise HTTPException(400, "Admin has no pharmacy - pass pharmacy listing via admin API")
    result = upsert_stock(db, ph_id, body.medicine_id, body.qty, body.price)
    if not result["ok"]:
        raise HTTPException(404, result["error"])
    analysis = result["analysis"] or {}
    return {
        "message": f"Stock updated for {result['medicine']}",
        "ai_status": analysis.get("status", "unknown"),
        "expected_price": analysis.get("expected_price"),
        "extra_percent": analysis.get("extra_percent"),
        "overcharge_threshold_percent": result["overcharge_percent"],
        "alert_created": analysis.get("status") == "overcharge",
    }


@router.get("/alerts")
def my_alerts(db: Session = Depends(get_db), user=Depends(require_pharmacy)):
    ph_id = _own_pharmacy_id(user)
    if not ph_id:
        raise HTTPException(400, "Admin has no pharmacy")
    rows = (
        db.query(PriceAlert, Medicine)
        .join(Medicine, PriceAlert.medicine_id == Medicine.id)
        .filter(PriceAlert.pharmacy_id == ph_id)
        .order_by(PriceAlert.created_at.desc())
        .limit(20)
        .all()
    )
    return [
        {"medicine": m.brand_name, "price": a.price, "expected_price": a.expected_price,
         "extra_percent": a.extra_percent, "created_at": a.created_at}
        for a, m in rows
    ]
