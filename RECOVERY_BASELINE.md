# VELA 3 recovery and compatibility notes

VELA 3 is based on the user's last-known-working MT5 Auto Trader 1.4.2 source. The 3.0.0 recovery build was successfully produced by GitHub Actions and installed and tested by the user. The 3.0.1 VELA rebrand and 3.1.0 manual cTrader DEMO order path build on that baseline.

## Compatibility-critical identifiers retained
- PyInstaller application directory/executable: `dist/MT5AutoTrader/MT5AutoTrader.exe`.
- Inno Setup AppId and install directory: `{localappdata}\\Programs\\MT5AutoTrader`.
- Windows Credential Manager service: `MT5AutoTrader`.
- Qt QSettings organization/application namespace: `MT5AutoTrader`.
- Persistent data directory: `%LOCALAPPDATA%\\MT5AutoTrader`.
- Existing cTrader, historical data, Ollama, risk, backtest and database modules retained.

These identifiers remain unchanged to preserve the already tested install, credentials and user data. Visible UI, installer and release branding are VELA.

## 3.2.0 automation scope
- Deterministic EMA20/EMA50 + RSI(14) automated strategy for M5/M15 completed candles.
- Runs only after the user explicitly starts it and approves the confirmation dialog.
- Fixed cTrader units with broker validation; 1.5 ATR stop and 2R take-profit attached at the broker.
- Daily drawdown baseline, max positions and daily trade-attempt cap enforced before entries.
- Stop control prevents future entries; it does not close open positions or cancel an order already submitted to the broker.
- Ollama remains advisory and does not generate order signals in this release.

## Environment lock
- Connector endpoint: `PROTOBUF_DEMO_HOST` only.
- Live accounts filtered out before account authentication; no live endpoint or live-account fallback is present.
- OAuth `trading` scope is required for order entry.
