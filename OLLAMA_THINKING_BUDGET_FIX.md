# VELA 3.2.1 — Ollama thinking-budget hotfix

## Evidence
The 14 December 2026 Activity Log showed:

`Ollama returned empty message.content (done_reason=length, prompt_tokens=3744, output_tokens=4448, thinking_chars=13759)`

The prior log also showed one valid structured WAIT decision, so the cTrader pipeline and at least one Ollama inference had succeeded. The later failure is specifically a generation-budget exhaustion: the thinking-capable model used its output budget in the separate `message.thinking` field and did not provide the required `message.content` JSON.

## Changes
- Send `think: false` to Ollama for VELA chat calls.
- Set `options.num_predict` to 512 for compact, structured responses (bounded in the client to 128–1024).
- Preserve the 8,192-token context window, temperature 0, JSON schema constraint, response validation, compact-candle retry and 60-second retry behaviour.
- Never parse the model's hidden `thinking` field as a trade decision.
- If the model still fails to provide valid JSON, VELA rejects the decision and sends no order.

## Verification
- `python -m compileall -q ai app connectors engine run.py`: passed.
- `PYTHONPATH=. pytest -q`: 83 passed, 1 skipped.
- Live Ollama/Qwen inference and cTrader DEMO execution: not run in this build environment; must be verified on the user's Windows PC.
