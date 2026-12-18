"""Seed the database with demo data (runs once at first startup).

Sources:
- data/medicines.csv  -> 88 real Pakistani medicines (built by tools/build_dataset.py)
- pharmacies          -> 22 demo pharmacies across Pakistan (clustered in Gulberg Lahore + Islamabad/Karachi) (real area coords)
- stocks + history    -> deterministic demo data, includes deliberate overcharges
                         and declining stock trends so the AI modules show results.
"""
import csv
import os
import random
from datetime import date, timedelta

from sqlalchemy.orm import Session

from app.auth import hash_password
from app.config import BASE_DIR
from app.models import Medicine, Pharmacy, Stock, StockHistory, User

PHARMACIES = [
    ("Al-Mustafa Pharmacy", "Gulberg III", "Lahore", 31.5346, 74.3289, "042-35712345"),
    ("Sehat Medical Store", "DHA Phase 5", "Lahore", 31.4697, 74.4100, "042-37192222"),
    ("Ghani Pharma", "Johar Town", "Lahore", 31.4678, 74.2907, "042-35277788"),
    ("Rehman Medicos", "Model Town", "Lahore", 31.4805, 74.3231, "042-35914455"),
    ("F-11 Markaz Pharmacy", "F-11 Markaz", "Islamabad", 33.6844, 72.9882, "051-2224466"),
    ("Blue Area Medicos", "Blue Area", "Islamabad", 33.6980, 73.0452, "051-2801234"),
    ("Clifton Chemist", "Clifton Block 5", "Karachi", 24.8138, 67.0299, "021-35836677"),
    ("Bahadurabad Medical Store", "Bahadurabad", "Karachi", 24.8745, 67.0673, "021-34558555"),
    # Lahore central cluster (real market areas, ~0.3-1 km apart) -> makes the
    # 1 km radius map demo meaningful around Gulberg Main Boulevard
    ("Hafeez Center Pharmacy", "Hafeez Center", "Lahore", 31.5329, 74.3316, "042-32334455"),
    ("MM Alam Chemist", "MM Alam Road", "Lahore", 31.5370, 74.3263, "042-35884466"),
    ("Main Boulevard Medicos", "Gulberg Main Blvd", "Lahore", 31.5395, 74.3302, "042-35998877"),
    ("Liberty Market Pharmacy", "Liberty Market", "Lahore", 31.5298, 74.3310, "042-35771122"),
    ("Kalma Chowk Pharma", "Kalma Chowk", "Lahore", 31.5258, 74.3300, "042-35213232"),
    ("Ichhra Medical Store", "Ichhra", "Lahore", 31.5228, 74.3072, "042-37564433"),
    # nationwide partner network (all-over-Pakistan coverage)
    ("Saddar Pharmacy", "Saddar Bazaar", "Rawalpindi", 33.5651, 73.0130, "051-2556677"),
    ("University Road Pharma", "University Road", "Peshawar", 34.0080, 71.5780, "091-5701234"),
    ("Civil Lines Medicos", "Civil Lines", "Multan", 30.1975, 71.4740, "061-4587788"),
    ("People's Colony Pharmacy", "People's Colony", "Faisalabad", 31.4187, 73.0791, "041-8724561"),
    ("Gulshan Pharmacy", "Gulshan-e-Iqbal", "Karachi", 24.9138, 67.0700, "021-34991122"),
    ("Kohsar Market Chemist", "Kohsar Market", "Islamabad", 33.6938, 73.0570, "051-2611234"),
    ("Model Town Pharma", "Model Town", "Gujranwala", 32.1877, 74.1945, "055-4267890"),
    ("Kandhari Medical Store", "Kandhari Bazaar", "Multan", 30.1831, 71.4911, "061-4785566"),
]


def seed_if_empty(db: Session) -> None:
    if db.query(Medicine).count() > 0:
        return  # already seeded

    rng = random.Random(42)  # deterministic demo data
    today = date.today()

    # ---- medicines from the dataset CSV ----
    csv_path = os.path.join(BASE_DIR, "data", "medicines.csv")
    with open(csv_path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            db.add(Medicine(
                brand_name=row["brand_name"],
                generic_name=row["generic_name"],
                manufacturer=row["manufacturer"],
                strength=row["strength"],
                dosage_form=row["dosage_form"],
                indication=row["indication"],
                prescription_required=row["prescription_required"],
                reference_price=float(row["reference_price"]),
                price_source=row["price_source"],
            ))
    db.flush()

    # ---- admin + one login account per pharmacy ----
    admin = User(username="admin", password_hash=hash_password("admin123"), role="admin")
    db.add(admin)
    pharmacies = []
    for i, (name, area, city, lat, lon, phone) in enumerate(PHARMACIES, 1):
        user = User(username=f"ph{i}", password_hash=hash_password("pharma123"), role="pharmacy")
        db.add(user)
        db.flush()
        ph = Pharmacy(name=name, area=area, city=city, lat=lat, lon=lon, phone=phone)
        db.add(ph)
        db.flush()
        user.pharmacy_id = ph.id
        pharmacies.append(ph)

    # ---- stocks: every pharmacy carries a random subset of the medicines ----
    medicines = db.query(Medicine).all()
    # a few medicines get deliberately overpriced listings (for the AI demo)
    overcharge_targets = set(rng.sample(range(2, 60), 9))
    overcharge_slots: dict[int, int] = {}  # medicine index -> count used
    # essential medicines (first 12 ids) are stocked by every partner -
    # realistic and makes the 2 km radius demo meaningful in every city
    essentials = [m for m in medicines if m.id <= 12]
    for ph in pharmacies:
        picks = essentials + [m for m in rng.sample(medicines, rng.randint(22, 30))
                              if m not in essentials]
        for idx, med in enumerate(picks):
            pos = med.id
            factor = rng.uniform(0.95, 1.12)
            if pos in overcharge_targets and overcharge_slots.get(pos, 0) < 1:
                factor = rng.uniform(1.30, 1.62)
                overcharge_slots[pos] = 1
            qty = rng.randint(3, 140)
            stock = Stock(pharmacy_id=ph.id, medicine_id=med.id, qty=qty,
                          price=round(med.reference_price * factor, 2))
            db.add(stock)
            db.flush()

            # 14-day history: qty falls by a daily usage amount (some steep -> critical risk)
            use = rng.uniform(1.0, 3.0)
            steep = idx < 2 and rng.random() < 0.75
            if steep:
                use = qty / rng.uniform(2, 6)
            running = qty
            for d in range(14, 0, -1):
                day_qty = max(0, int(running + use * d + rng.uniform(-1.5, 1.5)))
                db.add(StockHistory(stock_id=stock.id, day=today - timedelta(days=d - 1), qty=day_qty))

    db.commit()
    print(f"Seeded: {len(medicines)} medicines, {len(pharmacies)} pharmacies, "
          f"{db.query(Stock).count()} stock listings, demo logins: admin/admin123, ph1..ph22/pharma123")
