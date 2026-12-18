"""AI module 1 - Fair Price Check (overcharge detection).

Approach (explainable, student-level):
1. A global LinearRegression model learns the relationship between the official
   reference price and the real market prices observed across all pharmacies
   (X = reference_price, y = observed price). It predicts the "expected market price".
2. For each pharmacy listing, the expected price is the median of the same
   medicine's current prices across pharmacies (robust to outliers); the ML
   prediction is used as a secondary reference when only one listing exists.
3. If a listing's price is more than OVERCHARGE_PERCENT (default 15%) above the
   expected price, it is flagged as overcharge and a PriceAlert row is stored.
"""
import numpy as np
from sklearn.linear_model import LinearRegression

from app.config import OVERCHARGE_PERCENT


def expected_price_model(rows: list[dict]) -> LinearRegression | None:
    """Train a tiny linear model on all listings: reference price -> market price."""
    if len(rows) < 5:
        return None
    x = np.array([[r["reference_price"]] for r in rows])
    y = np.array([r["price"] for r in rows])
    model = LinearRegression().fit(x, y)
    return model


def analyse_medicine(stocks: list[dict], model: LinearRegression | None) -> list[dict]:
    """Add expected_price / extra_percent / status to each listing of ONE medicine."""
    prices = [s["price"] for s in stocks]
    median_price = float(np.median(prices)) if prices else 0.0
    out = []
    for s in stocks:
        ref = s["reference_price"]
        if len(prices) >= 3:
            expected = median_price
        elif model is not None:
            expected = float(max(model.predict([[ref]])[0], ref * 0.9))
        else:
            expected = max(ref, median_price)
        expected = round(expected, 2)
        extra = round((s["price"] - expected) / expected * 100, 1) if expected > 0 else 0.0
        status = "overcharge" if extra > OVERCHARGE_PERCENT else "fair"
        s2 = dict(s)
        s2.update(expected_price=expected, extra_percent=extra, status=status)
        out.append(s2)
    return out
