"""Deterministic research strategy and hard guardrails for cTrader DEMO automation.

The module intentionally contains no broker transport. It converts broker bars
into a one-candle signal and verifies the account/market facts needed before an
entry is considered. The caller must still submit through DemoApiSession.
"""
from __future__ import annotations

import math
import pandas as pd

from engine.strategy import add_indicators, generate_signal

TIMEFRAME_MS = {"M1": 60_000, "M5": 300_000, "M15": 900_000, "H1": 3_600_000, "H4": 14_400_000, "D1": 86_400_000}


def equity_from_broker_values(balance_raw: int, balance_digits: int,
                              net_unrealized_raw: int, pnl_digits: int) -> dict:
    """Convert cTrader money values using each response's own moneyDigits."""
    if not 0 <= int(balance_digits) <= 12 or not 0 <= int(pnl_digits) <= 12:
        raise ValueError("Unsupported cTrader money precision; account risk checks are blocked.")
    balance = int(balance_raw) / (10 ** int(balance_digits))
    floating = int(net_unrealized_raw) / (10 ** int(pnl_digits))
    equity = balance + floating
    if not all(math.isfinite(x) for x in (balance, floating, equity)) or balance <= 0 or equity <= 0:
        raise ValueError("Broker returned a non-finite or non-positive account balance/equity; automated entries are blocked.")
    return {"balance": balance, "floating_pnl": floating, "equity": equity}


def daily_drawdown_pct(baseline_equity: float, current_equity: float) -> float:
    baseline = float(baseline_equity)
    current = float(current_equity)
    if not math.isfinite(baseline) or not math.isfinite(current) or baseline <= 0 or current <= 0:
        raise ValueError("Valid positive baseline and current equity are required.")
    return max(0.0, (baseline - current) / baseline * 100.0)


def analyse_closed_bars(bars: list[dict], timeframe: str, now_ms: int | None = None) -> dict:
    """Return EMA20/EMA50 + RSI(14) signal for the most recent CLOSED bar.

    The unfinished current bar is excluded. At least 60 closed candles are
    required so the 50-period EMA has a reasonable warm-up history.
    """
    if timeframe not in TIMEFRAME_MS:
        raise ValueError(f"Unsupported automated timeframe: {timeframe}")
    if now_ms is None:
        import time
        now_ms = int(time.time() * 1000)
    period_ms = TIMEFRAME_MS[timeframe]
    closed = [dict(bar) for bar in bars if int(bar.get("time_ms", -1)) + period_ms <= int(now_ms)]
    closed.sort(key=lambda bar: int(bar["time_ms"]))
    if len(closed) < 60:
        raise ValueError(f"Only {len(closed)} completed candles available; at least 60 are required.")
    frame = pd.DataFrame(closed)
    # add_indicators shares the historical CSV schema; broker bar timestamps
    # are supplied as time_ms and mapped into the required time column.
    frame["time"] = frame["time_ms"]
    enriched = add_indicators(frame)
    row = enriched.iloc[-1]
    atr = float(row["atr"])
    if not math.isfinite(atr) or atr <= 0:
        raise ValueError("ATR is unavailable for the last completed candle.")
    return {
        "bar_time_ms": int(closed[-1]["time_ms"]),
        "signal": generate_signal(row),
        "close": float(row["close"]),
        "atr": atr,
        "ema_fast": float(row["ema_fast"]),
        "ema_slow": float(row["ema_slow"]),
        "rsi": float(row["rsi"]),
        "closed_bars": len(closed),
    }


def atr_protection_pips(atr_price: float, pip_position: int,
                        stop_atr_multiple: float = 1.5,
                        reward_risk: float = 2.0) -> tuple[float, float]:
    """Convert ATR-based protection distances into broker pips.

    Defaults match the existing backtest's 1.5 ATR stop and 2R target.
    """
    values = (atr_price, stop_atr_multiple, reward_risk)
    if not all(math.isfinite(float(value)) and float(value) > 0 for value in values):
        raise ValueError("ATR and protection multipliers must be positive finite values.")
    if not 0 <= int(pip_position) <= 5:
        raise ValueError("Broker pip position is unavailable; automated order blocked.")
    pip_size = 10 ** (-int(pip_position))
    stop_pips = float(atr_price) * float(stop_atr_multiple) / pip_size
    target_pips = stop_pips * float(reward_risk)
    if not math.isfinite(stop_pips) or stop_pips < 0.1 or target_pips < 0.1:
        raise ValueError("Calculated ATR protection is too small or invalid.")
    return round(stop_pips, 1), round(target_pips, 1)
