"""HTML pages (Jinja2): public website + pharmacy/admin dashboards (cookie login)."""
import os

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from app.auth import create_token, get_current_user, verify_password
from app.config import APP_TAGLINE, BASE_DIR, COOKIE_NAME, OVERCHARGE_PERCENT
from app.database import get_db
from app.helpers import haversine_km
from app.models import Medicine, Pharmacy, PriceAlert, Stock, User
from app.dose_guidance import dosage_for
from app.knn_finder import nearest_for_many, nearest_stores_with_medicine
from app.models import User
from app.services import (all_critical_forecasts, analyse_listings,
                          forecast_for_medicine, get_alternatives,
                          record_alerts)

templates = Jinja2Templates(directory=os.path.join(BASE_DIR, "templates"))
router = APIRouter(tags=["Pages"])


def page(request: Request, name: str, ctx: dict, user=None):
    ctx.update({"request": request, "app_name": "Dawa Finder", "tagline": APP_TAGLINE,
                "user": user, "overcharge_percent": OVERCHARGE_PERCENT})
    return templates.TemplateResponse(request, name, ctx)  # starlette >=0.36 signature


# ---------------- home + search ----------------
@router.get("/", response_class=HTMLResponse)
def home(request: Request, q: str = "", page_no: int = 1,
               lat: float | None = None, lon: float | None = None,
               db: Session = Depends(get_db)):
    results, total = None, 0
    if q.strip():
        like = f"%{q.strip()}%"
        query = db.query(Medicine).filter(
            Medicine.brand_name.ilike(like) | Medicine.generic_name.ilike(like)
        )
        total = query.count()
        results = query.order_by(Medicine.brand_name.asc()).offset((page_no - 1) * 10).limit(10).all()
    nearest_map = {}
    if results and lat is not None and lon is not None:
        nearest_map = nearest_for_many(db, [m.id for m in results], lat, lon)
    listings = db.query(Stock).count()
    over = (
        db.query(Stock).join(Medicine, Stock.medicine_id == Medicine.id)
        .filter(Stock.price > Medicine.reference_price * (1 + OVERCHARGE_PERCENT / 100))
        .count()
    )
    stats = {
        "medicines": db.query(Medicine).count(),
        "pharmacies": db.query(Pharmacy).count(),
        "listings": listings,
        "overcharged": over,
    }
    return page(request, "index.html",
                {"results": results, "q": q, "total": total, "page_no": page_no,
                 "stats": stats, "nearest_map": nearest_map,
                 "lat": lat, "lon": lon},
                user=get_current_user(request, db))


# ---------------- medicine detail ----------------
@router.get("/medicine/{medicine_id}", response_class=HTMLResponse)
def medicine_view(request: Request, medicine_id: int,
                  lat: float | None = None, lon: float | None = None,
                  db: Session = Depends(get_db)):
    med = db.get(Medicine, medicine_id)
    if not med:
        return RedirectResponse("/", status_code=302)
    rows = analyse_listings(db, medicine_id)
    record_alerts(db, medicine_id, rows)
    if lat is not None and lon is not None:
        for r in rows:
            r["distance_km"] = haversine_km(lat, lon, r["lat"], r["lon"])
        rows.sort(key=lambda r: r["distance_km"])
    else:
        rows.sort(key=lambda r: r["price"])
    forecasts = forecast_for_medicine(db, medicine_id)
    alternatives = get_alternatives(db, med, lat, lon, radius_km=2.0, limit=6)
    not_near = (lat is not None and lon is not None
                and sum(1 for r in rows if r.get("distance_km", 999) <= 2.0) == 0)
    # KNN store finder: nearest stores that actually have this medicine
    knn = None
    if lat is not None and lon is not None:
        knn = nearest_stores_with_medicine(db, medicine_id, lat, lon, k=5)
    return page(request, "medicine.html", {
        "med": med, "rows": rows, "forecasts": forecasts, "alternatives": alternatives,
        "not_near": not_near, "lat": lat, "lon": lon,
        "knn": knn, "dose": dosage_for(med.indication),
        "fair": sum(1 for r in rows if r["status"] == "fair"),
        "over": sum(1 for r in rows if r["status"] == "overcharge"),
    }, user=get_current_user(request, db))


