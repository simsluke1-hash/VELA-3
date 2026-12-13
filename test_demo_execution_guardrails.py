from pathlib import Path

ROOT=Path(__file__).parents[1]


def test_connector_is_fixed_to_demo_endpoint_and_rejects_live_accounts():
    source=(ROOT/"connectors"/"ctrader.py").read_text(encoding="utf-8")
    assert "EndPoints.PROTOBUF_DEMO_HOST" in source
    assert 'if bool(getattr(account, "isLive", True))' in source
    assert "self._is_demo_account = True" in source
    assert "PROTOBUF_LIVE_HOST" not in source


def test_oauth_requests_trading_permission():
    source=(ROOT/"app"/"main.py").read_text(encoding="utf-8")
    assert 'build_authorize_url(self.client_id, "trading")' in source


def test_market_orders_require_live_price_updates_and_protection():
    source=(ROOT/"connectors"/"ctrader.py").read_text(encoding="utf-8")
    assert 'quote.get("event_kind") != "market_update"' in source
    assert 'req.relativeStopLoss' in source and 'req.relativeTakeProfit' in source
    assert 'req.label = "VELA-DEMO"' in source


def test_new_order_and_close_share_a_single_execution_lock():
    source=(ROOT/"connectors"/"ctrader.py").read_text(encoding="utf-8")
    assert "with self._order_lock:" in source
    assert "Another demo execution request is still awaiting a broker response." in source

def test_auto_demo_requires_explicit_arm_and_has_a_user_stop_control():
    source=(ROOT/"app"/"main.py").read_text(encoding="utf-8")
    assert 'QMessageBox.question(' in source
    assert '"START AUTOMATED DEMO"' in source
    assert '"STOP ENGINE"' in source
    assert "Starting the engine authorises unattended entries on this DEMO account" in source


def test_daily_equity_stop_is_enforced_before_automated_entries():
    source=(ROOT/"app"/"main.py").read_text(encoding="utf-8")
    assert "DAILY EQUITY STOP" in source
    assert "daily_drawdown_pct(baseline,equity)" in source
    assert 'self._watch_broker_future("auto_account",self.ctrader_session.account_snapshot())' in source


def test_close_path_reconciles_broker_position_before_sending_close():
    source=(ROOT/"app"/"main.py").read_text(encoding="utf-8")
    assert 'self._watch_broker_future("pre_close_reconcile", self.ctrader_session.reconcile_positions())' in source
    assert 'current_position=next((p for p in getattr(response,"position",[])' in source


def test_auto_equity_guard_requires_explicit_full_access_field_presence():
    source=(ROOT/"connectors"/"ctrader.py").read_text(encoding="utf-8")
    assert 'trader.HasField("accessRights")' in source
    assert 'access_rights != 0' in source
    assert "did not provide account access rights" in source
