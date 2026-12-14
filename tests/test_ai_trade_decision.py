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


def test_empty_ollama_response_retries_with_compact_candle_window(monkeypatch):
    import json
    import ai.trade_decision as module
    from ai.ollama_client import OllamaError

    calls = []
    payload = {"decision": "WAIT", "confidence": 55,
              "stop_atr_multiple": 1.5, "reward_risk": 2.0,
              "reason": "No clear directional edge."}

    def fake_chat(model, messages, timeout=180, format_schema=None, think=False, num_predict=512):
        calls.append(messages)
        if len(calls) == 1:
            raise OllamaError("Ollama returned empty message.content")
        return json.dumps(payload)

    monkeypatch.setattr(module, "chat", fake_chat)
    candles = [{"time_ms": i * 300000, "open": 1.0, "high": 1.1,
                "low": 0.9, "close": 1.0 + i * 0.0001} for i in range(120)]
    result = module.decide_trade("qwen3.5:4b", "EURUSD", "M5", candles,
                                 {"bid": 1.1, "ask": 1.1001, "timestamp": 1})
    assert result["decision"] == "WAIT"
    first = json.loads(calls[0][1]["content"].split("\nReturn JSON schema:")[0])
    second = json.loads(calls[1][1]["content"].split("\nReturn JSON schema:")[0])
    assert len(first["completed_candles"]) == 120
    assert len(second["completed_candles"]) == 60


def test_non_empty_ollama_error_is_not_retried(monkeypatch):
    import ai.trade_decision as module
    from ai.ollama_client import OllamaError
    calls = []

    def fake_chat(*args, **kwargs):
        calls.append(1)
        raise OllamaError("Ollama API /api/chat failed: connection refused")

    monkeypatch.setattr(module, "chat", fake_chat)
    candles = [{"time_ms": i * 300000, "open": 1.0, "high": 1.1,
                "low": 0.9, "close": 1.0 + i * 0.0001} for i in range(60)]
    with pytest.raises(OllamaError):
        module.decide_trade("qwen3.5:4b", "EURUSD", "M5", candles,
                            {"bid": 1.1, "ask": 1.1001, "timestamp": 1})
    assert len(calls) == 1
