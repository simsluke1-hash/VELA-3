import pytest
from ai.trade_decision import validate_trade_decision

BASE = {"decision": "BUY", "confidence": 82, "stop_atr_multiple": 1.5,
        "reward_risk": 2.0, "reason": "Positive structure and momentum."}

def test_valid_ai_buy_decision_is_normalised():
    result = validate_trade_decision(BASE)
    assert result["decision"] == "BUY"
    assert result["confidence"] == 82
    assert result["stop_atr_multiple"] == 1.5

@pytest.mark.parametrize("patch", [
    {"decision": "LONG"}, {"confidence": 101}, {"confidence": True},
    {"stop_atr_multiple": 0.1}, {"stop_atr_multiple": 3.1},
    {"reward_risk": 0.1}, {"reward_risk": 4.1}, {"reason": ""},
])
def test_invalid_model_output_is_rejected(patch):
    with pytest.raises(ValueError):
        validate_trade_decision({**BASE, **patch})

def test_wait_is_a_valid_non_trade_decision():
    result = validate_trade_decision({**BASE, "decision": "WAIT"})
    assert result["decision"] == "WAIT"
