# VELA 3.2.3 — Automated cTrader DEMO milestone

## Implemented
- User-armed automated cTrader DEMO entries; app launch alone never starts automation.
- EMA20/EMA50 + RSI(14) strategy evaluated only on completed M5/M15 candles.
- One selected watchlist instrument per session.
- Fixed cTrader-unit volume validated against broker limits.
- Broker-side SL = 1.5 ATR and TP = 2R.
- Broker account balance + net floating P/L equity estimate, daily drawdown stop, maximum open positions, daily submission-attempt cap.
- Fresh post-subscription market-update quote required before entry.
- Broker positions reconciled before an automated entry; account/API failures stop the engine.
- Explicit STOP ENGINE control. Stopping the engine prevents future automatic entries, not existing-position management or SL/TP at the broker.
- Connector remains hard-pinned to cTrader DEMO and rejects live accounts.

## Not included / limitations
- Ollama does not choose or approve the automated trade signal in this release; strategy signal is deterministic EMA/RSI.
- Fixed units, not cash-risk-based position sizing. The risk slider remains advisory for this strategy volume.
- Daily drawdown baseline is first broker equity snapshot captured when the engine starts on that UTC date. Earlier same-day losses before that snapshot are not included.
- Broker net unrealised P/L excludes possible closing commission.
- Daily equity stop blocks new automated entries; it does not force-close existing positions.
- Auto mode does not auto-close on an opposite signal; broker-side SL/TP, or manual close, manages exits.
- An order already submitted to cTrader cannot be recalled by pressing STOP; STOP prevents later entries.

## Verification
- Python compilation: PASS.
- Automated tests: **67 passed, 1 skipped**.
- One skipped test requires the PySide6 GUI runtime.
- Windows packaging, GUI launch and live cTrader DEMO order lifecycle are not verified by this local test run. Verify these via GitHub Actions and the user's cTrader DEMO account before treating the milestone as operational.


## 3.2.3 diagnostic note
The previous Windows packaged self-test failed, but the windowed executable suppressed the underlying traceback. This version writes the exception to `%TEMP%\VELA-self-test.log` and prints it in the Actions log. The exact underlying packaging/runtime cause remains unconfirmed until this diagnostic run completes.