# ---------------- nearby map page ----------------
@router.get("/nearby", response_class=HTMLResponse)
def nearby_map(request: Request, medicine_id: int | None = None,
               db: Session = Depends(get_db)):
    meds = db.query(Medicine).order_by(Medicine.brand_name.asc()).all()
    med = db.get(Medicine, medicine_id) if medicine_id else None
    return page(request, "nearby.html", {
        "meds": meds, "med": med, "medicine_id": medicine_id or "",
    }, user=get_current_user(request, db))


# ---------------- login / logout ----------------
@router.get("/login", response_class=HTMLResponse)
def login_form(request: Request, msg: str = "", err: str = ""):
    return page(request, "login.html", {"msg": msg, "err": err})


@router.post("/login")
def login_submit(request: Request, username: str = Form(...), password: str = Form(...),
                 db: Session = Depends(get_db)):
    user = db.query(User).filter_by(username=username.strip()).first()
    if not user or not verify_password(password, user.password_hash):
        return RedirectResponse("/login?err=Invalid+username+or+password", status_code=302)
    redirect = "/admin" if user.role == "admin" else "/pharmacy"
    resp = RedirectResponse(redirect, status_code=302)
    resp.set_cookie(COOKIE_NAME, create_token(user), httponly=True, max_age=12 * 3600)
    return resp


@router.post("/logout")
def logout():
    resp = RedirectResponse("/login", status_code=302)
    resp.delete_cookie(COOKIE_NAME)
    return resp


# ---------------- pharmacy dashboard ----------------
@router.get("/pharmacy", response_class=HTMLResponse)
def pharmacy_dashboard(request: Request, msg: str = "", err: str = "",
                       db: Session = Depends(get_db)):
    user = get_current_user(request, db)
    if not user or user.role not in ("admin", "pharmacy") or not user.pharmacy_id:
        return RedirectResponse("/login", status_code=302)
    ph = user.pharmacy
    stocks = (
        db.query(Stock, Medicine)
        .join(Medicine, Stock.medicine_id == Medicine.id)
        .filter(Stock.pharmacy_id == ph.id)
        .order_by(Medicine.brand_name.asc()).all()
    )
    analyzed_rows = []
    for stock, med in stocks:
        rows = analyse_listings(db, med.id)
        mine = next((r for r in rows if r["pharmacy_id"] == ph.id), {})
        analyzed_rows.append({
            "medicine_id": med.id, "brand_name": med.brand_name, "strength": med.strength,
            "reference_price": med.reference_price, "qty": stock.qty, "price": stock.price,
            "ai_status": mine.get("status", "n/a"), "extra_percent": mine.get("extra_percent", 0),
        })
    alerts = (
        db.query(PriceAlert, Medicine)
        .join(Medicine, PriceAlert.medicine_id == Medicine.id)
        .filter(PriceAlert.pharmacy_id == ph.id)
        .order_by(PriceAlert.created_at.desc()).limit(8).all()
    )
    medicines = db.query(Medicine).order_by(Medicine.brand_name.asc()).all()
    return page(request, "dashboard_pharmacy.html", {
        "ph": ph, "rows": analyzed_rows, "alerts": alerts, "medicines": medicines,
        "msg": msg, "err": err,
    }, user=user)


@router.post("/pharmacy/stocks")
def pharmacy_update(request: Request, medicine_id: int = Form(...), qty: int = Form(...),
                    price: float = Form(...), db: Session = Depends(get_db)):
    user = get_current_user(request, db)
    if not user or not user.pharmacy_id:
        return RedirectResponse("/login", status_code=302)
    result = upsert_stock(db, user.pharmacy_id, medicine_id, qty, price)
    if not result["ok"]:
        return RedirectResponse("/pharmacy?err=" + result["error"].replace(" ", "+"), status_code=302)
    status = (result["analysis"] or {}).get("status", "unknown")
    if status == "overcharge":
        msg = f"Stock saved - WARNING: AI flagged your price as OVERCHARGED (>{OVERCHARGE_PERCENT}% above market). An alert was sent to the admin."
    else:
        msg = f"Stock saved for {result['medicine']} - AI price check: FAIR"
    return RedirectResponse("/pharmacy?msg=" + msg.replace(" ", "+"), status_code=302)


