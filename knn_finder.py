"""AI module - KNN store finder (scikit-learn NearestNeighbors).

Used when a user searches a medicine: among the pharmacies that ACTUALLY have
it in stock, this module ranks the stores by real geographic closeness to the
user's home and returns the nearest one plus the next k-1 neighbours.

Model: sklearn NearestNeighbors with the haversine metric on (lat, lon)
coordinates in radians - the standard way to do KNN on Earth-surface points.
Distance output (radians) is converted to kilometres (x 6371).
"""
import math

import numpy as np
from sklearn.neighbors import NearestNeighbors
from sqlalchemy.orm import Session

from app.models import Medicine, Pharmacy, Stock

EARTH_RADIUS_KM = 6371.0


def _haversine(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return round(2 * r * math.asin(math.sqrt(a)), 2)


def nearest_stores_with_medicine(db: Session, medicine_id: int, lat: float,
                                 lon: float, k: int = 5) -> dict:
    """KNN over pharmacies holding this medicine (qty > 0)."""
    med = db.get(Medicine, medicine_id)
    rows = (
        db.query(Stock, Pharmacy)
        .join(Pharmacy, Stock.pharmacy_id == Pharmacy.id)
        .filter(Stock.medicine_id == medicine_id, Stock.qty > 0)
        .all()
    )
    if not rows:
        return {"medicine": med.brand_name if med else "", "stores": [],
                "nearest": None, "model": "sklearn NearestNeighbors (haversine)"}

    coords = np.radians(np.array([[p.lat, p.lon] for _, p in rows]))
    model = NearestNeighbors(n_neighbors=min(k, len(rows)), metric="haversine")
    model.fit(coords)
    dist_rad, idx = model.kneighbors([[np.radians(lat), np.radians(lon)]])

    stores = []
    for pos, i in enumerate(idx[0].tolist()):
        stock, ph = rows[i]
        km = round(float(dist_rad[0][pos]) * EARTH_RADIUS_KM, 2)
        stores.append({
            "pharmacy_id": ph.id, "name": ph.name, "area": ph.area, "city": ph.city,
            "phone": ph.phone, "lat": ph.lat, "lon": ph.lon,
            "qty": stock.qty, "price": stock.price,
            "distance_km": km,
            "low_stock": stock.qty <= 10,
            "maps_link": f"https://www.google.com/maps/dir/?api=1&origin={lat},{lon}"
                         f"&destination={ph.lat},{ph.lon}",
            "is_nearest": pos == 0,
        })
    return {"medicine": med.brand_name if med else "", "stores": stores,
            "nearest": stores[0], "model": "sklearn NearestNeighbors (haversine metric)"}


def nearest_for_many(db: Session, medicine_ids: list[int], lat: float,
                     lon: float) -> dict[int, dict]:
    """Nearest store per medicine for a list (search results page)."""
    if not medicine_ids:
        return {}
    rows = (
        db.query(Stock, Pharmacy, Medicine)
        .join(Pharmacy, Stock.pharmacy_id == Pharmacy.id)
        .join(Medicine, Stock.medicine_id == Medicine.id)
        .filter(Stock.medicine_id.in_(medicine_ids), Stock.qty > 0)
        .all()
    )
    best: dict[int, dict] = {}
    for stock, ph, med in rows:
        km = _haversine(lat, lon, ph.lat, ph.lon)
        cur = best.get(med.id)
        if cur is None or km < cur["distance_km"]:
            best[med.id] = {"store": ph.name, "distance_km": km, "price": stock.price}
    return best
