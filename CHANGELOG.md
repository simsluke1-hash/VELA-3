# Changelog

## 3.2.1 — Automated cTrader DEMO
- Added explicitly armed automated order entry on cTrader DEMO.
- Added deterministic EMA20/EMA50 + RSI(14) strategy using completed M5/M15 bars.
- Added fixed broker-validated volume, ATR 1.5x protective stop and 2R target.
- Added broker balance and net unrealised P/L snapshot for daily equity drawdown controls.
- Enforced daily equity drawdown stop, max simultaneous positions and daily order-attempt limit before automatic entries.
- Added fresh live quote checks, account rights validation and fail-closed behavior.
- Added explicit STOP ENGINE; automation does not resume automatically after app restart.
- Kept Ollama advisory only; its outputs do not submit orders.
- Kept hard DEMO-only API endpoint and live-account rejection.

## 3.1.0 — Manual DEMO execution
- Added cTrader OAuth trading permission request.
- Added fixed cTrader DEMO-only market order path. Live accounts are rejected.
- Added broker contract metadata retrieval and broker min/max/step volume validation.
- Added required relative stop-loss and take-profit distances to new market orders.
- Orders require a recent live market update; initial snapshots and stale prices are blocked.
- Added broker reconciliation, open-position table and full-position close action.
- Enforced configured simultaneous-position and per-day submission-attempt caps on manual order entry; serialised entry/close requests.

## 3.0.1 — Initial VELA rebrand
- Rebranded the recovered MT5 Auto Trader 1.4.2 desktop application while preserving the application data identity and tested functionality.

## 3.2.1 AI DEMO integration (recovery update)
- Replaced EMA/RSI directional entry signals with local Ollama BUY/SELL/WAIT decisions based on completed cTrader candles and a fresh broker quote.
- Added strict JSON decision validation and bounded AI-proposed ATR stop / reward-risk values.
- Added a background Qt worker for inference; AI errors fail closed and do not submit orders.
- Retained the independent DEMO execution and account-protection gates.
- Fixed frozen self-test handling so successful SystemExit(0) is not misreported as a failure.
- Position volume remains fixed in cTrader units; autonomous position modification/closure is not included yet.

## 3.2.1 UI navigation hotfix
- Restored the functional **AI Intelligence** page in the redesigned navigation.
- Reconnected the existing Ollama controls (connect/refresh, installed-model selection, model download, local AI test and advisory risk review) to the visible navigation.
- Kept **AI Laboratory** as the clearly labelled V4 design preview; it no longer replaces the operational Ollama page.
- Added a GUI smoke test asserting that the AI Intelligence navigation item, Ollama page and model controls exist and map to the same stack index.


## 3.2.1 hotfix — cTrader historical callback
- Fixed a NameError in the historical-candle response callback: the OpenApiPy `Protobuf` import is local to `_run_reactor`, while the Deferred callback executes in `_send`. The callback now uses the connector instance's stored decoder (`self._protobuf.extract`).
- Added a regression test to prevent reintroducing the out-of-scope `Protobuf` reference.

## 3.2.1 hotfix — Ollama empty-response handling and retry
- Added response diagnostics for empty Ollama chat content, including completion reason and token counts (without logging prompts or market data).
- If Ollama returns empty content on the full 120-candle request, retry once with the latest 60 completed candles while retaining the same structured JSON schema and strict validation.
- Failed AI inference no longer marks the candle as successfully processed. The same completed candle remains eligible for a retry after a 60-second cooldown.
- Added explicit AI REQUEST, AI ERROR and AI RESPONSE activity events.
- No strategy thresholds, fixed order volume, or DEMO execution guardrails were relaxed.

## Ollama thinking-budget hotfix
- Disable separate model thinking for structured autonomous trade decisions (`think: false`) so reasoning tokens cannot consume the response budget before JSON content is emitted.
- Bound decision generation to 512 output tokens while retaining the 8,192-token context window and strict JSON schema validation.
- Keep the existing compact-candle retry and 60-second retry policy; empty or malformed content still cannot submit an order.
- Add client tests verifying thinking is disabled and generation limits are enforced.
