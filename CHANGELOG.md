## 3.2.3 — Windows packaged self-test diagnostics
- Log frozen import/self-test exceptions to a temporary file so windowed PyInstaller builds do not hide the real traceback.
- GitHub Actions prints the diagnostic log on failure.
- Explicitly collect internal connectors, engine, data and AI packages.

# Changelog

## 3.2.2 — Automated cTrader DEMO
- Added explicitly armed automated order entry on cTrader DEMO.
- Added deterministic EMA20/EMA50 + RSI(14) strategy using completed M5/M15 bars.
- Added fixed broker-validated volume, ATR 1.5x protective stop and 2R target.
- Added broker balance and net unrealised P/L snapshot for daily equity drawdown controls.
- Enforced daily equity drawdown stop, max simultaneous positions and daily order-attempt limit before automatic entries.
- Added fresh live quote checks, account rights validation and fail-closed behavior.
- Added explicit STOP ENGINE; automation does not resume automatically after app restart.
- Kept Ollama advisory only; its outputs do not submit orders.
- Kept hard DEMO-only API endpoint and live-account rejection.

## 3.1.0 — Manual DEMO execution
- Added cTrader OAuth trading permission request.
- Added fixed cTrader DEMO-only market order path. Live accounts are rejected.
- Added broker contract metadata retrieval and broker min/max/step volume validation.
- Added required relative stop-loss and take-profit distances to new market orders.
- Orders require a recent live market update; initial snapshots and stale prices are blocked.
- Added broker reconciliation, open-position table and full-position close action.
- Enforced configured simultaneous-position and per-day submission-attempt caps on manual order entry; serialised entry/close requests.

## 3.0.1 — Initial VELA rebrand
- Rebranded the recovered MT5 Auto Trader 1.4.2 desktop application while preserving the application data identity and tested functionality.
