# VELA build status — 3.0.1

- Rebranded desktop window, sidebar, navigation, OAuth callback page, installer, executable file properties and release asset.
- Preserved the tested MT5 Auto Trader 1.4.2 application modules and build architecture.
- Preserved cTrader read-only connectivity, local Ollama risk analysis, Dukascopy history, SQLite store, risk controls and backtesting.
- Installer remains an in-place upgrade using the original AppId and install directory.
- Internal executable name remains `MT5AutoTrader.exe` for updater and install compatibility.
- Existing user data, settings and cTrader secrets remain in their original locations.
- Automated order submission remains disabled.

Validation in this packaging workspace: Python compilation and pytest. Windows build and installed-app checks are still required through GitHub Actions and the user's PC.
