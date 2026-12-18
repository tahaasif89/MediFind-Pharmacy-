"""Public API endpoints (no login needed)."""
from sqlalchemy import func

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.config import APP_NAME, OVERCHARGE_PERCENT, VERSION
from app.database import get_db
from app.helpers import cache, haversine_km
from app.models import Medicine, Pharmacy, Stock
from app.dose_guidance import dosage_for
from app.knn_finder import nearest_stores_with_medicine
from app.services import (all_reference_rows, analyse_listings,
                          get_alternatives, record_alerts)

router = APIRouter(prefix="/api", tags=["Public API"])


@router.get("/health")
def health():
    return {"status": "ok", "app": APP_NAME, "version": VERSION}


@router.get("/stats")
def stats(db: Session = Depends(get_db)):
    """Public numbers - shown on the home page and used for quick health checks."""
    listings = db.query(Stock).count()
    avg_premium = (
        db.query(func.avg((Stock.price - Medicine.reference_price) / Medicine.reference_price * 100))
        .select_from(Stock)
        .join(Medicine, Stock.medicine_id == Medicine.id)
        .scalar()
    )
    overcharged = (
        db.query(Stock).join(Medicine, Stock.medicine_id == Medicine.id)
        .filter(Stock.price > Medicine.reference_price * (1 + OVERCHARGE_PERCENT / 100))
        .count()
    )
    return {
        "medicines": db.query(Medicine).count(),
        "pharmacies": db.query(Pharmacy).count(),
        "listings": listings,
        "avg_premium_percent": round(float(avg_premium or 0), 1),
        "overcharged_listings": overcharged,
    }


