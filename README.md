# VELA 3.2.3 — Automated cTrader DEMO

VELA 3.2.3 is built from the user's verified MT5 Auto Trader 1.4.2 foundation and preserves the 3.0.1 VELA desktop application, the 3.1.0 manual DEMO execution path, the cTrader/Open API connector, data store, Ollama integration, historical-data tools, risk tools and original Windows packaging approach.

## What 3.2.3 adds

- User-armed automated cTrader DEMO strategy execution.
- EMA20/EMA50 trend with RSI(14) confirmation on completed M5 or M15 candles.
- One selected instrument per automated session: XAUUSD, EURUSD, GBPUSD or USDJPY.
- Fixed volume entered in cTrader units and validated against broker min/max/step.
- Broker-side relative stop-loss at 1.5 ATR and take-profit at 2R.
- Broker-reported account balance and floating net P/L used to calculate an equity estimate.
- Daily equity drawdown stop, maximum simultaneous positions, and daily order-attempt cap checked before automated entries.
- Fresh live-quote requirement, broker-side position reconciliation, and fail-closed handling of account/API errors.
- Explicit START AUTOMATED DEMO and STOP ENGINE controls. Automation does not restart automatically when the app reopens.

## DEMO-only routing

The connector is hard-pinned to cTrader's DEMO endpoint and filters out live accounts. The application does not contain live-account routing or a live-account fallback. cTrader OAuth must be authorised with the `trading` permission; the older accounts-only grant is insufficient for order submission.

## Strategy and limits

The order signal is a deterministic EMA20/EMA50 + RSI(14) strategy. Ollama remains an advisory analysis feature; its output does not trigger orders in this release. The volume is fixed in units and is not calculated from the risk slider or a cash-risk budget.

The daily equity baseline is the first broker equity snapshot captured when the automation engine is started on a given UTC date. Losses incurred earlier that UTC day, before the first snapshot, are not included in that day's calculated drawdown. Broker net unrealised P/L excludes potential closing commission. The daily stop blocks further automated entries; it does not liquidate open positions. Each order has broker-side SL/TP, and existing positions remain open with those protections after the engine is stopped.

The app checks the account and broker positions on each scan, synchronises to the latest completed candle at startup, then evaluates a new candle once. If a signal appears but no fresh market quote is available yet, the signal is held and rechecked while that candle remains current.

## Build

Use `.github/workflows/windows-release.yml` from GitHub Actions. The default version is `3.2.3`. The recovered PyInstaller and Inno Setup packaging approach is retained. The installer remains `VELA-Setup.exe`; the internal executable and Windows data/credential namespaces intentionally remain `MT5AutoTrader` to preserve the known-working installation and credentials.

## Verification status

Local source verification: Python compilation passed; pytest reports **67 passed, 1 skipped**. The skipped GUI startup test requires the Windows/PySide6 desktop environment. This environment cannot authenticate to the user's cTrader account or run the Windows installer, so this release is not yet broker-verified. GitHub Actions must build it, then the user must test the complete order/SL/TP/close lifecycle on the cTrader DEMO account.


## 3.2.3 build diagnostic change
The frozen self-test now writes its full Python traceback to `%TEMP%\VELA-self-test.log`, and GitHub Actions prints that file if the packaged executable fails. This is intended to expose the actual hidden-windowed-executable failure rather than guessing at its cause. It is not claimed as a verified Windows fix until the workflow passes.