# ---------------- admin panel (sidebar pages) ----------------
def _admin_guard(request: Request, db: Session):
    user = get_current_user(request, db)
    if not user or user.role != "admin":
        return None, None
    return user, None


def _admin_page(request: Request, name: str, ctx: dict):
    ctx["section"] = name.split(".")[0]
    return page(request, name, ctx)


@router.get("/admin", response_class=HTMLResponse)
def admin_dashboard(request: Request, db: Session = Depends(get_db)):
    user, red = _admin_guard(request, db)
    if red:
        return red
    from sqlalchemy import func

    cities = db.query(Pharmacy.city).distinct().count()
    counts = {
        "medicines": db.query(Medicine).count(),
        "pharmacies": db.query(Pharmacy).count(),
        "cities": cities,
        "listings": db.query(Stock).count(),
        "alerts": db.query(PriceAlert).count(),
    }
    alerts = (
        db.query(PriceAlert, Medicine, Pharmacy)
        .join(Medicine, PriceAlert.medicine_id == Medicine.id)
        .join(Pharmacy, PriceAlert.pharmacy_id == Pharmacy.id)
        .order_by(PriceAlert.created_at.desc()).limit(5).all()
    )
    critical = all_critical_forecasts(db, limit=6)
    avg_premium = round(float(
        db.query(func.avg((Stock.price - Medicine.reference_price) / Medicine.reference_price * 100))
        .select_from(Stock).join(Medicine, Stock.medicine_id == Medicine.id).scalar() or 0), 1)
    return _admin_page(request, "admin_dashboard.html", {
        "counts": counts, "alerts": alerts, "critical": critical,
        "avg_premium": avg_premium,
    })


@router.get("/admin/pharmacies", response_class=HTMLResponse)
def admin_pharmacies(request: Request, edit: int | None = None,
                     db: Session = Depends(get_db)):
    user, red = _admin_guard(request, db)
    if red:
        return red
    phs = (
        db.query(Pharmacy)
        .outerjoin(Stock, Stock.pharmacy_id == Pharmacy.id)
        .group_by(Pharmacy.id)
        .order_by(Pharmacy.city.asc())
        .all()
    )
    listings = dict(
        db.query(Stock.pharmacy_id, func_count())
        .group_by(Stock.pharmacy_id).all()
    )
    ph_list = []
    for p_ in phs:
        ph_list.append({
            "obj": p_, "listings": listings.get(p_.id, 0),
        })
    edit_ph = db.get(Pharmacy, edit) if edit else None
    return _admin_page(request, "admin_pharmacies.html",
                       {"phs": ph_list, "edit_ph": edit_ph})


def func_count():
    from sqlalchemy import func
    return func.count(Stock.id)


@router.post("/admin/pharmacies/save")
def admin_pharmacy_save(request: Request, id: int | None = Form(default=None),
                        name: str = Form(...), area: str = Form(...),
                        city: str = Form(...), lat: float = Form(...),
                        lon: float = Form(...), phone: str = Form(""),
                        open_hours: str = Form("9:00 AM - 11:00 PM"),
                        delivery_available: str = Form(""),
                        delivery_fee: float = Form(0), min_order: float = Form(0),
                        db: Session = Depends(get_db)):
    user, red = _admin_guard(request, db)
    if red:
        return red
    ph = db.get(Pharmacy, id) if id else None
    if not ph:
        ph = Pharmacy(name=name)
        db.add(ph)
    ph.name, ph.area, ph.city = name, area, city
    ph.lat, ph.lon, ph.phone = lat, lon, phone
    ph.open_hours = open_hours or "9:00 AM - 11:00 PM"
    ph.delivery_available = bool(delivery_available)
    ph.delivery_fee, ph.min_order = delivery_fee, min_order
    db.commit()
    return RedirectResponse("/admin/pharmacies", status_code=302)


@router.post("/admin/pharmacies/delete")
def admin_pharmacy_delete(request: Request, id: int = Form(...),
                          db: Session = Depends(get_db)):
    user, red = _admin_guard(request, db)
    if red:
        return red
    ph = db.get(Pharmacy, id)
    if ph:
        db.delete(ph)
        db.commit()
    return RedirectResponse("/admin/pharmacies", status_code=302)