@router.get("/medicines/search")
def search(
    q: str = Query(default="", max_length=80),
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=10, ge=1, le=50),
    db: Session = Depends(get_db),
):
    """Search medicines by brand or generic name (paginated, cached for speed)."""
    key = f"search|{q.lower()}|{page}|{limit}"
    hit = cache.get(key)
    if hit:
        return hit

    query = db.query(Medicine)
    if q.strip():
        like = f"%{q.strip()}%"
        query = query.filter(
            Medicine.brand_name.ilike(like) | Medicine.generic_name.ilike(like)
        )
    total = query.count()
    items = (
        query.order_by(Medicine.brand_name.asc())
        .offset((page - 1) * limit)
        .limit(limit)
        .all()
    )
    result = {
        "items": [
            {
                "id": m.id, "brand_name": m.brand_name, "generic_name": m.generic_name,
                "manufacturer": m.manufacturer, "strength": m.strength,
                "dosage_form": m.dosage_form, "indication": m.indication,
                "prescription_required": m.prescription_required,
                "reference_price": m.reference_price,
            }
            for m in items
        ],
        "total": total,
        "page": page,
        "pages": max(1, (total + limit - 1) // limit),
    }
    cache.set(key, result)
    return result


@router.get("/medicines/{medicine_id}")
def medicine_detail(medicine_id: int, db: Session = Depends(get_db)):
    med = db.get(Medicine, medicine_id)
    if not med:
        raise HTTPException(404, "Medicine not found")
    generics = (
        db.query(Medicine)
        .filter(Medicine.generic_name == med.generic_name, Medicine.id != med.id)
        .order_by(Medicine.reference_price.asc())
        .limit(6)
        .all()
    )
    return {
        "id": med.id, "brand_name": med.brand_name, "generic_name": med.generic_name,
        "manufacturer": med.manufacturer, "strength": med.strength,
        "dosage_form": med.dosage_form, "indication": med.indication,
        "prescription_required": med.prescription_required,
        "reference_price": med.reference_price, "price_source": med.price_source,
        "dosage_guide": dosage_for(med.indication),
        "generic_alternatives": [
            {"id": g.id, "brand_name": g.brand_name, "reference_price": g.reference_price}
            for g in generics
        ],
    }


@router.get("/medicines/{medicine_id}/pharmacies")
def medicine_pharmacies(
    medicine_id: int,
    lat: float | None = Query(default=None, ge=-90, le=90),
    lon: float | None = Query(default=None, ge=-180, le=180),
    db: Session = Depends(get_db),
):
    """Where is this medicine available? Prices are checked by the AI fair-price module.
    Optional lat/lon -> adds real distance (haversine) and sorts by distance."""
    med = db.get(Medicine, medicine_id)
    if not med:
        raise HTTPException(404, "Medicine not found")
    rows = analyse_listings(db, medicine_id)
    record_alerts(db, medicine_id, rows)
    if lat is not None and lon is not None:
        for r in rows:
            r["distance_km"] = haversine_km(lat, lon, r["lat"], r["lon"])
        rows.sort(key=lambda r: r["distance_km"])
    else:
        rows.sort(key=lambda r: r["price"])
    return {
        "medicine": {"id": med.id, "brand_name": med.brand_name, "generic_name": med.generic_name},
        "fair_count": sum(1 for r in rows if r["status"] == "fair"),
        "overcharge_count": sum(1 for r in rows if r["status"] == "overcharge"),
        "listings": rows,
    }


@router.get("/pharmacies")
def pharmacies(db: Session = Depends(get_db)):
    return [
        {"id": p.id, "name": p.name, "area": p.area, "city": p.city,
         "lat": p.lat, "lon": p.lon, "phone": p.phone, "open_hours": p.open_hours}
        for p in db.query(Pharmacy).order_by(Pharmacy.city).all()
    ]


@router.get("/medicines/{medicine_id}/alternatives")
def medicine_alternatives(
    medicine_id: int,
    lat: float | None = Query(default=None, ge=-90, le=90),
    lon: float | None = Query(default=None, ge=-180, le=180),
    db: Session = Depends(get_db),
):
    """Alternatives (same molecule / same purpose) with live availability.
    With lat/lon it also says which alternatives are available near the user."""
    med = db.get(Medicine, medicine_id)
    if not med:
        raise HTTPException(404, "Medicine not found")
    return {
        "medicine": {"id": med.id, "brand_name": med.brand_name,
                     "generic_name": med.generic_name},
        "alternatives": get_alternatives(db, med, lat, lon, radius_km=1.0, limit=6),
    }


@router.get("/pharmacies/near")
def pharmacies_near(
    lat: float = Query(ge=-90, le=90),
    lon: float = Query(ge=-180, le=180),
    radius_km: float = Query(default=1.0, ge=0.1, le=50),
    medicine_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
):
    """All pharmacies inside radius_km around (lat, lon). If medicine_id is given:
    has_medicine=true -> price/qty, otherwise alternatives_here lists which
    alternative brands that pharmacy currently has in stock."""
    med = db.get(Medicine, medicine_id) if medicine_id else None
    if medicine_id and not med:
        raise HTTPException(404, "Medicine not found")

    ph_map: dict[int, dict[int, tuple[float, int]]] = {}
    alt_names: dict[int, str] = {}
    if med:
        alt_names = {a["id"]: a["brand_name"]
                     for a in get_alternatives(db, med, lat, lon, radius_km=radius_km, limit=6)}
        rows = (
            db.query(Stock, Pharmacy)
            .join(Pharmacy, Stock.pharmacy_id == Pharmacy.id)
            .filter(Stock.medicine_id.in_([med.id] + list(alt_names)), Stock.qty > 0)
            .all()
        )
        for s, p in rows:
            ph_map.setdefault(p.id, {})[s.medicine_id] = (s.price, s.qty)

    counts = dict(
        db.query(Stock.pharmacy_id, func.count())
        .filter(Stock.qty > 0)
        .group_by(Stock.pharmacy_id)
        .all()
    )

    result = []
    for p in db.query(Pharmacy).all():
        d = haversine_km(lat, lon, p.lat, p.lon)
        if d > radius_km:
            continue
        item = {
            "id": p.id, "name": p.name, "area": p.area, "city": p.city,
            "phone": p.phone, "open_hours": p.open_hours,
            "lat": p.lat, "lon": p.lon, "distance_km": d,
            "medicines_in_stock": counts.get(p.id, 0),
        }
        if med:
            mine = ph_map.get(p.id, {})
            if med.id in mine:
                price, qty = mine[med.id]
                item.update(has_medicine=True, price=price, qty=qty)
            else:
                item.update(has_medicine=False,
                            alternatives_here=[alt_names[i] for i in mine if i in alt_names][:3])
        result.append(item)

    result.sort(key=lambda x: x["distance_km"])
    return {"radius_km": radius_km, "center": {"lat": lat, "lon": lon},
            "count": len(result), "pharmacies": result}


@router.get("/ai/nearest-stores/{medicine_id}")
def ai_nearest_stores(
    medicine_id: int,
    lat: float = Query(ge=-90, le=90),
    lon: float = Query(ge=-180, le=180),
    k: int = Query(default=5, ge=1, le=10),
    db: Session = Depends(get_db),
):
    """KNN store finder (sklearn NearestNeighbors, haversine metric):
    the k stores geographically closest to the user that have this
    medicine in stock - nearest first, with Google Maps directions."""
    if not db.get(Medicine, medicine_id):
        raise HTTPException(404, "Medicine not found")
    return nearest_stores_with_medicine(db, medicine_id, lat, lon, k=k)
