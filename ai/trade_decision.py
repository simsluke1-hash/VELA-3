"""Structured local-LLM trade decisions for VELA DEMO automation.

The model chooses BUY/SELL/WAIT and proposes ATR protection. It never chooses
broker volume, bypasses account limits, or receives broker credentials. All
outputs are parsed and bounded before they can reach the execution connector.
"""
from __future__ import annotations
import json
import math
from ai.ollama_client import chat, OllamaError

TRADE_DECISION_SCHEMA = {
    "type": "object",
    "properties": {
        "decision": {"type": "string", "enum": ["BUY", "SELL", "WAIT"]},
        "confidence": {"type": "integer", "minimum": 0, "maximum": 100},
        "stop_atr_multiple": {"type": "number", "minimum": 0.5, "maximum": 3.0},
        "reward_risk": {"type": "number", "minimum": 0.5, "maximum": 4.0},
        "reason": {"type": "string"}
    },
    "required": ["decision", "confidence", "stop_atr_multiple", "reward_risk", "reason"]
}


def validate_trade_decision(payload: object) -> dict:
    if not isinstance(payload, dict):
        raise ValueError("AI decision must be a JSON object.")
    side = str(payload.get("decision", "")).upper()
    if side not in {"BUY", "SELL", "WAIT"}:
        raise ValueError("AI decision must be BUY, SELL or WAIT.")
    confidence = payload.get("confidence")
    if isinstance(confidence, bool) or not isinstance(confidence, (int, float)) or not math.isfinite(float(confidence)):
        raise ValueError("AI confidence is missing or invalid.")
    if not 0 <= float(confidence) <= 100:
        raise ValueError("AI confidence must be between 0 and 100.")
    stop = payload.get("stop_atr_multiple")
    rr = payload.get("reward_risk")
    for label, value, low, high in (("stop ATR", stop, .5, 3.0), ("reward/risk", rr, .5, 4.0)):
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(float(value)) or not low <= float(value) <= high:
            raise ValueError(f"AI {label} must be between {low} and {high}.")
    reason = str(payload.get("reason", "")).strip()
    if not reason:
        raise ValueError("AI decision did not provide a rationale.")
    return {"decision": side, "confidence": int(confidence),
            "stop_atr_multiple": float(stop), "reward_risk": float(rr),
            "reason": reason[:700]}


def decide_trade(model: str, symbol: str, timeframe: str, candles: list[dict], quote: dict) -> dict:
    """Ask Ollama to make the directional decision from completed OHLC bars."""
    if not model.strip():
        raise ValueError("Select an installed Ollama model before starting AI trading.")
    if len(candles) < 60:
        raise ValueError("At least 60 completed candles are required for an AI decision.")
    required = ("bid", "ask", "timestamp")
    if any(k not in quote for k in required):
        raise ValueError("A verified broker bid/ask quote is required for AI analysis.")
    bid, ask = float(quote["bid"]), float(quote["ask"])
    if not (math.isfinite(bid) and math.isfinite(ask) and bid > 0 and ask >= bid):
        raise ValueError("Broker quote failed validation.")
    recent = []
    for row in candles[-120:]:
        recent.append({k: float(row[k]) if k in {"open", "high", "low", "close"} else int(row[k])
                       for k in ("time_ms", "open", "high", "low", "close")})
    system = (
        "You are VELA, a systematic trading decision model operating on a cTrader DEMO account. "
        "Analyse the supplied completed OHLC candles and quote. Independently choose BUY, SELL, or WAIT. "
        "Do not assume a trade is required. Consider trend, momentum, volatility, recent structure, "
        "spread and adverse conditions. Return only JSON matching the schema. Choose stop distance "
        "between 0.5 and 3 ATR and reward/risk between 0.5 and 4. Do not provide volume or leverage. "
        "This is a DEMO experiment; never claim certainty or guaranteed profit."
    )
    market = {"symbol": symbol, "timeframe": timeframe, "quote": {"bid": bid, "ask": ask,
              "spread": ask-bid, "timestamp_ms": int(quote["timestamp"])}, "completed_candles": recent}
    messages = [{"role": "system", "content": system},
                {"role": "user", "content": json.dumps(market, separators=(",", ":")) +
                 "\nReturn JSON schema: " + json.dumps(TRADE_DECISION_SCHEMA)}]
    try:
        raw = chat(model, messages, timeout=180, format_schema=TRADE_DECISION_SCHEMA, think=False, num_predict=512)
    except OllamaError as exc:
        # Small local models can exhaust their context/output budget on a long
        # candle payload. Retry once with a compact 60-candle window; never
        # relax the structured schema or decision validation.
        if "empty message.content" not in str(exc) and "empty response" not in str(exc):
            raise
        compact_market = dict(market)
        compact_market["completed_candles"] = recent[-60:]
        compact_messages = [messages[0], {"role": "user", "content":
            json.dumps(compact_market, separators=(",", ":")) +
            "\nReturn JSON schema: " + json.dumps(TRADE_DECISION_SCHEMA)}]
        raw = chat(model, compact_messages, timeout=180, format_schema=TRADE_DECISION_SCHEMA, think=False, num_predict=512)
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError("Ollama returned malformed trade-decision JSON; no order was sent.") from exc
    result = validate_trade_decision(parsed)
    result.update({"symbol": symbol, "timeframe": timeframe, "model": model,
                   "quote_timestamp": int(quote["timestamp"])})
    return result
