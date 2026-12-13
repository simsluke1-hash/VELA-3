import math
import pytest

from engine.auto_demo import (
    TIMEFRAME_MS, analyse_closed_bars, atr_protection_pips,
    daily_drawdown_pct, equity_from_broker_values,
)


def test_equity_uses_each_ctrader_money_digits_scale():
    values = equity_from_broker_values(123456, 2, -2345, 2)
    assert values == {"balance": 1234.56, "floating_pnl": -23.45, "equity": 1211.11}


def test_equity_rejects_unknown_precision_and_non_positive_balance():
    with pytest.raises(ValueError, match="precision"):
        equity_from_broker_values(1234, 13, 0, 2)
    with pytest.raises(ValueError, match="non-positive"):
        equity_from_broker_values(0, 2, 0, 2)


def test_daily_drawdown_is_zero_for_flat_or_positive_day():
    assert daily_drawdown_pct(1000, 1000) == 0
    assert daily_drawdown_pct(1000, 1050) == 0
    assert daily_drawdown_pct(1000, 990) == pytest.approx(1.0)


def test_daily_drawdown_rejects_invalid_equity():
    with pytest.raises(ValueError):
        daily_drawdown_pct(float("nan"), 1000)


def test_atr_protection_uses_existing_backtest_1_5_atr_and_2r_defaults():
    sl, tp = atr_protection_pips(0.0015, 4)
    assert sl == 22.5
    assert tp == 45.0


def test_atr_protection_blocks_invalid_pip_precision_and_values():
    with pytest.raises(ValueError):
        atr_protection_pips(0.01, -1)
    with pytest.raises(ValueError):
        atr_protection_pips(float("nan"), 4)


def test_analysis_uses_only_completed_bars():
    period = TIMEFRAME_MS["M5"]
    now = 2_000_000_000_000
    start = now - 70 * period
    bars = []
    price = 1.0
    for index in range(70):
        price += 0.00003 if index % 5 else -0.00001
        stamp = start + index * period
        bars.append({"time_ms": stamp, "open": price, "high": price + 0.0001,
                     "low": price - 0.0001, "close": price, "volume": 10})
    # This final bar starts too recently to be complete and must be excluded.
    bars.append({"time_ms": now - period // 2, "open": price, "high": price + .1,
                 "low": price - .1, "close": price + .05, "volume": 10})
    result = analyse_closed_bars(bars, "M5", now_ms=now)
    assert result["bar_time_ms"] == bars[-2]["time_ms"]
    assert result["closed_bars"] == 70
    assert result["signal"] in {"BUY", "SELL", "FLAT"}


def test_analysis_blocks_insufficient_history():
    with pytest.raises(ValueError, match="at least 60"):
        analyse_closed_bars([], "M5", now_ms=2_000_000_000_000)
