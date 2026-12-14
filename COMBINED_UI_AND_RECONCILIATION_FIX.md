# VELA 3.2.1 — UI + DEMO pipeline diagnostic revision

## Included
- VELA 3.2.1 remains the application version; this is not V4.0.
- Revised dark navy / teal UI, reorganised navigation and the AI Trading Desk label.
- Portfolio and AI Laboratory are clearly labelled design previews; they do not fabricate functionality or account data.
- Existing 3.2.1 trading, cTrader, Ollama, Data Centre, Strategy Lab and risk controls are retained.
- The first completed candle is eligible for the initial AI analysis; it no longer waits for an additional full candle after startup.
- Stage 2 reconciliation now logs the exact cTrader request/response expectation and validates that a position collection was returned.
- Broker futures have an independent watchdog at SDK timeout + 5 seconds. If the SDK does not resolve its Deferred, the app receives a timeout failure and pauses automation instead of remaining silently busy.
- Reconciliation request uses the cTrader API default for optional protection-order return behavior.

## Verification performed in this environment
- `python -m compileall -q .` — passed.
- `PYTHONPATH=. pytest -q` — 78 passed, 1 skipped.
- No live cTrader DEMO request was possible here. The Stage 2 transport fix therefore still requires confirmation against the user's authenticated DEMO session.
- A Windows GUI launch / PyInstaller build was not performed here.

## Safe test procedure
1. Stop the automated engine.
2. Back up the existing VELA data folder and source folder.
3. Extract this ZIP into a new directory; do not overwrite the working installation.
4. Launch VELA, reconnect to cTrader DEMO and Ollama.
5. Start automation and inspect Application Activity.
6. Expected progression: `Stage 1/5 complete` → `Stage 2/5` → `Stage 2/5 complete` → `Stage 3/5` → `Stage 4/5`.
7. If reconciliation times out, the log should now report `cTrader ProtoOAReconcileReq produced no response within 35s` and automation should pause. Do not bypass reconciliation or force an order.

This package does not guarantee that a trade will be placed. A valid AI decision and all independent risk/data/broker gates must still pass.
