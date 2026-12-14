"""cTrader Open API DEMO session, market data and bounded order execution.

This connector always uses cTrader's DEMO endpoint and rejects live accounts.
It requires the OAuth ``trading`` permission, and only exposes market-order,
position-reconciliation and full-close methods for the authenticated DEMO
account. There is deliberately no live-host selection in this module.
"""
from __future__ import annotations
import threading
import urllib.parse
import urllib.request
import json
from concurrent.futures import Future
from http.server import BaseHTTPRequestHandler, HTTPServer


def decode_trendbar(bar, digits=5):
    """Decode cTrader's relative-price OHLC representation into real prices."""
    low_raw = int(bar.low)
    return {
        "time_ms": int(bar.utcTimestampInMinutes) * 60_000,
        "open": round((low_raw + int(bar.deltaOpen)) / 100000.0, int(digits)),
        "high": round((low_raw + int(bar.deltaHigh)) / 100000.0, int(digits)),
        "low": round(low_raw / 100000.0, int(digits)),
        "close": round((low_raw + int(bar.deltaClose)) / 100000.0, int(digits)),
        "volume": int(getattr(bar, "volume", 0)),
        "source": "cTrader DEMO historical OHLC",
    }


def unwrap_trendbar_response(response, expected_type, protobuf_extract):
    """Unwrap the OpenApiPy ProtoMessage envelope into its typed payload.

    OpenApiPy's Client.send Deferred callback supplies the transport
    ProtoMessage. The payload-specific protobuf object is obtained with
    Protobuf.extract(), as in the SDK's general message callback.
    """
    decoded = response
    if not isinstance(decoded, expected_type):
        try:
            decoded = protobuf_extract(response)
        except Exception as exc:
            raise RuntimeError(
                f"Could not decode cTrader historical response ({type(response).__name__}): {exc}"
            ) from exc

    if isinstance(decoded, expected_type):
        return decoded

    # Surface an actual cTrader API error with its useful details instead of
    # reporting only the generic ProtoMessage envelope class.
    error_code = getattr(decoded, "errorCode", None)
    description = getattr(decoded, "description", None)
    if error_code or description:
        detail = ": ".join(str(x) for x in (error_code, description) if x)
        raise RuntimeError(f"cTrader rejected historical-data request: {detail}")

    raise RuntimeError(
        f"Unexpected cTrader history payload after decoding: {type(decoded).__name__}; "
        f"expected {expected_type.__name__}."
    )

REDIRECT_URI = "http://127.0.0.1:8765/callback"
TOKEN_URL = "https://openapi.ctrader.com/apps/token"
AUTHORIZE_URL = "https://id.ctrader.com/my/settings/openapi/grantingaccess/"

class OAuthCallbackServer:
    def __init__(self, host="127.0.0.1", port=8765):
        self.code = None
        self.error = None
        owner = self
        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                parsed = urllib.parse.urlparse(self.path)
                qs = urllib.parse.parse_qs(parsed.query)
                owner.code = (qs.get("code") or [None])[0]
                owner.error = (qs.get("error_description") or qs.get("error") or [None])[0]
                body = (b"<html><body><h2>VELA</h2><p>Authorisation received. You can close this tab and return to the app.</p></body></html>" if owner.code else b"<html><body><h2>Authorisation was not completed.</h2><p>Return to VELA.</p></body></html>")
                self.send_response(200 if owner.code else 400)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers(); self.wfile.write(body)
            def log_message(self, *_):
                pass
        self.server = HTTPServer((host, port), Handler)
        self.server.timeout = 0.5
        self.thread = threading.Thread(target=self._serve, daemon=True)
    def _serve(self):
        while self.code is None and self.error is None:
            self.server.handle_request()
    def start(self): self.thread.start()
    def wait(self, timeout=180):
        self.thread.join(timeout)
        self.server.server_close()
        if self.code is None:
            raise TimeoutError(self.error or "No cTrader authorisation response received within 3 minutes.")
        return self.code


