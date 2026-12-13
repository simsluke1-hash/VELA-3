from types import SimpleNamespace
import pytest
from engine.demo_execution import build_market_order_spec


def contract(**overrides):
    values=dict(minVolume=1000,maxVolume=1000000,stepVolume=1000,pipPosition=4,digits=5)
    values.update(overrides)
    return SimpleNamespace(**values)


def test_market_order_spec_converts_units_and_pips_to_ctrader_units():
    result=build_market_order_spec("BUY",1000,20,40,contract())
    assert result["volume"]==100000
    assert result["relative_stop_loss"]==200
    assert result["relative_take_profit"]==400


def test_market_order_spec_rejects_broker_volume_minimum_and_step():
    with pytest.raises(ValueError,match="broker limits"):
        build_market_order_spec("BUY",5,20,40,contract())
    with pytest.raises(ValueError,match="step"):
        build_market_order_spec("BUY",1005,20,40,contract())


@pytest.mark.parametrize("side",["BUY","SELL"])
def test_market_order_spec_allows_only_valid_sides(side):
    assert build_market_order_spec(side,1000,10,20,contract())["trade_side"]==side


def test_market_order_spec_requires_both_protections():
    with pytest.raises(ValueError,match="stop-loss"):
        build_market_order_spec("BUY",1000,0,20,contract())


def test_market_order_spec_rejects_missing_broker_constraints():
    with pytest.raises(ValueError,match="broker's minimum"):
        build_market_order_spec("BUY",1000,20,40,contract(minVolume=0))


def test_market_order_spec_rejects_nan_and_infinite_inputs():
    with pytest.raises(ValueError, match="finite numbers"):
        build_market_order_spec("BUY", float("nan"), 20, 40, contract())
    with pytest.raises(ValueError, match="finite numbers"):
        build_market_order_spec("SELL", 1000, float("inf"), 40, contract())
