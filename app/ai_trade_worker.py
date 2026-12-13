"""Non-blocking Qt worker for autonomous local Ollama trade decisions."""
from PySide6.QtCore import QThread, Signal
from ai.ollama_client import start_server_if_needed
from ai.trade_decision import decide_trade

class AITradeDecisionWorker(QThread):
    succeeded = Signal(object)
    failed = Signal(str)

    def __init__(self, model, symbol, timeframe, candles, quote, parent=None):
        super().__init__(parent)
        self.model, self.symbol, self.timeframe = model, symbol, timeframe
        self.candles, self.quote = candles, quote

    def run(self):
        try:
            start_server_if_needed()
            self.succeeded.emit(decide_trade(self.model, self.symbol, self.timeframe,
                                             self.candles, self.quote))
        except Exception as exc:
            self.failed.emit(str(exc))