@router.get("/admin/medicines", response_class=HTMLResponse)
def admin_medicines(request: Request, q: str = "", page_no: int = 1,
                    edit: int | None = None, db: Session = Depends(get_db)):
    user, red = _admin_guard(request, db)
    if red:
        return red
    query = db.query(Medicine)
    if q.strip():
        like = f"%{q.strip()}%"
        query = query.filter(Medicine.brand_name.ilike(like) | Medicine.generic_name.ilike(like))
    total = query.count()
    meds = query.order_by(Medicine.brand_name.asc()).offset((page_no - 1) * 12).limit(12).all()
    ids = [m.id for m in meds]
    stores = dict(
        db.query(Stock.medicine_id, func_count_med())
        .filter(Stock.medicine_id.in_(ids or [0]), Stock.qty > 0)
        .group_by(Stock.medicine_id).all()
    ) if ids else {}
    med_list = [{"obj": m, "stores": stores.get(m.id, 0)} for m in meds]
    edit_med = db.get(Medicine, edit) if edit else None
    return _admin_page(request, "admin_medicines.html", {
        "meds": med_list, "total": total, "q": q, "page_no": page_no,
        "pages": max(1, (total + 11) // 12), "edit_med": edit_med,
    })


def func_count_med():
    from sqlalchemy import func
    return func.count(Stock.id)


@router.post("/admin/medicines/save")
def admin_medicine_save(request: Request, id: int | None = Form(default=None),
                        brand_name: str = Form(...), generic_name: str = Form(...),
                        manufacturer: str = Form(...), strength: str = Form(""),
                        dosage_form: str = Form("Tablet"), indication: str = Form(""),
                        prescription_required: str = Form("No"),
                        reference_price: float = Form(...),
                        db: Session = Depends(get_db)):
    user, red = _admin_guard(request, db)
    if red:
        return red
    med = db.get(Medicine, id) if id else None
    if not med:
        med = Medicine(brand_name=brand_name)
        med.price_source = "admin_added"
        db.add(med)
    med.brand_name, med.generic_name = brand_name, generic_name
    med.manufacturer, med.strength = manufacturer, strength
    med.dosage_form, med.indication = dosage_form, indication
    med.prescription_required = prescription_required or "No"
    med.reference_price = reference_price
    db.commit()
    return RedirectResponse("/admin/medicines", status_code=302)


@router.post("/admin/medicines/delete")
def admin_medicine_delete(request: Request, id: int = Form(...),
                          db: Session = Depends(get_db)):
    user, red = _admin_guard(request, db)
    if red:
        return red
    med = db.get(Medicine, id)
    if med:
        db.delete(med)
        db.commit()
    return RedirectResponse("/admin/medicines", status_code=302)


@router.get("/admin/alerts", response_class=HTMLResponse)
def admin_alerts(request: Request, db: Session = Depends(get_db)):
    user, red = _admin_guard(request, db)
    if red:
        return red
    alerts = (
        db.query(PriceAlert, Medicine, Pharmacy)
        .join(Medicine, PriceAlert.medicine_id == Medicine.id)
        .join(Pharmacy, PriceAlert.pharmacy_id == Pharmacy.id)
        .order_by(PriceAlert.created_at.desc()).limit(50).all()
    )
    return _admin_page(request, "admin_alerts.html", {"alerts": alerts})


@router.get("/admin/forecasts", response_class=HTMLResponse)
def admin_forecasts(request: Request, db: Session = Depends(get_db)):
    user, red = _admin_guard(request, db)
    if red:
        return red
    critical = all_critical_forecasts(db, limit=20)
    for row in critical:
        hist = row["history"][-10:]
        lo, hi = min(hist), max(hist) or 1
        span = max(hi - lo, 1)
        pts = [f"{10 + i * 12},{22 - (v - lo) / span * 16:.1f}" for i, v in enumerate(hist)]
        row["sparkline"] = " ".join(pts)
    return _admin_page(request, "admin_forecasts.html", {"critical": critical})
