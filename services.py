"""Shared business logic used by both the API routers and the HTML pages."""
from datetime import date, datetime, timedelta

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.ai_forecast import forecast_stock
from app.ai_price import analyse_medicine, expected_price_model
from app.config import OVERCHARGE_PERCENT
from app.helpers import haversine_km
from app.models import Medicine, Pharmacy, PriceAlert, Stock, StockHistory


def listings_for_medicine(db: Session, medicine_id: int) -> list[dict]:
    """All available listings of one medicine across pharmacies (as plain dicts)."""
    rows = (
        db.query(Stock, Pharmacy)
        .join(Pharmacy, Stock.pharmacy_id == Pharmacy.id)
        .filter(Stock.medicine_id == medicine_id, Stock.qty > 0)
        .all()
    )
    med = db.get(Medicine, medicine_id)
    out = []
    for stock, ph in rows:
        out.append({
            "stock_id": stock.id, "pharmacy_id": ph.id, "name": ph.name,
            "area": ph.area, "city": ph.city, "lat": ph.lat, "lon": ph.lon,
            "phone": ph.phone, "qty": stock.qty, "price": stock.price,
            "reference_price": med.reference_price if med else 0,
            "brand_name": med.brand_name if med else "",
            "generic_name": med.generic_name if med else "",
        })
    return out


def all_reference_rows(db: Session) -> list[dict]:
    """(reference_price, price) pairs of every listing - training data for the ML model."""
    rows = db.query(Medicine.reference_price, Stock.price).join(Stock).all()
    return [{"reference_price": r, "price": p} for r, p in rows]


def analyse_listings(db: Session, medicine_id: int) -> list[dict]:
    """Run the AI fair-price analysis on every listing of one medicine."""
    listings = listings_for_medicine(db, medicine_id)
    model = expected_price_model(all_reference_rows(db))
    return analyse_medicine(listings, model)


def record_alerts(db: Session, medicine_id: int, analyzed: list[dict]) -> int:
    """Store a PriceAlert for each overcharged listing (max one per listing per day)."""
    today = date.today()
    created = 0
    for row in analyzed:
        if row["status"] != "overcharge":
            continue
        exists = (
            db.query(PriceAlert)
            .filter(
                PriceAlert.medicine_id == medicine_id,
                PriceAlert.pharmacy_id == row["pharmacy_id"],
                func.date(PriceAlert.created_at) == today.isoformat(),
            )
            .first()
        )
        if exists:
            continue
        db.add(PriceAlert(
            medicine_id=medicine_id, pharmacy_id=row["pharmacy_id"],
            price=row["price"], expected_price=row["expected_price"],
            extra_percent=row["extra_percent"],
        ))
        created += 1
    if created:
        db.commit()
    return created


def forecast_for_medicine(db: Session, medicine_id: int) -> list[dict]:
    """Shortage forecast for every listing of one medicine."""
    rows = (
        db.query(Stock, Pharmacy)
        .join(Pharmacy, Stock.pharmacy_id == Pharmacy.id)
        .filter(Stock.medicine_id == medicine_id)
        .order_by(Stock.qty.desc())
        .all()
    )
    out = []
    for stock, ph in rows:
        hist = (
            db.query(StockHistory)
            .filter(StockHistory.stock_id == stock.id)
            .order_by(StockHistory.day.asc())
            .limit(14)
            .all()
        )
        points = [(i, h.qty) for i, h in enumerate(hist)]
        fc = forecast_stock(points, stock.qty)
        out.append({
            "pharmacy_id": ph.id, "name": ph.name, "area": ph.area, "city": ph.city,
            "qty": stock.qty, "price": stock.price, **fc,
            "history": [h.qty for h in hist],
        })
    out.sort(key=lambda x: (x["days_left"] is None, x["days_left"] or 9999))
    return out


def all_critical_forecasts(db: Session, limit: int = 8) -> list[dict]:
    """Most urgent stock-outs across all pharmacies (for the admin panel)."""
    result = []
    stocks = db.query(Stock, Pharmacy, Medicine).join(Pharmacy).join(Medicine).all()
    for stock, ph, med in stocks:
        hist = (
            db.query(StockHistory)
            .filter(StockHistory.stock_id == stock.id)
            .order_by(StockHistory.day.asc())
            .limit(14)
            .all()
        )
        fc = forecast_stock([(i, h.qty) for i, h in enumerate(hist)], stock.qty)
        if fc["risk"] in ("critical", "out_of_stock"):
            result.append({
                "medicine_id": med.id, "brand_name": med.brand_name,
                "generic_name": med.generic_name, "pharmacy": ph.name,
                "area": ph.area, "city": ph.city, "qty": stock.qty, **fc,
                "history": [h.qty for h in hist],
            })
    result.sort(key=lambda x: x["days_left"] or 0)
    return result[:limit]


def upsert_stock(db: Session, pharmacy_id: int, medicine_id: int, qty: int, price: float) -> dict:
    """Create/update a listing, append today's history point, then run AI checks."""
    med = db.get(Medicine, medicine_id)
    if not med:
        return {"ok": False, "error": "Medicine not found"}
    stock = db.query(Stock).filter_by(pharmacy_id=pharmacy_id, medicine_id=medicine_id).first()
    if not stock:
        stock = Stock(pharmacy_id=pharmacy_id, medicine_id=medicine_id)
        db.add(stock)
    stock.qty, stock.price = qty, round(price, 2)
    stock.updated_at = datetime.utcnow()
    db.flush()

    today = date.today()
    hist = db.query(StockHistory).filter_by(stock_id=stock.id, day=today).first()
    if hist:
        hist.qty = qty
    else:
        db.add(StockHistory(stock_id=stock.id, day=today, qty=qty))
    db.commit()

    analyzed = analyse_listings(db, medicine_id)
    mine = next((r for r in analyzed if r["pharmacy_id"] == pharmacy_id), None)
    record_alerts(db, medicine_id, analyzed)
    return {"ok": True, "medicine": med.brand_name, "analysis": mine,
            "overcharge_percent": OVERCHARGE_PERCENT}


