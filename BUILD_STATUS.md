# VELA 3.2.1 — Recovery build status

## Recovery changes applied
- Corrected the packaged application entry point: `run.py` imports `app.main`, so `app/main.py` now contains the 3.2.1 DEMO-capable application code that was previously present only in the repository-root `main.py`.
- Restored the two missing engine modules required by that application: `engine/auto_demo.py` and `engine/demo_execution.py`.
- Aligned the application, Windows executable metadata, installer default and tests to version 3.2.1.
- Updated the Windows release workflow to collect the application packages and run a diagnostic self-test against the frozen executable before creating the installer.
- Kept the existing MT5AutoTrader application identity, Credential Manager namespace, settings identity, data location and installer destination unchanged.

## Local verification performed in this workspace
- `python -m pytest tests -q`: **45 passed, 1 skipped**.
- Python source compilation (`python -m compileall -q .`): PASS.

## Not yet verified
- A Windows PyInstaller build and Inno Setup installer have not been executed in this Linux workspace.
- The packaged GUI has not been launched on Windows.
- A cTrader DEMO connection and DEMO order lifecycle have not been exercised.

The Windows GitHub Actions workflow performs the Windows build, frozen import/version self-test, installer creation and release publication. Do not treat this source ZIP as an already-built Windows installer.
