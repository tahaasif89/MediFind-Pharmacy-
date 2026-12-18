"""AI module 2 - Shortage Forecast (stock-out prediction).

For every pharmacy stock we keep a daily quantity history (StockHistory rows).
A small LinearRegression fits qty ~ day for the last N days:
  - falling trend  -> days_left = current_qty / (daily depletion speed)
  - rising/stable  -> no risk
Risk levels: CRITICAL (<= 7 days), WARNING (<= 14 days), OK, OUT_OF_STOCK.
"""
import numpy as np
from sklearn.linear_model import LinearRegression

from app.config import CRITICAL_DAYS, WARNING_DAYS


def forecast_stock(history: list[tuple[int, int]], current_qty: int) -> dict:
    """history = [(day_number, qty), ...] oldest first. Returns risk + days left."""
    if current_qty <= 0:
        return {"risk": "out_of_stock", "days_left": 0, "depletion_per_day": 0.0}
    if len(history) < 4:
        return {"risk": "not_enough_data", "days_left": None, "depletion_per_day": None}

    x = np.array([[d] for d, _ in history])
    y = np.array([q for _, q in history])
    model = LinearRegression().fit(x, y)
    slope = float(model.coef_[0])          # qty change per day (negative = falling)

    if slope >= -0.2:                      # stock stable or growing
        return {"risk": "ok", "days_left": None, "depletion_per_day": round(slope, 2)}

    days_left = int(current_qty / max(0.2, -slope))
    if days_left <= CRITICAL_DAYS:
        risk = "critical"
    elif days_left <= WARNING_DAYS:
        risk = "warning"
    else:
        risk = "ok"
    return {"risk": risk, "days_left": days_left, "depletion_per_day": round(slope, 2)}


def risk_badge(risk: str) -> str:
    return {
        "critical": "CRITICAL",
        "warning": "WARNING",
        "ok": "OK",
        "out_of_stock": "OUT OF STOCK",
        "not_enough_data": "NO DATA",
    }.get(risk, risk.upper())
