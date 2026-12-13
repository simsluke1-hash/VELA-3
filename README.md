# VELA 3.0.1 — Intelligent Trading Systems

VELA is a native Windows trading research terminal evolved from the user's tested MT5 Auto Trader 1.4.2 codebase. The first VELA-branded release preserves the existing application capabilities and on-disk identity while updating the product-facing brand.

## Current capabilities

- Read-only cTrader demo authentication and market-price feed. Automated order submission remains disabled.
- Last-known quotes remain visible with source timestamps and explicit stale/market-closed state.
- Historical market data from the independent Dukascopy feed, with resumable local downloads and SQLite storage.
- Local Ollama integration for bounded, advisory risk analysis.
- Risk controls, historical strategy backtesting, local event journal and backups.
- SHA-256 verified in-app update delivery through GitHub Releases.

## Compatibility choices

The visible product name is VELA. To upgrade the already-tested MT5 Auto Trader installation without losing existing credentials, settings or historical data, this release intentionally retains the internal executable name `MT5AutoTrader.exe`, the Inno Setup AppId, the install directory, the Windows Credential Manager service name, the Qt settings namespace, and `%LOCALAPPDATA%\MT5AutoTrader` data directory. These are compatibility identifiers, not user-facing branding.

The installer and GitHub release asset are now named `VELA-Setup.exe`.

## Build

GitHub Actions workflow: `.github/workflows/windows-release.yml`. Run it manually with version `3.0.1`. The workflow executes pytest, creates the original PyInstaller onedir layout, builds the Inno Setup installer, computes its SHA-256 digest and publishes a GitHub Release with `latest.json`.

## Safety status

cTrader connectivity is read-only. AI risk recommendations are advisory and constrained by the configured risk ceiling. Autonomous or manual order submission is not enabled in this release.
