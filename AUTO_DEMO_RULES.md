# Automated DEMO rules — VELA 3.2.1

| Rule | Current behaviour |
|---|---|
| Environment | cTrader DEMO endpoint only; live accounts rejected |
| Arming | User presses START AUTOMATED DEMO and confirms |
| Strategy | EMA20/EMA50 trend with RSI(14) confirmation |
| Timeframes | M5 or M15; completed candles only |
| Instruments | One selected symbol from XAUUSD, EURUSD, GBPUSD, USDJPY |
| Entry | Market order in the direction of BUY/SELL signal |
| Position volume | Fixed units configured by user; broker min/max/step validated |
| Stop loss | 1.5 × ATR from last completed candle, attached broker-side |
| Take profit | 2 × stop distance (2R), attached broker-side |
| Daily loss gate | Current broker equity estimate compared with first engine-start equity snapshot for that UTC day |
| Position cap | Broker positions reconciled before new entry |
| Daily attempt cap | Local VELA order-attempt count checked before new entry |
| Price gate | A fresh live market-update quote is required; initial/closed/stale snapshots cannot trigger orders |
| Stop | Prevents subsequent automatic entries; does not close existing positions |
| Restart | Auto mode remains stopped after application restart |
| AI | Ollama is advisory; not used to generate order signals |

## Important boundaries
- The daily baseline does not include losses that occurred earlier in the UTC day before the first automated scan.
- Broker `netUnrealizedPnL` does not include potential closing commission, so the equity figure is an estimate for the daily stop.
- No automatic exit is triggered by an opposite strategy signal. Positions rely on their broker-side SL/TP or manual closure.
- Fixed volume is not cash-risk-based position sizing; the risk percentage slider does not calculate the order volume in this release.
- A broker order already sent cannot be withdrawn by pressing STOP.