# ---------------- alternatives engine ----------------
# (keyword in indication -> therapeutic class) used to suggest alternatives
PURPOSE_RULES = [
    ("eye", "Eye Care"),
    ("cancer", "Oncology"),
    ("thyroid", "Thyroid Care"),
    ("diabetes", "Diabetes Care"),
    ("insulin", "Diabetes Care"),
    ("rheumatoid", "Autoimmune (Rx)"),
    ("autoimmune", "Autoimmune (Rx)"),
    ("cholesterol", "Heart & Lipids"),
    ("blood pressure", "Heart & Lipids"),
    ("bp", "Heart & Lipids"),
    ("heart", "Heart & Lipids"),
    ("angina", "Heart & Lipids"),
    ("edema", "Heart & Lipids"),
    ("acidity", "Stomach Care"),
    ("gastric", "Stomach Care"),
    ("gerd", "Stomach Care"),
    ("ulcer", "Stomach Care"),
    ("nausea", "Stomach Care"),
    ("asthma", "Respiratory"),
    ("cough", "Respiratory"),
    ("cold", "Respiratory"),
    ("flu", "Respiratory"),
    ("congestion", "Respiratory"),
    ("allergy", "Allergy"),
    ("hay fever", "Allergy"),
    ("itching", "Allergy"),
    ("rhinitis", "Allergy"),
    ("infection", "Anti-infective"),
    ("fever", "Pain & Fever"),
    ("pain", "Pain & Fever"),
    ("arthritis", "Pain & Fever"),
    ("inflammation", "Pain & Fever"),
    ("anemia", "Vitamins & Supplements"),
    ("iron", "Vitamins & Supplements"),
    ("vitamin", "Vitamins & Supplements"),
    ("calcium", "Vitamins & Supplements"),
    ("bone", "Vitamins & Supplements"),
    ("immunity", "Vitamins & Supplements"),
    ("dehydration", "Rehydration"),
]


def molecule_base(generic_name: str) -> str:
    """Normalise a molecule name: 'Paracetamol (Syrup)' and 'Paracetamol (SR)'
    both become 'paracetamol' so family variants still match."""
    return generic_name.split("(")[0].strip().lower()


def purpose_class(indication: str) -> str:
    """Therapeutic class of a medicine from its indication text."""
    low = indication.lower()
    for kw, cls in PURPOSE_RULES:
        if kw in low:
            return cls
    return "General"


def get_alternatives(db: Session, med: Medicine, lat: float | None = None,
                     lon: float | None = None, radius_km: float = 1.0,
                     limit: int = 6) -> list[dict]:
    """Alternatives for a medicine, best matches first:
    1. Same molecule (generic name)
    2. Same therapeutic purpose (indication class)
    3. Similar dosage form (fallback so every medicine has alternatives)
    Each result includes live availability (in stock where) and, when the user
    location is given, whether it is available within radius_km."""
    all_meds = db.query(Medicine).all()
    alts: list[dict] = []
    used = {med.id}

    base = molecule_base(med.generic_name)
    for m in all_meds:  # 1. same molecule (family-normalised)
        if m.id not in used and molecule_base(m.generic_name) == base:
            alts.append({"med": m, "match": "Same molecule"})
            used.add(m.id)

    if len(alts) < limit:  # 2. same purpose
        pc = purpose_class(med.indication)
        for m in all_meds:
            if len(alts) >= limit:
                break
            if m.id not in used and purpose_class(m.indication) == pc:
                alts.append({"med": m, "match": "Same purpose"})
                used.add(m.id)

    if not alts:  # 3. similar dosage form fallback
        for m in all_meds:
            if len(alts) >= limit:
                break
            if m.id not in used and m.dosage_form == med.dosage_form:
                alts.append({"med": m, "match": "Similar type"})
                used.add(m.id)

    alts = alts[:limit]
    ids = [a["med"].id for a in alts]
    avail = {i: {"count": 0, "min_price": None, "nearest": None} for i in ids}
    if ids:
        rows = (
            db.query(Stock, Pharmacy)
            .join(Pharmacy, Stock.pharmacy_id == Pharmacy.id)
            .filter(Stock.medicine_id.in_(ids), Stock.qty > 0)
            .all()
        )
        for s, p in rows:
            a = avail[s.medicine_id]
            a["count"] += 1
            a["min_price"] = s.price if a["min_price"] is None else min(a["min_price"], s.price)
            if lat is not None and lon is not None:
                d = haversine_km(lat, lon, p.lat, p.lon)
                a["nearest"] = d if a["nearest"] is None else min(a["nearest"], d)

    out = []
    for a in alts:
        m, v = a["med"], avail[a["med"].id]
        near = (v["nearest"] is not None and v["nearest"] <= radius_km) if lat is not None else v["count"] > 0
        out.append({
            "id": m.id, "brand_name": m.brand_name, "generic_name": m.generic_name,
            "manufacturer": m.manufacturer, "strength": m.strength,
            "reference_price": m.reference_price, "match": a["match"],
            "available_count": v["count"], "min_price": v["min_price"],
            "nearest_km": v["nearest"], "near_available": near,
        })
    out.sort(key=lambda x: (not x["near_available"],
                            x["nearest_km"] if x["nearest_km"] is not None else 999))
    return out
