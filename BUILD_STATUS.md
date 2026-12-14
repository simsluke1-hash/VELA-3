# Build status — Ollama thinking-budget hotfix

- Base: VELA 3.2.1 AI DEMO source with UI/navigation, cTrader reconciliation and Protobuf fixes, and Ollama empty-response retry.
- Fix: disable Qwen/Ollama thinking for structured trade-decision calls and cap generated output at 512 tokens.
- Python compilation: PASS.
- Automated tests: 83 passed, 1 skipped (`PYTHONPATH=. pytest -q`).
- Live Ollama inference: NOT VERIFIED here.
- Authenticated cTrader DEMO order execution: NOT VERIFIED here.
- Safety: malformed/empty AI content remains a hard no-order condition; no risk limits were relaxed.
