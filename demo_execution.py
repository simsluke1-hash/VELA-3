"""Validated cTrader DEMO market-order payload construction.

Volumes are expressed in trading units in the UI and in 0.01-unit cents on
cTrader Open API. Stop distances are entered in symbol pips and converted to
the API's 1/100000 price representation using broker-supplied pipPosition.
"""
from __future__ import annotations
import math


def build_market_order_spec(side: str, volume_units: float, stop_loss_pips: float,
                            take_profit_pips: float, symbol) -> dict:
    side = str(side).upper().strip()
    if side not in {"BUY", "SELL"}:
        raise ValueError("Side must be BUY or SELL.")
    numeric_values = (volume_units, stop_loss_pips, take_profit_pips)
    try:
        finite = all(math.isfinite(float(value)) for value in numeric_values)
    except (TypeError, ValueError, OverflowError):
        finite = False
    if not finite:
        raise ValueError("Volume and protection distances must be finite numbers.")
    if float(volume_units) <= 0:
        raise ValueError("Volume must be greater than zero.")
    if float(stop_loss_pips) <= 0 or float(take_profit_pips) <= 0:
        raise ValueError("A positive stop-loss and take-profit distance are both required.")

    # Broker volume constraints are supplied as integer hundredths of a unit.
    volume_cents = int(round(float(volume_units) * 100))
    if abs(volume_cents - float(volume_units) * 100) > 1e-6:
        raise ValueError("Volume must be in 0.01-unit increments.")
    minimum = int(getattr(symbol, "minVolume", 0) or 0)
    maximum = int(getattr(symbol, "maxVolume", 0) or 0)
    step = int(getattr(symbol, "stepVolume", 0) or 0)
    if minimum <= 0 or maximum <= 0 or step <= 0:
        raise ValueError("The broker's minimum, maximum or step volume is unavailable; order blocked.")
    if volume_cents < minimum or volume_cents > maximum:
        raise ValueError(f"Volume is outside broker limits ({minimum/100:g}–{maximum/100:g} units).")
    if (volume_cents - minimum) % step != 0:
        raise ValueError(f"Volume must follow the broker's {step/100:g}-unit step, starting at {minimum/100:g} units.")

    pip_position = int(getattr(symbol, "pipPosition", -1))
    if not 0 <= pip_position <= 5:
        raise ValueError("The broker's pip position is unavailable or unsupported; order blocked.")
    pip_price = 10 ** (-pip_position)
    sl_relative = int(round(float(stop_loss_pips) * pip_price * 100000))
    tp_relative = int(round(float(take_profit_pips) * pip_price * 100000))
    if sl_relative <= 0 or tp_relative <= 0:
        raise ValueError("Stop distances are too small for cTrader's price precision.")

    return {
        "trade_side": side,
        "volume": volume_cents,
        "relative_stop_loss": sl_relative,
        "relative_take_profit": tp_relative,
        "stop_loss_pips": float(stop_loss_pips),
        "take_profit_pips": float(take_profit_pips),
    }
