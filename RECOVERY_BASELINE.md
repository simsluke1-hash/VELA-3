# VELA 3 recovery and compatibility notes

This release is based on the user's last-known-working MT5 Auto Trader 1.4.2 source, which was subsequently built and installed successfully as VELA 3.0.0.

## Rebrand scope (3.0.1)
- Updated visible desktop title, sidebar identity, page names, OAuth callback text, installer display name, shortcuts, icon, file properties and release asset to VELA.
- Updated updater download filename to `VELA-Setup.exe`, matching the published GitHub release asset.
- Updated application version to 3.0.1.

## Compatibility-critical identifiers retained
- PyInstaller app directory and executable: `dist/MT5AutoTrader/MT5AutoTrader.exe`.
- Inno Setup AppId and install directory: `{localappdata}\Programs\MT5AutoTrader`.
- Windows Credential Manager service: `MT5AutoTrader`.
- Qt QSettings organization/application namespace: `MT5AutoTrader`.
- Persistent data directory: `%LOCALAPPDATA%\MT5AutoTrader`.
- The original cTrader, historical data, Ollama, risk, backtest and database modules are retained.

These identifiers are intentionally not renamed in the first branded release. Changing them would require a separate migration of existing user data, credentials, updater restart paths and installed binaries.

## Safety
cTrader remains read-only and automated order submission remains disabled.
