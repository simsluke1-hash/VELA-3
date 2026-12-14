# VELA 3.2.1 — AI DEMO trading integration

## Implemented in this recovery build
- User-armed autonomous AI DEMO workflow; app launch alone never starts automation.
- Local Ollama model makes the directional decision: BUY, SELL or WAIT, using completed cTrader OHLC candles and a fresh broker bid/ask quote.
- AI proposes bounded stop-loss distance (0.5–3.0 ATR) and reward/risk (0.5–4.0); VELA validates the response before execution.
- AI confidence must be at least 65 for BUY/SELL decisions; WAIT never submits an order.
- Ollama inference runs in a background Qt worker, not on the GUI thread.
- Malformed output, unavailable model, stale quotes, missing broker metadata or invalid protection cause the scan to send no order.
- Existing broker-side account/equity checks, daily drawdown stop, maximum open positions, daily order-attempt cap, fresh-quote requirement and cTrader broker-side SL/TP remain in force.
- Existing cTrader connector remains hard-pinned to DEMO and rejects live accounts.
- Fixed cTrader-unit order volume remains a user setting in this initial AI integration; cash-risk-based sizing is not implemented.
- AI does not yet autonomously modify or close open positions. Existing broker-side SL/TP and manual position close remain responsible for exits.
- STOP ENGINE prevents future automatic entries; it does not close existing positions or recall an order already submitted to cTrader.

## Verification
- Python compilation: PASS.
- Automated tests: **78 passed, 1 skipped** in the local test environment.
- AI decision schema tests cover BUY/SELL/WAIT, invalid direction, confidence bounds, stop bounds, target bounds and missing rationale.
- Windows PyInstaller/Inno Setup build, installed GUI launch, Ollama model inference on the user's PC and actual cTrader DEMO order lifecycle have **not** been verified locally. Verify those through GitHub Actions and controlled DEMO testing before treating this build as operational.


## 2026-12-14 hotfix verification
- Fixed `NameError: name 'Protobuf' is not defined` in cTrader historical trendbar decoding by using `self._protobuf.extract` from the connector instance.
- Added a regression test for the callback decoder reference.
- This addresses the exact exception shown in the user's screenshot. A live authenticated cTrader DEMO candle request and order lifecycle still require verification on the user's Windows machine.
