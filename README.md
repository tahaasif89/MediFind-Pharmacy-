# Dawa Finder - Pakistan Medicine Finder, Fair-Price & Nearest-Store Platform

FastAPI-based machine-learning web platform that solves a real Pakistani problem:
finding essential medicines at nearby pharmacies, at fair prices, with a doctor-style
usage guide for every medicine.

---

## 1. PROJECT DESCRIPTION

A user opens the website from **any city in Pakistan** and turns on **live location**
(browser geolocation). The system instantly shows every partner pharmacy within a
**2 km radius** of the user's home, each with its name, area, phone, live listing
count and real distance. When the user searches a medicine:

- a **KNN machine-learning model** (sklearn NearestNeighbors, haversine metric)
  ranks the stores that actually have the medicine in stock by geographic
  closeness - the **nearest store is highlighted**, with quantity, price,
  low-stock warnings and a Google Maps "Get Directions" link;
- every store's price is checked by a **fair-price AI** (LinearRegression +
  market-median rule) - stores selling more than 15% above the expected market
  price are flagged with an OVERCHARGE badge;
- a **Dosage & Usage Guide** (compiled from public clinical references - the
  "doctor data") explains what the medicine is used for, how many times a day it
  is taken, how much to take per dose, before/after food timing, typical course
  length, safety notes and exactly when to see a doctor;
- **alternatives** (same molecule first, then same therapeutic purpose) are shown
  with live availability and an "Available near you" badge;
- an **AI shortage forecast** predicts which medicines will run out soon
  (CRITICAL = 7 days or less).

The **Admin Panel** is a professional multi-page dashboard with a fixed sidebar:
Dashboard, Partner Pharmacies (nationwide network, add/edit/delete), Medicines
Database (full catalogue with data-source badges, add/edit/delete), AI Price
Alerts and AI Shortage Forecasts with trend sparklines.

**Datasets (real):** Pakistan Medicines Dataset (88 medicines) + DRAP MRP official
reference prices + curated well-known brands -> **123 medicines (100+ requirement)**.
**22 partner pharmacies across 10 Pakistani cities** (Lahore, Karachi, Islamabad,
Rawalpindi, Peshawar, Multan, Faisalabad, Gujranwala - clustered in Gulberg, Lahore
so the 2 km radius demo is meaningful). Pharmacy stocks and 14-day stock history
are deterministic demo data (proof-of-concept project).

---

## 2. PROJECT BLUEPRINT

### 2.1 Architecture (API-first, FastAPI)

```
                       BROWSER (user)
                           |  HTTP
                           v
        +-------------------------------------------+
        |        FASTAPI APP  (single server)       |
        |                                           |
        |  Jinja2 Pages        JSON API (/api/*)    |
        |  - Home + live loc   - medicines/search   |
        |  - Medicine page     - ai/nearest-stores  |<--- future mobile app /
        |  - Nearby map        - ai/price-check     |     WhatsApp bot (same API)
        |  - Admin (sidebar)   - ai/smart-radius    |
        |  - Pharmacy login    - shortage-forecast  |
        +-------------------|-----------------------+
                            v
                     SQLite (dawa.db)
        medicines | pharmacies | stocks | stock_history
        users | price_alerts
```

### 2.2 Modules

| Module | File | What it does |
|---|---|---|
| KNN store finder | `app/knn_finder.py` | sklearn NearestNeighbors (haversine) -> nearest stocked stores, directions links |
| Fair-price AI | `app/ai_price.py` | LinearRegression (reference -> market price) + median rule, 15% overcharge threshold |
| Shortage forecast AI | `app/ai_forecast.py` | Linear model on 14-day stock history -> days-left + risk levels |
| Smart radius AI | `app/smart_radius.py` | expands 1 -> 25 km until 3 relevant pharmacies are found |
| Dosage guide | `app/dose_guidance.py` | per-purpose frequency/quantity/timing/course/safety/see-doctor blocks |
| Alternatives engine | `app/services.py` | same molecule (normalised family) -> same purpose -> same form, with live availability |
| Auth | `app/auth.py` | pbkdf2 password hashing + JWT (Bearer for API, HttpOnly cookie for pages) |
| Dataset builder | `tools/build_dataset.py` | merges the two real datasets into `data/medicines.csv` (123 rows) |

