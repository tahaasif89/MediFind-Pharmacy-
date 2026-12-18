"""Admin API - system overview, alerts, AI insights (JWT, admin role only)."""
from fastapi import APIRouter, Depends
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.auth import require_admin
from app.config import OVERCHARGE_PERCENT
from app.database import get_db
from app.models import Medicine, Pharmacy, PriceAlert, Stock, User
from app.services import all_critical_forecasts

router = APIRouter(prefix="/api/admin", tags=["Admin API"])


@router.get("/overview")
def overview(db: Session = Depends(get_db), user=Depends(require_admin)):
    alerts = (
        db.query(PriceAlert, Medicine, Pharmacy)
        .join(Medicine, PriceAlert.medicine_id == Medicine.id)
        .join(Pharmacy, PriceAlert.pharmacy_id == Pharmacy.id)
        .order_by(PriceAlert.created_at.desc())
        .limit(10)
        .all()
    )
    worst = (
        db.query(Stock, Medicine, Pharmacy)
        .join(Medicine, Stock.medicine_id == Medicine.id)
        .join(Pharmacy, Stock.pharmacy_id == Pharmacy.id)
        .filter(Stock.qty > 0)
        .order_by(((Stock.price - Medicine.reference_price) / Medicine.reference_price).desc())
        .limit(5)
        .all()
    )
    return {
        "counts": {
            "medicines": db.query(Medicine).count(),
            "pharmacies": db.query(Pharmacy).count(),
            "users": db.query(User).count(),
            "listings": db.query(Stock).count(),
            "alerts": db.query(PriceAlert).count(),
        },
        "avg_premium_percent": round(float(
            db.query(func.avg((Stock.price - Medicine.reference_price) / Medicine.reference_price * 100))
            .select_from(Stock).join(Medicine, Stock.medicine_id == Medicine.id).scalar() or 0
        ), 1),
        "overcharge_threshold_percent": OVERCHARGE_PERCENT,
        "recent_alerts": [
            {"medicine": m.brand_name, "pharmacy": p.name, "city": p.city,
             "price": a.price, "expected_price": a.expected_price,
             "extra_percent": a.extra_percent, "created_at": a.created_at}
            for a, m, p in alerts
        ],
        "worst_overcharges": [
            {"medicine": m.brand_name, "pharmacy": p.name, "city": p.city,
             "price": s.price, "reference_price": m.reference_price,
             "extra_percent": round((s.price - m.reference_price) / m.reference_price * 100, 1)}
            for s, m, p in worst
        ],
        "critical_forecasts": all_critical_forecasts(db, limit=8),
    }
