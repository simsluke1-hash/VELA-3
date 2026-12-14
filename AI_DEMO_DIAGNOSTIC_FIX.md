# VELA 3.2.1 — AI DEMO pipeline diagnostic fix

## Changes
- The first automated scan now evaluates the latest already-completed broker candle instead of only synchronising to it and waiting for another full timeframe. This removes an avoidable initial delay of up to one selected candle period.
- Added explicit `AUTO PIPELINE` activity events for account snapshot, position reconciliation, candle request/validation, Ollama request/result, risk gate and order submission.
- Added explicit broker/data failure events to identify the stage at which the engine stops.
- Existing DEMO-only routing, confidence threshold, fixed unit volume, ATR protection, daily equity stop, open-position cap and daily order cap are unchanged.

## Verification
- Python compilation: passed.
- Tests: `PYTHONPATH=. pytest -q` → 78 passed, 1 skipped.
- The skipped test requires a GUI environment. This package has not been run against a live cTrader DEMO session or a local Ollama server in this build environment.

## Important
This change improves first-scan behaviour and diagnostics; it cannot guarantee that Ollama will choose BUY/SELL or that the risk gates will approve a trade. A WAIT decision, stale quote, open position, daily limit or broker rejection should still prevent an order.