### 2.3 Database schema (SQLite)

| Table | Key columns | Purpose |
|---|---|---|
| `medicines` | brand_name, generic_name, manufacturer, strength, dosage_form, indication, prescription_required, reference_price, price_source | The catalogue (123 rows) |
| `pharmacies` | name, area, city, lat, lon, phone, open_hours, delivery_available, delivery_fee, min_order | Partner network (22 rows, 10 cities) |
| `stocks` | pharmacy_id, medicine_id, qty, price, updated_at | Live availability per store |
| `stock_history` | stock_id, day, qty | Daily snapshots feeding the shortage forecast |
| `users` | username, password_hash, role, pharmacy_id | admin + pharmacy logins |
| `price_alerts` | medicine_id, pharmacy_id, price, expected_price, extra_percent | AI overcharge records |

### 2.4 API endpoints (Swagger UI at `/docs`)

| Method | Endpoint | Description |
|---|---|---|
| GET | `/api/health`, `/api/stats` | Health + public counters |
| GET | `/api/medicines/search?q=` | Brand/generic search (cached, paginated) |
| GET | `/api/medicines/{id}` | Detail + **dosage_guide** + generic alternatives |
| GET | `/api/medicines/{id}/pharmacies?lat=&lon=` | Stores + prices + AI verdict + distance |
| GET | `/api/medicines/{id}/alternatives?lat=&lon=` | Alternatives with live availability |
| GET | `/api/ai/nearest-stores/{id}?lat=&lon=&k=5` | **KNN** nearest stocked stores + Maps links |
| GET | `/api/ai/price-check/{id}` | Fair / overcharged per pharmacy |
| GET | `/api/ai/shortage-forecast` | Stock-out predictions |
| GET | `/api/ai/smart-radius?lat=&lon=` | Adaptive radius expansion |
| GET | `/api/pharmacies` / `/api/pharmacies/near?lat=&lon=&radius_km=` | Partner network / radius filter |
| POST | `/api/auth/login` | JWT token (JSON) |
| GET/POST | `/api/pharmacy/stocks` | Own listings (JWT, pharmacy role) |
| GET | `/api/admin/overview` | System overview (JWT, admin) |

### 2.5 User flow (front end)

1. Home -> **"Use my live location"** -> pharmacies within **2 km** appear (name, distance, stock count, delivery badge). Location is remembered in the browser.
2. Search medicine -> results show a **"Nearest: store (X km)"** badge per medicine.
3. Medicine page -> **KNN nearest-stores card** (nearest highlighted, directions link, low-stock badges) -> AI price table -> **Dosage & Usage Guide** -> shortage forecast -> alternatives.
4. Nearby Map page -> click/GPS location, radius selector (2 km default), medicine-aware map with colored markers.
5. Pharmacy login (`ph1`..`ph22` / `pharma123`) -> stock dashboard with AI status per listing.

### 2.6 Admin flow (sidebar)

`/admin/login` (admin / admin123) -> sidebar:
- **Dashboard** - counters (medicines, pharmacies, cities, listings, alerts, avg premium) + latest alerts + critical forecasts
- **Partner Pharmacies** - nationwide network grouped by city + add / edit / delete pharmacy (location, delivery settings)
- **Medicines Database** - filter + paginate the catalogue + add / edit / delete medicine (data-source badges show which entries came from the datasets)
- **Price Alerts** - latest 50 AI overcharge detections
- **Shortage Forecasts** - critical stock-outs with 10-day trend sparklines

### 2.7 How to run (Windows)

```
pip install -r requirements.txt
python run.py
```

- Website: http://127.0.0.1:8000
- Swagger API docs: http://127.0.0.1:8000/docs
- Admin login page: http://127.0.0.1:8000/login (admin / admin123)
- Pharmacy: ph1..ph22 / pharma123

`dawa.db` is created and seeded automatically on first run (delete it to reset).
Map tiles need internet; everything else works offline.

### 2.8 Academic note

Proof-of-concept for a 5th-semester BSAI course. Prices are approximate reference
values; a production system would need pharmacy partnerships, real-time stock sync
and licensed pharmacist review of the dosage guidance.
