# VELA 3.2.1 UI navigation hotfix

## Issue
The redesigned sidebar replaced the old operational AI Intelligence navigation entry with the V4 AI Laboratory preview. The Ollama page and controls still existed in source, but were not added to the stacked page list. The automated trading start guard still correctly required an installed, selected, connected Ollama model, so the user could not arm the engine from the new UI.

## Fix
- Added a dedicated **AI Intelligence** sidebar item.
- Added the existing `ollama_tab()` page to the stacked widget at the matching navigation index.
- Kept **AI Laboratory** as a separate V4 preview page.
- Updated page title/subtitle mapping.
- Added a GUI smoke test for navigation/page/controls alignment.

## User steps
1. Stop VELA and keep the previous installation as a backup.
2. Extract this package to a new folder.
3. Launch VELA and open **AI Intelligence**.
4. Click **Connect / refresh Ollama**.
5. Select an installed model (for example, the model already installed on the PC).
6. Click **Test local AI** and confirm it succeeds.
7. Return to **AI Trading Desk** and start automated DEMO only after cTrader DEMO is connected and the account data is loaded.

This patch restores access to the existing Ollama integration; it does not change the AI strategy, risk rules, fixed-volume sizing, or broker execution logic.

## Verification
- `python -m py_compile app/main.py`: passed.
- `PYTHONPATH=. pytest -q`: 78 passed, 1 skipped.
- The skipped GUI test requires PySide6, which is not installed in this build environment. A Windows GUI launch and authenticated Ollama/cTrader DEMO test remain outstanding.
