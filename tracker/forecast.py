"""Price forecasting with damped-trend Holt exponential smoothing (numpy only).

Prices are resampled to one value per day (last observation, forward-filled),
smoothing parameters are grid-searched on one-step-ahead error, and prediction
intervals widen with the horizon using the in-sample residual spread.
"""
from datetime import date, datetime, timedelta
from itertools import product as grid
from typing import Any, Dict, List, Tuple

import numpy as np

_ALPHAS = np.linspace(0.1, 0.9, 9)
_BETAS = np.linspace(0.0, 0.5, 6)
_PHIS = (0.8, 0.9, 0.98)
Z80 = 1.2816  # 80% two-sided interval


def _to_daily(history: List[Dict[str, Any]]) -> Tuple[List[date], np.ndarray]:
    by_day: Dict[date, float] = {}
    for p in sorted(history, key=lambda p: p["ts"]):
        d = datetime.fromisoformat(p["ts"].replace("Z", "+00:00")).date()
        by_day[d] = float(p["price"])  # keep last price of the day
    days = sorted(by_day)
    out_days, values = [], []
    d, last = days[0], by_day[days[0]]
    while d <= days[-1]:
        last = by_day.get(d, last)
        out_days.append(d)
        values.append(last)
        d += timedelta(days=1)
    return out_days, np.array(values)


def _holt(y: np.ndarray, a: float, b: float, phi: float) -> Tuple[float, float, np.ndarray]:
    level, trend = y[0], y[1] - y[0] if len(y) > 1 else 0.0
    errors = np.empty(len(y) - 1)
    for t in range(1, len(y)):
        pred = level + phi * trend
        errors[t - 1] = y[t] - pred
        new_level = a * y[t] + (1 - a) * pred
        trend = b * (new_level - level) + (1 - b) * phi * trend
        level = new_level
    return level, trend, errors


def forecast(history: List[Dict[str, Any]], horizon: int = 14) -> Dict[str, Any]:
    if not history:
        return {"method": "none", "points": [], "message": "No price history yet"}

    days, y = _to_daily(history)
    current = float(y[-1])
    stats = {
        "current": current,
        "min": float(y.min()),
        "max": float(y.max()),
        "mean": round(float(y.mean()), 2),
        "change_7d_pct": _pct_change(y, 7),
        "change_30d_pct": _pct_change(y, 30),
        "days_tracked": len(y),
    }

    if len(y) < 5 or np.ptp(y) == 0:
        # Too little (or perfectly flat) data for a trend model: naive forecast.
        sigma = max(float(np.std(np.diff(y))) if len(y) > 1 else 0.0, current * 0.01)
        method, level, trend, phi = "naive", current, 0.0, 1.0
        mape = None
    else:
        best = None
        for a, b, phi in grid(_ALPHAS, _BETAS, _PHIS):
            level, trend, err = _holt(y, a, b, phi)
            sse = float(np.sum(err[1:] ** 2))  # skip the initialisation step
            if best is None or sse < best[0]:
                best = (sse, a, b, phi, level, trend, err)
        _, a, b, phi, level, trend, err = best
        sigma = max(float(np.std(err[1:])), current * 0.002)
        mape = round(float(np.mean(np.abs(err[1:]) / y[2:])) * 100, 2)
        method = f"holt-damped(a={a:.1f}, b={b:.1f}, phi={phi})"

    points = []
    damp = 0.0
    for h in range(1, horizon + 1):
        damp += phi ** h
        yhat = max(level + damp * trend, 0.0)
        spread = Z80 * sigma * np.sqrt(h)
        points.append({
            "date": (days[-1] + timedelta(days=h)).isoformat(),
            "price": round(yhat, 2),
            "lower": round(max(yhat - spread, 0.0), 2),
            "upper": round(yhat + spread, 2),
        })

    end = points[-1]["price"]
    delta_pct = (end - current) / current * 100 if current else 0.0
    direction = "rising" if delta_pct > 1.5 else "falling" if delta_pct < -1.5 else "stable"
    low_point = min(points, key=lambda p: p["price"])
    if direction == "falling":
        advice = f"Wait: the price is expected to dip to ~{low_point['price']:.2f} around {_nice(low_point['date'])}"
    elif direction == "rising":
        advice = "Buy soon: the price is trending upward"
    else:
        advice = "No strong signal: the price should stay roughly flat"
    if stats["min"] < current * 0.97:
        advice += f". It has been as low as {stats['min']:.2f}"

    return {
        "method": method,
        "horizon_days": horizon,
        "points": points,
        "stats": stats,
        "expected_change_pct": round(delta_pct, 2),
        "direction": direction,
        "advice": advice,
        "backtest_mape_pct": mape,
    }


def _nice(iso: str) -> str:
    d = date.fromisoformat(iso)
    return f"{d.day} {d:%b}"


def _pct_change(y: np.ndarray, days: int):
    if len(y) <= days or y[-days - 1] == 0:
        return None
    return round(float((y[-1] - y[-days - 1]) / y[-days - 1] * 100), 2)