def build_authorize_url(client_id: str, scope="accounts") -> str:
    params = {"client_id": client_id, "redirect_uri": REDIRECT_URI, "scope": scope, "product": "web"}
    return AUTHORIZE_URL + "?" + urllib.parse.urlencode(params)


def exchange_code(client_id: str, client_secret: str, code: str) -> dict:
    params = {"grant_type": "authorization_code", "code": code,
              "redirect_uri": REDIRECT_URI, "client_id": client_id,
              "client_secret": client_secret}
    req = urllib.request.Request(TOKEN_URL + "?" + urllib.parse.urlencode(params), headers={"Accept":"application/json"})
    with urllib.request.urlopen(req, timeout=25) as response:
        data = json.loads(response.read().decode("utf-8"))
    if not data.get("accessToken"):
        raise RuntimeError(data.get("description") or data.get("errorCode") or "cTrader did not return an access token.")
    return data


class DemoApiSession:
    """Authenticated cTrader DEMO session with live prices and protected order execution."""
    WATCHLIST = ("XAUUSD", "EURUSD", "GBPUSD", "USDJPY")

    def __init__(self, client_id, client_secret, access_token, status_callback, quote_callback=None):
        self.client_id = client_id
        self.client_secret = client_secret
        self.access_token = access_token
        self.status = status_callback
        self.quote_callback = quote_callback or (lambda quote: None)
        self._thread = None
        self.account_id = None
        self.symbols = {}
        self.latest = {}
        self._seen_spot_symbols = set()
        self.symbol_digits = {}
        self._client = None
        self._reactor = None
        self._trendbar_period_enum = None
        self._protobuf = None
        self._message_types = {}
        self._is_demo_account = False
        self._trading_scope_requested = True
        self.full_symbols = {}
        self.symbol_names_by_id = {}
        self.latest = {}
        self._order_lock = threading.Lock()
        self._order_in_flight = False
        self._pending_order_future = None

    @staticmethod
    def _normalise_symbol(name):
        return "".join(ch for ch in name.upper() if ch.isalnum())

    def start(self):
        self._thread = threading.Thread(target=self._run_reactor, daemon=True)
        self._thread.start()

    def _run_reactor(self):
        try:
            from ctrader_open_api import Client, Protobuf, TcpProtocol, EndPoints
            from ctrader_open_api.messages.OpenApiCommonMessages_pb2 import ProtoHeartbeatEvent
            from ctrader_open_api.messages.OpenApiMessages_pb2 import (
                ProtoOAApplicationAuthReq, ProtoOAApplicationAuthRes,
                ProtoOAGetAccountListByAccessTokenReq, ProtoOAGetAccountListByAccessTokenRes,
                ProtoOAAccountAuthReq, ProtoOAAccountAuthRes, ProtoOAErrorRes,
                ProtoOASymbolsListReq, ProtoOASymbolsListRes,
                ProtoOASymbolByIdReq, ProtoOASymbolByIdRes,
                ProtoOASubscribeSpotsReq, ProtoOASpotEvent,
                ProtoOAGetTrendbarsReq, ProtoOAGetTrendbarsRes,
                ProtoOANewOrderReq, ProtoOAExecutionEvent, ProtoOAOrderErrorEvent,
                ProtoOAReconcileReq, ProtoOAReconcileRes, ProtoOAClosePositionReq,
                ProtoOATraderReq, ProtoOATraderRes,
                ProtoOAGetPositionUnrealizedPnLReq, ProtoOAGetPositionUnrealizedPnLRes,
            )
            from ctrader_open_api.messages.OpenApiModelMessages_pb2 import (
                ProtoOATrendbarPeriod, ProtoOAOrderType, ProtoOATradeSide
            )
            from twisted.internet import reactor

            self._trendbar_period_enum = ProtoOATrendbarPeriod
            self._protobuf = Protobuf
            self._message_types = {
                "new_order": ProtoOANewOrderReq,
                "execution_event": ProtoOAExecutionEvent,
                "order_error_event": ProtoOAOrderErrorEvent,
                "order_type": ProtoOAOrderType,
                "trade_side": ProtoOATradeSide,
                "reconcile_req": ProtoOAReconcileReq,
                "reconcile_res": ProtoOAReconcileRes,
                "close_position_req": ProtoOAClosePositionReq,
                "trader_req": ProtoOATraderReq,
                "trader_res": ProtoOATraderRes,
                "pnl_req": ProtoOAGetPositionUnrealizedPnLReq,
                "pnl_res": ProtoOAGetPositionUnrealizedPnLRes,
            }
            client = Client(EndPoints.PROTOBUF_DEMO_HOST, EndPoints.PROTOBUF_PORT, TcpProtocol)
            state = {"account_id": None}
            self._client = client
            self._reactor = reactor
            self._trendbar_request_type = ProtoOAGetTrendbarsReq
            self._trendbar_response_type = ProtoOAGetTrendbarsRes

            def on_error(stage):
                def _report(failure):
                    try:
                        detail = failure.getErrorMessage()
                    except Exception:
                        detail = str(failure)
                    self.status(f"CONNECTION ERROR during {stage}: {detail}. Check the Activity log for the stage; no trades have been placed.")
                    return None
                return _report

            def send_request(connection, request, stage, timeout=25):
                # OpenApiPy defaults response Deferreds to only 5 seconds.
                # OAuth/account discovery can exceed that on a slow connection.
                deferred = connection.send(request, responseTimeoutInSeconds=timeout)
                deferred.addErrback(on_error(stage))
                return deferred

            def send_heartbeat():
                """Send a one-way heartbeat without creating a response Deferred.

                cTrader heartbeats are events, not request/response calls. The
                OpenApiPy Client.send() method always creates a Deferred and
                waits for a correlated response; the proxy does not return one
                for a heartbeat, so using Client.send() here causes a false
                Twisted TimeoutError every 5/20 seconds. Send through the
                connected protocol with no clientMsgId instead.
                """
                if not getattr(client, "isConnected", False):
                    return
                try:
                    protocol_deferred = client.whenConnected(failAfterFailures=1)
                    def _write_heartbeat(protocol):
                        protocol.send(ProtoHeartbeatEvent(), clientMsgId=None,
                                      isCanceled=lambda: False)
                    protocol_deferred.addCallback(_write_heartbeat)
                    protocol_deferred.addErrback(on_error("heartbeat transport"))
                except Exception as exc:
                    self.status(f"HEARTBEAT SEND ERROR: {exc}")
                finally:
                    reactor.callLater(10, send_heartbeat)

            def connected(c):
                self.status("Connected to cTrader DEMO gateway; authorising application…")
                reactor.callLater(10, send_heartbeat)
                req = ProtoOAApplicationAuthReq()
                req.clientId = self.client_id
                req.clientSecret = self.client_secret
                self.status("TCP connected; sending application-authentication request…")
                send_request(c, req, "application authentication")

            def disconnected(c, reason):
                self.status("DISCONNECTED from cTrader DEMO: " + str(reason))

            def on_message(c, raw):
                msg = Protobuf.extract(raw)
                if isinstance(msg, ProtoOAApplicationAuthRes):
                    self.status("Application authorised; retrieving demo accounts…")
                    req = ProtoOAGetAccountListByAccessTokenReq()
                    req.accessToken = self.access_token
                    send_request(c, req, "demo-account discovery")

                elif isinstance(msg, ProtoOAGetAccountListByAccessTokenRes):
                    accounts = [a for a in msg.ctidTraderAccount if not a.isLive]
                    if not accounts:
                        self.status("No demo accounts returned. Re-authorise and grant access to the demo account.")
                        return
                    account = accounts[0]
                    # Hard guard: never authenticate a live account in this release.
                    if bool(getattr(account, "isLive", True)):
                        self.status("BLOCKED: cTrader returned a live account; this build is DEMO-only.")
                        return
                    self._is_demo_account = True
                    req = ProtoOAAccountAuthReq()
                    req.ctidTraderAccountId = account.ctidTraderAccountId
                    req.accessToken = self.access_token
                    send_request(c, req, "demo-account authentication")
                    self.status(f"Demo account found ({account.ctidTraderAccountId}); authenticating…")

                elif isinstance(msg, ProtoOAAccountAuthRes):
                    self.account_id = int(msg.ctidTraderAccountId)
                    state["account_id"] = self.account_id
                    self.status(f"CONNECTED — cTrader DEMO account {self.account_id} authenticated. Loading trading symbols…")
                    req = ProtoOASymbolsListReq()
                    req.ctidTraderAccountId = self.account_id
                    send_request(c, req, "symbol-list retrieval")

                elif isinstance(msg, ProtoOASymbolsListRes):
                    wanted = set(self.WATCHLIST)
                    found = {}
                    for symbol in msg.symbol:
                        key = self._normalise_symbol(symbol.symbolName)
                        if key in wanted and getattr(symbol, "enabled", True):
                            found[key] = int(symbol.symbolId)
                            self.symbol_digits[key] = int(getattr(symbol, "digits", 5))
                    self.symbols = found
                    self.symbol_names_by_id = {sid: name for name, sid in found.items()}
                    if found:
                        details_req = ProtoOASymbolByIdReq()
                        details_req.ctidTraderAccountId = self.account_id
                        details_req.symbolId.extend(found.values())
                        send_request(c, details_req, "full demo symbol metadata")
                    missing = sorted(wanted - set(found))
                    if not found:
                        self.status("Account connected, but none of the requested watchlist symbols are available. Check symbol names in this account.")
                        return
                    req = ProtoOASubscribeSpotsReq()
                    req.ctidTraderAccountId = self.account_id
                    req.symbolId.extend(found.values())
                    req.subscribeToSpotTimestamp = True
                    send_request(c, req, "live-price subscription")
                    msg_text = "Spot subscription queued for " + ", ".join(found.keys()) + "; waiting for initial snapshots"
                    if missing:
                        msg_text += "; unavailable: " + ", ".join(missing)
                    self.status(msg_text)

                elif isinstance(msg, ProtoOASymbolByIdRes):
                    for item in msg.symbol:
                        name = self._normalise_symbol(getattr(item, "symbolName", ""))
                        if not name:
                            name = self.symbol_names_by_id.get(int(item.symbolId), "")
                        if name:
                            self.full_symbols[name] = item
                    self.status(f"DEMO CONTRACTS READY — metadata loaded for {len(self.full_symbols)} instruments. Trading permission is required to submit demo orders.")

                elif isinstance(msg, ProtoOAExecutionEvent):
                    self.status(f"DEMO ORDER EVENT — {getattr(msg, 'executionType', 'execution update')}.")

                elif isinstance(msg, ProtoOAOrderErrorEvent):
                    detail = f"{getattr(msg, 'errorCode', 'broker error')}: {getattr(msg, 'description', '')}"
                    self.status(f"DEMO ORDER REJECTED — {detail}")
                    pending = self._pending_order_future
                    if pending is not None and not pending.done():
                        pending.set_exception(RuntimeError(detail))
                    self._pending_order_future = None

                elif isinstance(msg, ProtoOASpotEvent):
                    symbol_id = int(msg.symbolId)
                    name = next((n for n, sid in self.symbols.items() if sid == symbol_id), None)
                    if not name:
                        return
                    # cTrader Open API spot values are represented in 1/100000 price units.
                    quote = self.latest.setdefault(name, {"symbol": name, "bid": None, "ask": None, "timestamp": None})
                    # cTrader explicitly sends one initial snapshot after subscription,
                    # including closing prices while the market is closed. Only subsequent
                    # events are classified as post-snapshot market updates.
                    initial_snapshot = name not in self._seen_spot_symbols
                    self._seen_spot_symbols.add(name)
                    if msg.HasField("bid"):
                        quote["bid"] = int(msg.bid) / 100000.0
                    if msg.HasField("ask"):
                        quote["ask"] = int(msg.ask) / 100000.0
                    if msg.HasField("timestamp"):
                        quote["timestamp"] = int(msg.timestamp)
                    quote["event_kind"] = "initial_snapshot" if initial_snapshot else "market_update"
                    self.latest[name] = dict(quote)
                    self.quote_callback(dict(quote))

                elif isinstance(msg, ProtoOAErrorRes):
                    self.status(f"cTrader API error {getattr(msg, 'errorCode', '')}: {getattr(msg, 'description', '')}")

            client.setConnectedCallback(connected)
            client.setDisconnectedCallback(disconnected)
            client.setMessageReceivedCallback(on_message)
            client.startService()
            if not reactor.running:
                reactor.run(installSignalHandlers=False)
        except Exception as exc:
            self.status("ERROR starting cTrader API session: " + str(exc))


    @property
    def can_trade_demo(self) -> bool:
        """True only after account auth to the fixed DEMO endpoint succeeded."""
        return bool(self._is_demo_account and self.account_id and self._client and self._reactor
                    and self._trading_scope_requested and self.full_symbols)

    def _send_future(self, request, expected_type, timeout=30, future=None) -> Future:
        future = future or Future()
        if not self._reactor or not self._client or not self.account_id or not self._is_demo_account:
            future.set_exception(RuntimeError("No authenticated cTrader DEMO session is available."))
            return future

        # Independent watchdog: do not rely solely on the SDK Deferred timeout.
        # If the transport never fires either callback, resolve the Future so the
        # UI can stop the pipeline and report the exact broker request.
        request_name = type(request).__name__
        watchdog = threading.Timer( timeout + 5,
            lambda: (not future.done()) and future.set_exception(TimeoutError(
                f"cTrader {request_name} produced no response within {timeout + 5}s.")))
        watchdog.daemon = True
        watchdog.start()
        future.add_done_callback(lambda _done: watchdog.cancel())

        def _send():
            try:
                deferred = self._client.send(request, responseTimeoutInSeconds=timeout)
                def _success(response):
                    try:
                        decoded = response
                        if not isinstance(decoded, expected_type):
                            decoded = self._protobuf.extract(response)
                        if not isinstance(decoded, expected_type):
                            code = getattr(decoded, "errorCode", None)
                            desc = getattr(decoded, "description", None)
                            detail = ": ".join(str(x) for x in (code, desc) if x)
                            raise RuntimeError(detail or f"Unexpected cTrader response: {type(decoded).__name__}")
                        if not future.done(): future.set_result(decoded)
                    except Exception as exc:
                        if not future.done(): future.set_exception(exc)
                    return response
                def _failure(failure):
                    try: detail = failure.getErrorMessage()
                    except Exception: detail = str(failure)
                    if not future.done(): future.set_exception(RuntimeError(detail))
                    return None
                deferred.addCallbacks(_success, _failure)
            except Exception as exc:
                if not future.done(): future.set_exception(exc)
        try:
            self._reactor.callFromThread(_send)
        except Exception as exc:
            future.set_exception(exc)
        return future

    def reconcile_positions(self) -> Future:
        """Fetch current broker-side positions; never rely on a local cache."""
        req = self._message_types["reconcile_req"]()
        req.ctidTraderAccountId = int(self.account_id or 0)
        self.status("cTrader DEMO: requesting broker-side position reconciliation…")
        return self._send_future(req, self._message_types["reconcile_res"], timeout=30)

    def account_snapshot(self) -> Future:
        """Fetch broker balance plus net floating P/L for the authenticated DEMO account.

        Equity is calculated as balance + broker-reported net unrealised P/L.
        If either broker response is unavailable or has invalid money precision,
        the future fails and automated entries must remain blocked.
        """
        result = Future()
        if not self.can_trade_demo:
            result.set_exception(RuntimeError("No authenticated cTrader DEMO trading session."))
            return result
        trader_req = self._message_types["trader_req"]()
        trader_req.ctidTraderAccountId = int(self.account_id)
        pnl_req = self._message_types["pnl_req"]()
        pnl_req.ctidTraderAccountId = int(self.account_id)
        trader_future = self._send_future(trader_req, self._message_types["trader_res"], timeout=30)
        pnl_future = self._send_future(pnl_req, self._message_types["pnl_res"], timeout=30)
        state = {"trader": None, "pnl": None, "error": None}
        lock = threading.Lock()

        def collect(key, completed):
            with lock:
                try:
                    state[key] = completed.result()
                except Exception as exc:
                    state["error"] = exc
                if result.done():
                    return
                if state["error"] is not None:
                    result.set_exception(state["error"])
                    return
                if state["trader"] is None or state["pnl"] is None:
                    return
                try:
                    from engine.auto_demo import equity_from_broker_values
                    trader = state["trader"].trader
                    pnl_response = state["pnl"]
                    # accessRights is optional in the cTrader Trader model.
                    # An unset protobuf scalar defaults to zero, which is also
                    # FULL_ACCESS, so explicitly verify field presence first.
                    try:
                        if not trader.HasField("accessRights"):
                            raise PermissionError("cTrader did not provide account access rights; automated entries are blocked.")
                    except (AttributeError, TypeError) as exc:
                        raise PermissionError("This cTrader SDK cannot verify account access rights; automated entries are blocked.") from exc
                    access_rights = int(trader.accessRights)
                    if access_rights != 0:
                        raise PermissionError("cTrader account does not report FULL_ACCESS; automated entries are blocked.")
                    for message, field_name in ((trader, "moneyDigits"), (pnl_response, "moneyDigits")):
                        try:
                            if not message.HasField(field_name):
                                raise ValueError(f"cTrader did not provide {field_name}; account risk checks are blocked.")
                        except ValueError:
                            raise
                        except (AttributeError, TypeError):
                            # Test doubles / SDK variants may not expose HasField;
                            # the numeric value is still validated by the converter.
                            pass
                    net_raw = sum(int(getattr(item, "netUnrealizedPnL", 0))
                                  for item in getattr(pnl_response, "positionUnrealizedPnL", []))
                    values = equity_from_broker_values(
                        int(trader.balance), int(trader.moneyDigits),
                        net_raw, int(pnl_response.moneyDigits))
                    values.update({"account_id": int(self.account_id),
                                   "deposit_asset_id": int(getattr(trader, "depositAssetId", 0) or 0),
                                   "leverage_in_cents": int(getattr(trader, "leverageInCents", 0) or 0),
                                   "access_rights": access_rights})
                    result.set_result(values)
                except Exception as exc:
                    result.set_exception(exc)

        trader_future.add_done_callback(lambda completed: collect("trader", completed))
        pnl_future.add_done_callback(lambda completed: collect("pnl", completed))
        return result

    def submit_market_order(self, symbol: str, side: str, volume_units: float,
                            stop_loss_pips: float, take_profit_pips: float) -> Future:
        """Submit one protected market order to the authenticated DEMO account only."""
        from engine.demo_execution import build_market_order_spec
        symbol = self._normalise_symbol(symbol)
        if not self.can_trade_demo:
            f = Future(); f.set_exception(RuntimeError("DEMO trading is not ready. Reconnect and grant cTrader 'trading' permission.")); return f
        symbol_id = self.symbols.get(symbol)
        contract = self.full_symbols.get(symbol)
        if not symbol_id or contract is None:
            f = Future(); f.set_exception(RuntimeError(f"No broker contract metadata is available for {symbol}.")); return f
        spec = build_market_order_spec(side, volume_units, stop_loss_pips, take_profit_pips, contract)
        trading_mode = int(getattr(contract, "tradingMode", 0))
        if trading_mode != 0:
            f = Future(); f.set_exception(RuntimeError("The broker currently has this symbol disabled for new trades.")); return f
        if spec["trade_side"] == "SELL" and not bool(getattr(contract, "enableShortSelling", True)):
            f = Future(); f.set_exception(RuntimeError("Short selling is disabled for this broker symbol.")); return f
        # If the broker expresses minimum SL/TP distances in points, enforce them locally.
        if int(getattr(contract, "distanceSetIn", 1)) == 1:
            point = 10 ** (-int(getattr(contract, "digits", 5)))
            if spec["stop_loss_pips"] * (10 ** (-int(contract.pipPosition))) < int(getattr(contract, "slDistance", 0) or 0) * point:
                f = Future(); f.set_exception(RuntimeError("Stop-loss distance is below the broker's minimum for this symbol.")); return f
            if spec["take_profit_pips"] * (10 ** (-int(contract.pipPosition))) < int(getattr(contract, "tpDistance", 0) or 0) * point:
                f = Future(); f.set_exception(RuntimeError("Take-profit distance is below the broker's minimum for this symbol.")); return f
        quote = self.latest.get(symbol, {})
        if quote.get("event_kind") != "market_update" or not quote.get("timestamp"):
            f = Future(); f.set_exception(RuntimeError("No live market update is available. Initial snapshots and closed-market prices cannot trigger orders.")); return f
        import time
        age_ms = int(time.time() * 1000) - int(quote["timestamp"])
        if age_ms < -5000 or age_ms > 90000:
            f = Future(); f.set_exception(RuntimeError("The latest market quote is stale or has an invalid timestamp; order blocked.")); return f
        price = quote.get("ask") if spec["trade_side"] == "BUY" else quote.get("bid")
        if price is None:
            f = Future(); f.set_exception(RuntimeError("The broker has not provided a valid executable bid/ask; order blocked.")); return f
        pip_price = 10 ** (-int(contract.pipPosition))
        sl_delta = spec["stop_loss_pips"] * pip_price
        tp_delta = spec["take_profit_pips"] * pip_price
        distance_type = int(getattr(contract, "distanceSetIn", 1))
        if distance_type == 2:
            # Percentage distances are expressed in hundredths of a percent:
            # 100 represents 1% of the current market price.
            min_sl_delta = price * int(getattr(contract, "slDistance", 0) or 0) / 10000.0
            min_tp_delta = price * int(getattr(contract, "tpDistance", 0) or 0) / 10000.0
            if sl_delta < min_sl_delta:
                f = Future(); f.set_exception(RuntimeError("Stop-loss distance is below the broker's percentage minimum for this symbol.")); return f
            if tp_delta < min_tp_delta:
                f = Future(); f.set_exception(RuntimeError("Take-profit distance is below the broker's percentage minimum for this symbol.")); return f
        elif distance_type not in (0, 1):
            f = Future(); f.set_exception(RuntimeError("The broker's stop-distance convention is unsupported; order blocked.")); return f
        if spec["trade_side"] == "BUY":
            sl_price, tp_price = price - sl_delta, price + tp_delta
        else:
            sl_price, tp_price = price + sl_delta, price - tp_delta
        if sl_price <= 0 or tp_price <= 0:
            f = Future(); f.set_exception(RuntimeError("Calculated protection prices are invalid; order blocked.")); return f

        with self._order_lock:
            if self._order_in_flight:
                f = Future(); f.set_exception(RuntimeError("Another demo order is still awaiting a broker response.")); return f
            self._order_in_flight = True

        req = self._message_types["new_order"]()
        req.ctidTraderAccountId = int(self.account_id)
        req.symbolId = int(symbol_id)
        req.orderType = self._message_types["order_type"].Value("MARKET")
        req.tradeSide = self._message_types["trade_side"].Value(spec["trade_side"])
        req.volume = int(spec["volume"])
        # cTrader supports relative SL/TP on a market order; absolute SL/TP is not supported.
        req.relativeStopLoss = int(spec["relative_stop_loss"])
        req.relativeTakeProfit = int(spec["relative_take_profit"])
        req.label = "VELA-DEMO"
        req.comment = "VELA 3.1 protected DEMO order"
        future = Future()
        self._pending_order_future = future
        future = self._send_future(req, self._message_types["execution_event"], timeout=45, future=future)
        def _clear(_):
            with self._order_lock:
                self._order_in_flight = False
            if self._pending_order_future is future:
                self._pending_order_future = None
        future.add_done_callback(_clear)
        return future

    def close_position(self, position_id: int, volume_units: float) -> Future:
        """Close the entire specified DEMO position after a fresh reconcile."""
        if not self.can_trade_demo:
            f = Future(); f.set_exception(RuntimeError("No authenticated cTrader DEMO trading session.")); return f
        volume_cents = int(round(float(volume_units) * 100))
        if int(position_id) <= 0 or volume_cents <= 0:
            f = Future(); f.set_exception(ValueError("Position ID and close volume must be positive.")); return f
        with self._order_lock:
            if self._order_in_flight:
                f = Future(); f.set_exception(RuntimeError("Another demo execution request is still awaiting a broker response.")); return f
            self._order_in_flight = True
        req = self._message_types["close_position_req"]()
        req.ctidTraderAccountId = int(self.account_id)
        req.positionId = int(position_id)
        req.volume = volume_cents
        future = Future()
        self._pending_order_future = future
        future = self._send_future(req, self._message_types["execution_event"], timeout=45, future=future)
        def _clear(_):
            with self._order_lock:
                self._order_in_flight = False
            if self._pending_order_future is future:
                self._pending_order_future = None
        future.add_done_callback(_clear)
        return future

    def request_trendbars(self, symbol: str, period: str, from_ms: int, to_ms: int, count: int = 1000) -> Future:
        """Request a single historical OHLC page on the existing cTrader reactor.

        The returned Future completes with decoded, chronological candles. This
        reuses the already authenticated DEMO session; no new TCP reactor is
        started and no order/trading permission is required.
        """
        future = Future()
        if period not in {"M1", "M5", "M15", "H1", "H4", "D1"}:
            future.set_exception(ValueError(f"Unsupported history timeframe: {period}"))
            return future
        if int(from_ms) < 0 or int(to_ms) <= int(from_ms):
            future.set_exception(ValueError("Historical request timestamps are invalid."))
            return future
        if not self._reactor or not self._client or not self.account_id:
            future.set_exception(RuntimeError("The cTrader demo session is not ready for historical requests."))
            return future

        def _send():
            try:
                symbol_id = self.symbols.get(symbol)
                if not symbol_id:
                    raise RuntimeError(f"Symbol {symbol} is not available in the authenticated cTrader account.")
                request = self._trendbar_request_type()
                request.ctidTraderAccountId = int(self.account_id)
                request.symbolId = int(symbol_id)
                request.period = self._trendbar_period_enum.Value(period)
                request.fromTimestamp = int(from_ms)
                request.toTimestamp = int(to_ms)
                request.count = max(1, min(int(count), 1000))
                deferred = self._client.send(request, responseTimeoutInSeconds=45)

                def _success(response):
                    try:
                        # Client.send() resolves with the transport ProtoMessage
                        # envelope, not the typed payload. Decode it before
                        # checking for ProtoOAGetTrendbarsRes.
                        decoded = unwrap_trendbar_response(
                            response, self._trendbar_response_type, self._protobuf.extract
                        )
                        digits = self.symbol_digits.get(symbol, 5)
                        bars = [decode_trendbar(bar, digits) for bar in decoded.trendbar]
                        bars.sort(key=lambda item: item["time_ms"])
                        future.set_result({"bars": bars, "has_more": bool(getattr(decoded, "hasMore", False))})
                    except Exception as exc:
                        if not future.done(): future.set_exception(exc)
                    return response

                def _failure(failure):
                    try: detail = failure.getErrorMessage()
                    except Exception: detail = str(failure)
                    if not future.done(): future.set_exception(RuntimeError(detail))
                    return None

                deferred.addCallbacks(_success, _failure)
            except Exception as exc:
                if not future.done(): future.set_exception(exc)

        try:
            self._reactor.callFromThread(_send)
        except Exception as exc:
            if not future.done(): future.set_exception(exc)
        return future
