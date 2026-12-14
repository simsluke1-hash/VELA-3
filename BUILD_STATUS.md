# VELA 3.2.1 — AI empty-response hotfix

## Changes in this package
- Retains the redesigned UI and operational AI Intelligence/Ollama page.
- Retains the cTrader historical Protobuf callback fix and broker reconciliation diagnostics.
- Adds diagnostic metadata when Ollama returns an empty chat message.
- Retries an empty model response once with 60 recent completed candles (same structured schema).
- Does not mark a candle as processed when AI inference fails; retry is delayed by 60 seconds to avoid request storms.
- Adds AI REQUEST / AI ERROR / AI RESPONSE activity events.

## Local verification
- Python compileall: PASS.
- Automated tests: 81 passed, 1 skipped (run with `PYTHONPATH=. pytest -q`).
- Actual Ollama inference on the user's Windows machine: NOT verified.
- Actual cTrader DEMO order submission: NOT verified.

This is a fail-closed DEMO-only hotfix, not a claim of production readiness. Empty or invalid model output still results in no order.
