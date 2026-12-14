from __future__ import annotations
import sys, threading, json, zipfile, shutil, time, re
from datetime import datetime, timezone
from pathlib import Path
import keyring
from PySide6.QtCore import Qt, QTimer, QObject, Signal, QThread, QUrl, QSettings, QMargins
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QFrame, QFileDialog, QMessageBox, QDoubleSpinBox, QSpinBox,
    QComboBox, QPlainTextEdit, QFormLayout, QSlider, QLineEdit, QGridLayout,
    QScrollArea, QStackedWidget, QTableWidget, QTableWidgetItem, QHeaderView,
    QSizePolicy, QSpacerItem, QProgressBar
)
from PySide6.QtGui import QDesktopServices, QPainter, QColor, QPen, QFont, QBrush, QPixmap, QIcon
from PySide6.QtCharts import QChart, QChartView, QLineSeries, QValueAxis
from connectors.ctrader import OAuthCallbackServer, build_authorize_url, exchange_code, DemoApiSession
from data.store import Store, APP_DATA_DIR
from app.update import check_for_update, download_and_launch_update
from app.market_state import quote_age_label, market_feed_label
from engine.backtest import run_backtest
from engine.risk import RiskSettings, adaptive_risk_pct
from engine.auto_demo import analyse_closed_bars, atr_protection_pips, daily_drawdown_pct, TIMEFRAME_MS
from data.history_config import SUPPORTED_TIMEFRAMES
from app.dukascopy_worker import DukascopyHistoryWorker
from app.ollama_worker import OllamaWorker
from app.ai_trade_worker import AITradeDecisionWorker

APP_TITLE = "VELA"
APP_VERSION = "3.2.1"
WATCHLIST = ("XAUUSD", "EURUSD", "GBPUSD", "USDJPY")

DARK_STYLE = r"""
QMainWindow, QWidget { background:#080f1b; color:#e7eef8; font-family:'Segoe UI'; font-size:10pt; }
QLabel { background:transparent; border:0; }
QFrame#sidebar { background:#07111d; border-right:1px solid #1c3047; }
QFrame#topbar { background:#0b1726; border:1px solid #1b3048; border-radius:13px; }
QFrame#panel, QFrame#metric { background:#0e1b2b; border:1px solid #1e344b; border-radius:13px; }
QFrame#metric:hover, QFrame#panel:hover { border-color:#2a5276; }
QFrame#subpanel { background:#0c1928; border:1px solid #1b3047; border-radius:10px; }
QLabel#muted { color:#8fa4bd; }
QLabel#eyebrow, QLabel#metricCaption { color:#8da4bd; font-size:8pt; font-weight:800; letter-spacing:1px; }
QLabel#pageTitle { color:#f4f8ff; font-size:22pt; font-weight:750; }
QLabel#metricValue { color:#f5f8fd; font-size:18pt; font-weight:750; }
QLabel#sectionTitle { color:#e7f0fc; font-size:11pt; font-weight:750; }
QLabel#accent { color:#37d7bb; font-weight:750; }
QLabel#positive { color:#35d49a; font-weight:750; }
QLabel#warning { color:#f1bd68; font-weight:750; }
QLabel#negative { color:#ff6875; font-weight:750; }
QLabel#statusText { color:#d9e7f7; font-size:12pt; font-weight:700; }
QPushButton { background:#14283e; border:1px solid #2b4662; border-radius:8px; padding:9px 13px; color:#eaf3ff; font-weight:650; }
QPushButton:hover { background:#1b3653; border-color:#2d91c5; }
QPushButton:disabled { color:#667b91; background:#101c2a; border-color:#1d2d40; }
QPushButton#primary { background:#087f78; border:1px solid #19b8a6; color:white; }
QPushButton#primary:hover { background:#09988e; }
QPushButton#danger { background:#632b39; border:1px solid #a84657; color:#fff; }
QPushButton#nav { text-align:left; padding:11px 12px; background:transparent; border:1px solid transparent; color:#9db0c6; font-size:9pt; }
QPushButton#nav:hover { background:#11253a; color:#f3f8ff; }
QPushButton#nav[active="true"] { background:#103b3c; border:1px solid #176b65; color:#f1fffc; }
QLineEdit, QComboBox, QDoubleSpinBox, QSpinBox { background:#0b1726; border:1px solid #29425e; border-radius:7px; padding:8px 10px; color:#edf5ff; selection-background-color:#087db5; }
QComboBox QAbstractItemView { background:#102033; color:#edf5ff; selection-background-color:#145783; }
QSlider::groove:horizontal { height:7px; background:#243a51; border-radius:3px; }
QSlider::handle:horizontal { background:#18b7f2; width:17px; margin:-5px 0; border-radius:8px; }
QPlainTextEdit { background:#091522; border:1px solid #20364f; border-radius:8px; padding:9px; color:#c8d7e8; }
QTableWidget { background:#0c1928; alternate-background-color:#102033; gridline-color:#1d3148; border:1px solid #20364f; border-radius:9px; selection-background-color:#164d73; outline:0; }
QTableWidget::item { padding:8px 7px; border-bottom:1px solid #172a40; }
QHeaderView::section { background:#14263a; color:#92a9c3; padding:11px 9px; border:0; font-size:8pt; font-weight:800; letter-spacing:.6px; }
QScrollArea { border:0; background:transparent; }
QScrollBar:vertical { background:#0a1624; width:10px; margin:2px; }
QScrollBar::handle:vertical { background:#29435e; min-height:30px; border-radius:4px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height:0; }
"""


class BrokerActionBridge(QObject):
    completed = Signal(str, object)
    failed = Signal(str, str)

class BrokerConnectWorker(QObject):
    status = Signal(str); authorize = Signal(str); finished = Signal(); quote = Signal(dict); session_ready = Signal(object)
    def __init__(self, client_id, client_secret):
        super().__init__(); self.client_id=client_id; self.client_secret=client_secret
    def run(self):
        try:
            callback=OAuthCallbackServer(); callback.start()
            self.authorize.emit(build_authorize_url(self.client_id, "trading"))
            self.status.emit("Waiting for cTrader permission in your browser…")
            code=callback.wait(180)
            self.status.emit("Permission received; exchanging authorisation code…")
            token=exchange_code(self.client_id,self.client_secret,code)
            keyring.set_password("MT5AutoTrader","ctrader_access_token",token["accessToken"])
            if token.get("refreshToken"):
                keyring.set_password("MT5AutoTrader","ctrader_refresh_token",token["refreshToken"])
            self.status.emit("Token stored securely. Connecting to cTrader demo…")
            self.session=DemoApiSession(self.client_id,self.client_secret,token["accessToken"],self.status.emit,self.quote.emit)
            self.session_ready.emit(self.session)
            self.session.start()
        except Exception as exc: self.status.emit("CONNECTION FAILED: " + str(exc))
        self.finished.emit()

def resource_path(relative: str) -> Path:
    """Resolve bundled assets in source and PyInstaller builds."""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[1]))
    return base / relative


class MetricCard(QFrame):
    def __init__(self, caption, value="—", hint=""):
        super().__init__(); self.setObjectName("metric")
        lay=QVBoxLayout(self); lay.setContentsMargins(15,13,15,13); lay.setSpacing(5)
        self.caption=QLabel(caption.upper()); self.caption.setObjectName("metricCaption")
        self.value=QLabel(value); self.value.setObjectName("metricValue")
        self.hint=QLabel(hint); self.hint.setObjectName("muted"); self.hint.setWordWrap(True)
        lay.addWidget(self.caption); lay.addWidget(self.value); lay.addWidget(self.hint)
    def set_value(self, value): self.value.setText(value)
    def set_hint(self, hint): self.hint.setText(hint)

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"{APP_TITLE} — Autonomous Market Systems")
        icon_path=resource_path("assets/vela.ico")
        if icon_path.exists(): self.setWindowIcon(QIcon(str(icon_path)))
        self.resize(1540, 960); self.setMinimumSize(1180, 760)
        self.store=Store(); self.settings=QSettings("MT5AutoTrader","MT5AutoTrader")
        self.broker_worker=None; self.broker_thread=None; self.ctrader_session=None
        self.price_points={sym:[] for sym in WATCHLIST}; self.price_baseline={}; self.session_baseline={}
        self.last_quote_persist={}; self.last_quote_log={}; self.last_quote_received={}; self.last_market_update_received={}; self.latest_quote_stamp={}
        self.quote_meta={}; self.account_id=None
        self.chart_symbol="XAUUSD"; self.connected=False; self.account_id=None; self.nav_buttons=[]
        self.ctrader_session=None; self.history_worker=None; self.ollama_worker=None
        self.ollama_connected=False; self.ollama_models=[]; self.ollama_version="Not detected"
        self.current_demo_positions=[]; self.demo_execution_busy=False; self.execution_bridge=BrokerActionBridge(); self.execution_bridge.completed.connect(self.on_demo_action_completed); self.execution_bridge.failed.connect(self.on_demo_action_failed)
        self.auto_demo_enabled=False; self.auto_demo_scan_busy=False; self.auto_demo_last_candle_ms=None; self.auto_demo_retry_after=0.0; self.auto_demo_equity=None; self.ai_trade_worker=None; self.ai_pending_analysis=None
        self.setStyleSheet(DARK_STYLE)
        self._build_shell()
        self._build_pages()
        self.log("INFO","SYSTEM",f"Version {APP_VERSION} started. cTrader DEMO execution only; manual and user-armed automated strategy execution are available. Live-account routing is not present.")
        self.log_timer=QTimer(self); self.log_timer.timeout.connect(self.refresh_log); self.log_timer.start(2500)
        self.chart_refresh_timer=QTimer(self); self.chart_refresh_timer.setSingleShot(True); self.chart_refresh_timer.setInterval(300); self.chart_refresh_timer.timeout.connect(self.refresh_price_chart)
        self.freshness_timer=QTimer(self); self.freshness_timer.timeout.connect(self.refresh_feed_state); self.freshness_timer.start(5000)
        self.auto_demo_timer=QTimer(self); self.auto_demo_timer.setInterval(15000); self.auto_demo_timer.timeout.connect(self.scan_auto_demo)
        self.restore_quotes()

    def panel(self, name="panel"):
        f=QFrame(); f.setObjectName(name); return f

    def _build_shell(self):
        root=QWidget(); self.setCentralWidget(root); row=QHBoxLayout(root); row.setContentsMargins(0,0,0,0); row.setSpacing(0)
        self.sidebar=self.panel("sidebar"); self.sidebar.setFixedWidth(238)
        sl=QVBoxLayout(self.sidebar); sl.setContentsMargins(15,20,15,16); sl.setSpacing(6)
        brand=QHBoxLayout(); logo=QLabel(); logo_path=resource_path("assets/vela.png")
        if logo_path.exists(): logo.setPixmap(QPixmap(str(logo_path)).scaled(43,43,Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation))
        else: logo.setText("↗"); logo.setObjectName("accent"); logo.setStyleSheet("font-size:31pt;font-weight:900")
        brandname=QLabel("VELA"); brandname.setStyleSheet("font-size:19pt;font-weight:900;letter-spacing:2px;color:#f3f8ff")
        brandcopy=QVBoxLayout(); brandcopy.setSpacing(0); brandcopy.addWidget(brandname)
        tagline=QLabel("AUTONOMOUS MARKET SYSTEMS"); tagline.setStyleSheet("font-size:6.5pt;font-weight:750;letter-spacing:.55px;color:#d5b56f")
        brandcopy.addWidget(tagline); brand.addWidget(logo); brand.addLayout(brandcopy); brand.addStretch(); sl.addLayout(brand)
        ver=QLabel(f"RESEARCH TERMINAL  •  v{APP_VERSION}"); ver.setObjectName("muted"); ver.setStyleSheet("font-size:8pt;letter-spacing:.6px"); sl.addWidget(ver)
        sl.addSpacing(14)
        self.stack=QStackedWidget()
        nav_items=[("⌂","Command Centre"),("◉","AI Trading Desk"),("⌁","Market Intelligence"),("▤","Portfolio"),("◈","Risk Management"),("✧","AI Intelligence"),("✧","AI Laboratory"),("▦","Data Centre"),("⇄","Connectivity"),("▧","Strategy Lab"),("◷","Activity Log")]
        for idx,(icon,label) in enumerate(nav_items):
            b=QPushButton(f"{icon}    {label}"); b.setObjectName("nav"); b.setMinimumHeight(41); b.setProperty("active",idx==0); b.clicked.connect(lambda checked=False,i=idx:self.navigate(i))
            self.nav_buttons.append(b); sl.addWidget(b)
        sl.addStretch()
        storage=self.panel("subpanel"); storage_l=QVBoxLayout(storage); storage_l.setContentsMargins(12,10,12,10); storage_l.setSpacing(3)
        storage_title=QLabel("LOCAL DATA"); storage_title.setObjectName("eyebrow")
        storage_text=QLabel("Journal, quotes and backups\nstored on this PC"); storage_text.setObjectName("muted"); storage_text.setWordWrap(True)
        storage_l.addWidget(storage_title); storage_l.addWidget(storage_text); sl.addWidget(storage)
        foot=QLabel("DEMO ONLY  •  LIVE ROUTING DISABLED"); foot.setObjectName("muted"); foot.setStyleSheet("font-size:8pt;letter-spacing:.5px;padding:8px 2px")
        sl.addWidget(foot); row.addWidget(self.sidebar)

        content=QWidget(); cl=QVBoxLayout(content); cl.setContentsMargins(21,17,21,15); cl.setSpacing(13)
        top=self.panel("topbar"); th=QHBoxLayout(top); th.setContentsMargins(19,13,19,13); th.setSpacing(9)
        titles=QVBoxLayout(); titles.setSpacing(2); self.page_title=QLabel("Command Centre"); self.page_title.setObjectName("pageTitle")
        self.page_subtitle=QLabel("Market overview, connection health and risk controls."); self.page_subtitle.setObjectName("muted")
        titles.addWidget(self.page_title); titles.addWidget(self.page_subtitle); th.addLayout(titles); th.addStretch()
        self.connection_badge=QLabel("●  NOT CONNECTED"); self.connection_badge.setObjectName("warning"); self.connection_badge.setStyleSheet("padding:9px 12px;border:1px solid #6d5732;border-radius:8px;background:#241e17")
        th.addWidget(self.connection_badge)
        self.update_btn=QPushButton("Check updates"); self.update_btn.clicked.connect(self.check_updates); th.addWidget(self.update_btn)
        self.data_btn=QPushButton("Data folder"); self.data_btn.clicked.connect(self.open_data_folder); th.addWidget(self.data_btn)
        self.backup_btn=QPushButton("Back up"); self.backup_btn.clicked.connect(self.backup_data); th.addWidget(self.backup_btn)
        cl.addWidget(top); cl.addWidget(self.stack,1)
        self.footer=self.panel("topbar"); fl=QHBoxLayout(self.footer); fl.setContentsMargins(14,8,14,8); fl.setSpacing(10)
        self.footer_dot=QLabel("●"); self.footer_dot.setObjectName("warning")
        self.footer_status=QLabel("Waiting for cTrader demo connection"); self.footer_status.setObjectName("muted")
        self.footer_mode=QLabel("DEMO LOCKED"); self.footer_mode.setObjectName("warning")
        fl.addWidget(self.footer_dot); fl.addWidget(self.footer_status); fl.addStretch(); fl.addWidget(self.footer_mode)
        cl.addWidget(self.footer); row.addWidget(content,1)

    def navigate(self,index):
        self.stack.setCurrentIndex(index)
        for i,b in enumerate(self.nav_buttons):
            b.setProperty("active",i==index); b.style().unpolish(b); b.style().polish(b)
        titles=[("Command Centre","Account overview, live feed health and current system status."),
                ("AI Trading Desk","Existing cTrader DEMO execution and AI decision workflow."),
                ("Market Intelligence","Time-stamped quotes, market conditions and saved price history."),
                ("Portfolio","Portfolio analytics and consolidated exposure are planned for VELA 4.0."),
                ("Risk Management","Current risk settings and account protection controls."),
                ("AI Intelligence","Connect local Ollama, select and download models, test inference and run advisory risk reviews."),
                ("AI Laboratory","Model training, validation and capability diagnostics are planned for VELA 4.0."),
                ("Data Centre","Download, resume and inspect local OHLC history."),
                ("Connectivity","Secure cTrader DEMO connection and trading permission."),
                ("Strategy Lab","Research backtests on imported historical OHLC data."),
                ("Activity Log","Application events, broker messages and diagnostics.")]
        self.page_title.setText(titles[index][0]); self.page_subtitle.setText(titles[index][1])

    def _build_pages(self):
        self.dashboard_page=self.dashboard_tab(); self.demo_trading_page=self.demo_trading_tab()
        self.markets_page=self.markets_tab(); self.portfolio_page=self.planned_tab("PORTFOLIO ANALYTICS","Consolidated positions, exposure by instrument, realised and unrealised P/L, allocation and trade history.")
        self.settings_page=self.settings_tab(); self.ollama_page=self.ollama_tab()
        self.ai_lab_page=self.planned_tab("AI RESEARCH & MODEL LAB","Historical feature engineering, model training, walk-forward validation, model comparison and capability audits.")
        self.data_centre_page=self.data_centre_tab(); self.broker_page=self.broker_tab()
        self.backtest_page=self.backtest_tab(); self.journal_page=self.journal_tab()
        for page in (self.dashboard_page,self.demo_trading_page,self.markets_page,self.portfolio_page,self.settings_page,
                     self.ollama_page,self.ai_lab_page,self.data_centre_page,self.broker_page,self.backtest_page,self.journal_page):
            self.stack.addWidget(page)

    def planned_tab(self, heading, description):
        w=QWidget(); layout=QVBoxLayout(w); layout.setContentsMargins(2,2,8,12); layout.setSpacing(14)
        panel,pl=self._section(heading,description)
        status=QLabel("DESIGN PREVIEW  •  NOT FUNCTIONAL IN THIS 3.2.1 UI REVISION")
        status.setObjectName("warning"); status.setStyleSheet("font-size:10pt;font-weight:800;letter-spacing:.5px")
        pl.addWidget(status)
        note=QLabel("This page is included to establish the VELA 4.0 navigation and layout. It does not calculate, store, simulate or display fabricated trading results. Existing VELA 3.2.1 trading and data functions remain on their original pages.")
        note.setWordWrap(True); note.setObjectName("muted"); pl.addWidget(note)
        layout.addWidget(panel)
        layout.addStretch()
        return self._scroll_page(w)

    def planned_tab(self, heading, description):
        w=QWidget(); layout=QVBoxLayout(w); layout.setContentsMargins(2,2,8,12); layout.setSpacing(14)
        panel,pl=self._section(heading,description)
        status=QLabel("DESIGN PREVIEW  •  NOT FUNCTIONAL IN THIS 3.2.1 UI REVISION")
        status.setObjectName("warning"); status.setStyleSheet("font-size:10pt;font-weight:800;letter-spacing:.5px")
        pl.addWidget(status)
        note=QLabel("This page is included to establish the VELA 4.0 navigation and layout. It does not calculate, store, simulate or display fabricated trading results. Existing VELA 3.2.1 trading and data functions remain on their original pages.")
        note.setWordWrap(True); note.setObjectName("muted"); pl.addWidget(note)
        layout.addWidget(panel)
        layout.addStretch()
        return self._scroll_page(w)

    def _scroll_page(self, content):
        shell=QWidget(); outer=QVBoxLayout(shell); outer.setContentsMargins(0,0,0,0)
        scroll=QScrollArea(); scroll.setWidgetResizable(True); scroll.setFrameShape(QFrame.Shape.NoFrame); scroll.setWidget(content); outer.addWidget(scroll)
        return shell

    def _section(self,title,sub=None):
        p=self.panel(); lay=QVBoxLayout(p); lay.setContentsMargins(17,15,17,15); lay.setSpacing(9)
        h=QLabel(title); h.setObjectName("sectionTitle"); lay.addWidget(h)
        if sub:
            s=QLabel(sub); s.setObjectName("muted"); s.setWordWrap(True); lay.addWidget(s)
        return p,lay

    def dashboard_tab(self):
        w=QWidget(); l=QVBoxLayout(w); l.setContentsMargins(2,2,8,12); l.setSpacing(13)
        metrics=QGridLayout(); metrics.setHorizontalSpacing(11); metrics.setVerticalSpacing(11)
        self.metric_connection=MetricCard("Broker / account","DEMO OFFLINE","cTrader demo authentication")
        self.metric_watch=MetricCard("Markets monitored","04","XAUUSD · EURUSD · GBPUSD · USDJPY")
        self.metric_quotes=MetricCard("Last quote","—","Last price timestamp, not receipt time")
        self.metric_mode=MetricCard("Execution mode","DEMO LOCKED","Manual orders available after DEMO trading authorisation")
        for i,m in enumerate((self.metric_connection,self.metric_watch,self.metric_quotes,self.metric_mode)):
            m.setMinimumHeight(105); metrics.addWidget(m,0,i)
        for i in range(4): metrics.setColumnStretch(i,1)
        l.addLayout(metrics)

        main_row=QHBoxLayout(); main_row.setSpacing(13)
        chart,cl=self._section("MARKET PRICE CHART","Sampled bid/ask mid-price history from cTrader. This is a quote trace, not an OHLC candlestick chart.")
        chart_head=QHBoxLayout(); chart_head.addWidget(QLabel("INSTRUMENT"))
        self.chart_selector=QComboBox(); self.chart_selector.addItems(WATCHLIST); self.chart_selector.currentTextChanged.connect(self.change_chart_symbol); chart_head.addWidget(self.chart_selector)
        chart_head.addSpacing(8); chart_head.addWidget(QLabel("RANGE"))
        self.chart_range=QComboBox(); self.chart_range.addItems(["Last 100 samples","Last 300 samples","All saved samples"]); self.chart_range.setCurrentIndex(1); self.chart_range.currentIndexChanged.connect(self.refresh_price_chart); chart_head.addWidget(self.chart_range)
        chart_head.addStretch(); self.pips_label=QLabel("CHANGE ACROSS SAMPLES  —"); self.pips_label.setObjectName("accent"); chart_head.addWidget(self.pips_label); cl.addLayout(chart_head)
        self.chart_status=QLabel("Awaiting saved or current market quotes"); self.chart_status.setObjectName("muted"); cl.addWidget(self.chart_status)
        self.price_series=QLineSeries(); self.price_series.setName("Mid price"); self.price_series.setPen(QPen(QColor("#16b8f2"),2.7))
        self.price_chart=QChart(); self.price_chart.addSeries(self.price_series); self.price_chart.legend().hide()
        self.price_chart.setBackgroundBrush(QBrush(QColor("#0b1726"))); self.price_chart.setPlotAreaBackgroundBrush(QBrush(QColor("#0b1726"))); self.price_chart.setPlotAreaBackgroundVisible(True); self.price_chart.setBackgroundRoundness(9); self.price_chart.setMargins(QMargins(10,8,12,8)); self.price_chart.setAnimationOptions(QChart.AnimationOption.NoAnimation); self.price_chart.setTitleBrush(QBrush(QColor("#dce9f8"))); self.price_chart.setTitleFont(QFont("Segoe UI",10,QFont.Weight.DemiBold))
        self.axis_x=QValueAxis(); self.axis_x.setTitleText("Saved quote samples"); self.axis_x.setLabelFormat("%d"); self.axis_x.setLabelsColor(QColor("#8fa4bd")); self.axis_x.setGridLineColor(QColor("#20364f")); self.axis_x.setLinePenColor(QColor("#344b63"))
        self.axis_y=QValueAxis(); self.axis_y.setTitleText("Mid price"); self.axis_y.setLabelFormat("%.2f"); self.axis_y.setLabelsColor(QColor("#8fa4bd")); self.axis_y.setGridLineColor(QColor("#20364f")); self.axis_y.setLinePenColor(QColor("#344b63"))
        self.price_chart.addAxis(self.axis_x,Qt.AlignmentFlag.AlignBottom); self.price_chart.addAxis(self.axis_y,Qt.AlignmentFlag.AlignLeft); self.price_series.attachAxis(self.axis_x); self.price_series.attachAxis(self.axis_y)
        self.chart_view=QChartView(self.price_chart); self.chart_view.setMinimumHeight(315); self.chart_view.setRenderHint(QPainter.RenderHint.Antialiasing); self.chart_view.setFrameShape(QFrame.Shape.NoFrame); self.chart_view.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Expanding); cl.addWidget(self.chart_view)
        chart.setMinimumWidth(600); chart.setMinimumHeight(410); main_row.addWidget(chart,7)

        side=QVBoxLayout(); side.setSpacing(13)
        account,al=self._section("BROKER / ACCOUNT","Account identity and broker connectivity. Trading permissions are confirmed separately from the market-data feed.")
        self.account_id_label=QLabel("Account ID  —"); self.account_id_label.setObjectName("statusText")
        self.account_type_label=QLabel("cTrader DEMO account"); self.account_type_label.setObjectName("positive")
        self.account_data_note=QLabel("Balance, equity, margin and open positions are not loaded. No figures are estimated or fabricated."); self.account_data_note.setObjectName("muted"); self.account_data_note.setWordWrap(True)
        al.addWidget(self.account_id_label); al.addWidget(self.account_type_label); al.addWidget(self.account_data_note); side.addWidget(account,1)

        health,hl=self._section("SYSTEM HEALTH","Broker authentication, quote stream and trading permission are tracked separately.")
        self.engine_status=QLabel("Waiting for cTrader demo connection"); self.engine_status.setObjectName("statusText"); hl.addWidget(self.engine_status)
        self.feed_status=QLabel("Saved prices remain visible with their original timestamps. Initial snapshots are not marked live."); self.feed_status.setObjectName("muted"); self.feed_status.setWordWrap(True); hl.addWidget(self.feed_status)
        self.market_state=QLabel("WAITING FOR MARKET DATA"); self.market_state.setObjectName("warning"); hl.addWidget(self.market_state)
        self.health_broker=QLabel("●  cTrader connection     Not connected"); self.health_broker.setObjectName("warning")
        self.health_feed=QLabel("●  Market data             Waiting"); self.health_feed.setObjectName("warning")
        self.health_storage=QLabel("●  Local storage             Available"); self.health_storage.setObjectName("positive")
        self.health_execution=QLabel("●  Order execution          DEMO only · awaiting trading authorisation"); self.health_execution.setObjectName("warning")
        for item in (self.health_broker,self.health_feed,self.health_storage,self.health_execution): hl.addWidget(item)
        side.addWidget(health,1)
        main_row.addLayout(side,3); l.addLayout(main_row,3)

        lower=QHBoxLayout(); lower.setSpacing(13)
        watch,wl=self._section("MARKET WATCH","Bid, ask, spread and quote age. Initial cTrader snapshots are not counted as live ticks.")
        self.quote_table=self._make_quote_table(); wl.addWidget(self.quote_table); lower.addWidget(watch,7)
        ops,ol=self._section("TRADING & PERFORMANCE","Broker-reconciled DEMO positions and actual account P/L are displayed when the DEMO trading session is authorised.")
        self.positions_note=QLabel("OPEN POSITIONS\nNot yet queried\n\nConnect cTrader DEMO to reconcile positions from the broker.")
        self.positions_note.setObjectName("muted"); self.positions_note.setWordWrap(True); self.positions_note.setStyleSheet("padding:13px;background:#0b1726;border:1px solid #1c3047;border-radius:9px")
        ol.addWidget(self.positions_note)
        self.performance_note=QLabel("PERFORMANCE METRICS\nNot available\n\nWin rate, profit factor and P/L will only appear after actual trade history is retrieved and reconciled.")
        self.performance_note.setObjectName("muted"); self.performance_note.setWordWrap(True); self.performance_note.setStyleSheet("padding:13px;background:#0b1726;border:1px solid #1c3047;border-radius:9px")
        ol.addWidget(self.performance_note); lower.addWidget(ops,3); l.addLayout(lower,2)
        return self._scroll_page(w)

    def _make_quote_table(self):
        table=QTableWidget(4,7); table.setHorizontalHeaderLabels(["INSTRUMENT","BID","ASK","SPREAD","MID","QUOTE AGE","SOURCE"])
        table.verticalHeader().setVisible(False); table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers); table.setSelectionMode(QTableWidget.SelectionMode.NoSelection); table.setAlternatingRowColors(True); table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch); table.setMinimumHeight(190); table.setFixedHeight(205)
        self.quote_cells={}
        for row,sym in enumerate(WATCHLIST):
            vals=[sym,"—","—","—","—","No quote","—"]
            for col,val in enumerate(vals):
                item=QTableWidgetItem(val)
                item.setTextAlignment((Qt.AlignmentFlag.AlignLeft if col in (0,6) else Qt.AlignmentFlag.AlignRight)|Qt.AlignmentFlag.AlignVCenter)
                table.setItem(row,col,item)
            self.quote_cells[sym]=[table.item(row,c) for c in range(1,7)]
        return table

    def markets_tab(self):
        w=QWidget(); l=QVBoxLayout(w); l.setContentsMargins(2,2,8,12); l.setSpacing(13)
        p,pl=self._section("MARKET WATCH","The first cTrader spot event after subscribing is a snapshot and may contain the closing price when the market is closed. Subsequent events are treated as price updates.")
        self.market_table=QTableWidget(4,7); self.market_table.setHorizontalHeaderLabels(["INSTRUMENT","BID","ASK","SPREAD","MID","QUOTE AGE","SOURCE"])
        self.market_table.verticalHeader().setVisible(False); self.market_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers); self.market_table.setSelectionMode(QTableWidget.SelectionMode.NoSelection); self.market_table.setAlternatingRowColors(True); self.market_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch); self.market_table.setFixedHeight(230)
        self.market_cells={}
        for row,sym in enumerate(WATCHLIST):
            for col,val in enumerate([sym,"—","—","—","—","No quote","—"]): self.market_table.setItem(row,col,QTableWidgetItem(val))
            self.market_cells[sym]=[self.market_table.item(row,c) for c in range(1,7)]
        pl.addWidget(self.market_table); l.addWidget(p)
        detail,dl=self._section("DATA INTEGRITY","All stored quotes retain their original cTrader timestamp. When the market is closed the app keeps the last prices visible, marks them as snapshots and does not animate them as live data.")
        self.markets_detail=QLabel("Last-known prices are retained locally in the quote database."); self.markets_detail.setObjectName("muted"); self.markets_detail.setWordWrap(True); dl.addWidget(self.markets_detail); l.addWidget(detail); l.addStretch()
        return self._scroll_page(w)

    def restore_quotes(self):
        try:
            for sym in WATCHLIST:
                rows=self.store.recent_quotes(sym,limit=600)
                self.price_points[sym]=[float(row[1]) for row in rows if row[1] is not None]
                latest=self.store.latest_quote(sym)
                if latest:
                    stamp,bid,ask=latest; self.latest_quote_stamp[sym]=stamp
                    self.quote_meta[sym]={"stamp":stamp,"event_kind":"saved","source":"LOCAL SAVE"}
                    self._set_quote_values(sym,bid,ask,stamp,"LOCAL SAVE")
            self.refresh_price_chart(); self.refresh_feed_state()
        except Exception as exc: self.log("WARNING","DATA",f"Could not restore quote history: {exc}")

    def _set_quote_values(self,symbol,bid,ask,stamp,source):
        fmt=lambda x: "—" if x is None else (f"{x:.2f}" if symbol=="XAUUSD" else (f"{x:.3f}" if symbol=="USDJPY" else f"{x:.5f}"))
        spread=(ask-bid) if bid is not None and ask is not None else None
        mid=(ask+bid)/2 if bid is not None and ask is not None else (bid if bid is not None else ask)
        age=self._quote_age(stamp) if stamp else "Unknown"
        values=[fmt(bid),fmt(ask),fmt(spread),fmt(mid),age,source]
        if hasattr(self,"quote_cells") and symbol in self.quote_cells:
            for item,val in zip(self.quote_cells[symbol],values): item.setText(val)
        if hasattr(self,"market_cells") and symbol in self.market_cells:
            for item,val in zip(self.market_cells[symbol],values): item.setText(val)

    @staticmethod
    def _quote_age(stamp):
        try: return quote_age_label(stamp)
        except Exception: return "Unknown"

    def refresh_feed_state(self):
        now_mono=time.monotonic(); now_utc=datetime.now(timezone.utc)
        live=[]
        for symbol, received in self.last_market_update_received.items():
            if not self.connected or now_mono-received >= 90:
                continue
            meta=self.quote_meta.get(symbol,{})
            if not meta.get("timestamp_verified"):
                continue
            try:
                source_dt=datetime.fromisoformat(meta["stamp"].replace("Z","+00:00"))
                if source_dt.tzinfo is None: source_dt=source_dt.replace(tzinfo=timezone.utc)
                source_age=max(0.0,(now_utc-source_dt.astimezone(timezone.utc)).total_seconds())
                if source_age < 90: live.append(symbol)
            except (KeyError,TypeError,ValueError):
                continue
        saved=[symbol for symbol in WATCHLIST if symbol in self.latest_quote_stamp]
        label=market_feed_label(bool(live),bool(saved),now_utc,connected=self.connected)
        self.market_state.setText(label) if hasattr(self,"market_state") else None
        if hasattr(self,"market_state"):
            self.market_state.setObjectName("positive" if live else "warning")
            self.market_state.style().unpolish(self.market_state); self.market_state.style().polish(self.market_state)
        if live:
            text="Live price updates received for: "+", ".join(sorted(live))+". Prices are time-stamped at source."
            color="positive"; feed_short="Live price updates"
        elif self.connected and saved and (now_utc.weekday()==5 or (now_utc.weekday()==6 and now_utc.hour<22) or (now_utc.weekday()==4 and now_utc.hour>=22)):
            text="cTrader delivered the initial spot snapshots. Markets are closed for the weekend; these are last-session prices, not live ticks."
            color="warning"; feed_short="Market closed · last session prices"
        elif self.connected and saved:
            text="Initial spot snapshots loaded. Waiting for a subsequent server-side price update before labelling any quote live."
            color="warning"; feed_short="Connected · awaiting next price update"
        elif saved:
            newest=max(self.latest_quote_stamp.values())
            text=f"Disconnected or idle. Showing last-known prices; latest stored timestamp: {newest.replace('T',' ')[:19]} UTC."
            color="warning"; feed_short="Last-known prices"
        else:
            text="No market quotes have been received or saved yet."
            color="warning"; feed_short="Waiting for first quote"
        if hasattr(self,"feed_status"):
            self.feed_status.setText(text); self.feed_status.setObjectName("muted"); self.feed_status.style().unpolish(self.feed_status); self.feed_status.style().polish(self.feed_status)
        if hasattr(self,"market_state"):
            self.market_state.setText(label)
        if saved:
            newest=max(self.latest_quote_stamp.values())
            if live:
                update_stamps=[self.latest_quote_stamp.get(x) for x in live if self.latest_quote_stamp.get(x)]
                stamp=max(update_stamps) if update_stamps else newest
                self.metric_quotes.set_value(stamp[11:19]+" UTC" if len(stamp)>=19 else self._quote_age(stamp))
                self.metric_quotes.set_hint("Most recent source timestamp for a price update")
            else:
                self.metric_quotes.set_value(self._quote_age(newest))
                self.metric_quotes.set_hint("Age of the most recent known quote")
        else:
            self.metric_quotes.set_value("—"); self.metric_quotes.set_hint("No quote received yet")
        if hasattr(self,"health_broker"):
            self.health_broker.setText("●  cTrader connection     "+("Authenticated" if self.connected else "Disconnected"))
            self.health_broker.setObjectName("positive" if self.connected else "warning")
            self.health_feed.setText("●  Market data             "+feed_short)
            self.health_feed.setObjectName("positive" if live else "warning")
            demo_ready = bool(self.ctrader_session and self.ctrader_session.can_trade_demo)
            self.health_execution.setText("●  Order execution          DEMO only · authorised" if demo_ready else "●  Order execution          DEMO only · locked")
            self.health_execution.setObjectName("positive" if demo_ready else "warning")
            for lab in (self.health_broker,self.health_feed,self.health_execution):
                lab.style().unpolish(lab); lab.style().polish(lab)
        for symbol, meta in self.quote_meta.items():
            age = self._quote_age(meta.get("stamp"))
            for mapping in (getattr(self,"quote_cells",{}), getattr(self,"market_cells",{})):
                cells = mapping.get(symbol)
                if cells and len(cells) >= 5:
                    cells[4].setText(age)
        if hasattr(self,"footer_status"):
            self.footer_status.setText(("cTrader demo authenticated" if self.connected else "Not connected")+"  •  "+feed_short)
            demo_ready = bool(self.ctrader_session and self.ctrader_session.can_trade_demo)
            self.footer_mode.setText("DEMO EXECUTION" if demo_ready else "DEMO LOCKED")
            self.metric_mode.set_value("DEMO READY" if demo_ready else "DEMO LOCKED")
            self.metric_mode.set_hint("Manually confirmed orders · live routing disabled" if demo_ready else "Trading authorisation / symbol contracts not ready")
            self.update_demo_execution_ui()
            self.footer_dot.setObjectName("positive" if live else ("warning" if self.connected else "negative"))
            self.footer_dot.style().unpolish(self.footer_dot); self.footer_dot.style().polish(self.footer_dot)

    def broker_tab(self):
        w=QWidget(); l=QVBoxLayout(w); l.setContentsMargins(2,2,8,12); l.setSpacing(13)
        p,pl=self._section("cTRADER OPEN API — DEMO ONLY","VELA requests cTrader's trading permission, but this build connects only to the cTrader DEMO gateway and rejects live accounts.")
        form=QFormLayout(); self.client_id=QLineEdit(); self.client_id.setPlaceholderText("cTrader Open API Client ID")
        self.client_secret=QLineEdit(); self.client_secret.setEchoMode(QLineEdit.EchoMode.Password); self.client_secret.setPlaceholderText("cTrader Open API Client Secret")
        try:
            saved_id=keyring.get_password("MT5AutoTrader","ctrader_client_id"); saved_secret=keyring.get_password("MT5AutoTrader","ctrader_client_secret")
            if saved_id:self.client_id.setText(saved_id)
            if saved_secret:self.client_secret.setText(saved_secret)
        except Exception:pass
        form.addRow("Client ID",self.client_id); form.addRow("Client Secret",self.client_secret); pl.addLayout(form)
        uri=QLabel("Redirect URI:  http://127.0.0.1:8765/callback"); uri.setObjectName("accent"); uri.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse); pl.addWidget(uri)
        self.connect_btn=QPushButton("AUTHORISE cTRADER DEMO TRADING"); self.connect_btn.setObjectName("primary"); self.connect_btn.clicked.connect(self.connect_ctrader); pl.addWidget(self.connect_btn)
        self.broker_status=QLabel("Not connected. Trading actions remain disabled until cTrader DEMO authorisation and broker contract metadata are ready."); self.broker_status.setWordWrap(True); self.broker_status.setObjectName("muted"); pl.addWidget(self.broker_status); l.addWidget(p)
        sec,sl=self._section("PERMISSIONS & ENVIRONMENT","The OAuth request uses scope=trading. That permission is required for orders. VELA still pins its transport to cTrader's DEMO host and filters out live accounts before account authentication.")
        sl.addWidget(QLabel("You must approve the updated permission in cTrader. Existing accounts-only authorisation is insufficient; reconnect and grant trading permission. This build has no live endpoint selection or live-account fallback.")); l.addWidget(sec); l.addStretch()
        return self._scroll_page(w)

    def demo_trading_tab(self):
        w=QWidget(); l=QVBoxLayout(w); l.setContentsMargins(2,2,8,12); l.setSpacing(13)
        banner,bl=self._section("cTRADER DEMO EXECUTION","Live market prices and broker order execution through the cTrader DEMO gateway. No live-account endpoint exists in this build.")
        self.demo_execution_state=QLabel("LOCKED — connect and grant cTrader trading permission"); self.demo_execution_state.setObjectName("warning"); bl.addWidget(self.demo_execution_state)
        env=QLabel("DEMO ROUTING ONLY: all orders are sent to cTrader's demo endpoint; live accounts are rejected."); env.setObjectName("accent"); bl.addWidget(env); l.addWidget(banner)

        auto,al=self._section("AUTONOMOUS AI TRADING — DEMO ONLY","Ollama analyses completed cTrader candles and independently chooses BUY, SELL or WAIT. The separate risk engine validates every order before cTrader DEMO execution.")
        auto_form=QFormLayout()
        self.auto_demo_symbol=QComboBox(); self.auto_demo_symbol.addItems(WATCHLIST)
        self.auto_demo_timeframe=QComboBox(); self.auto_demo_timeframe.addItems(["M5","M15"])
        self.auto_demo_volume=QDoubleSpinBox(); self.auto_demo_volume.setRange(0.01,10000000); self.auto_demo_volume.setDecimals(2); self.auto_demo_volume.setSingleStep(100); self.auto_demo_volume.setValue(1000); self.auto_demo_volume.setSuffix(" units")
        auto_form.addRow("Instrument",self.auto_demo_symbol); auto_form.addRow("Signal timeframe",self.auto_demo_timeframe); auto_form.addRow("Fixed order volume",self.auto_demo_volume); al.addLayout(auto_form)
        auto_buttons=QHBoxLayout(); self.auto_demo_start_btn=QPushButton("START AUTOMATED DEMO"); self.auto_demo_start_btn.setObjectName("primary"); self.auto_demo_start_btn.clicked.connect(self.start_auto_demo)
        self.auto_demo_stop_btn=QPushButton("STOP ENGINE"); self.auto_demo_stop_btn.setObjectName("danger"); self.auto_demo_stop_btn.setEnabled(False); self.auto_demo_stop_btn.clicked.connect(lambda:self.stop_auto_demo("Stopped by user."))
        auto_buttons.addWidget(self.auto_demo_start_btn); auto_buttons.addWidget(self.auto_demo_stop_btn); auto_buttons.addStretch(); al.addLayout(auto_buttons)
        self.auto_demo_state=QLabel("STOPPED — no automated orders will be sent."); self.auto_demo_state.setObjectName("warning"); self.auto_demo_state.setWordWrap(True); al.addWidget(self.auto_demo_state)
        self.auto_demo_account=QLabel("Account equity: not loaded. Daily equity protection is unavailable until broker account data is received."); self.auto_demo_account.setObjectName("muted"); self.auto_demo_account.setWordWrap(True); al.addWidget(self.auto_demo_account)
        auto_note=QLabel("Ollama is the directional decision-maker: BUY, SELL or WAIT. It proposes ATR-based stop and reward/risk values; VELA validates and bounds them. Order volume remains the fixed cTrader-units value above in this initial AI release. Account drawdown, maximum positions, daily trade cap, fresh-quote checks and broker-side SL/TP remain mandatory. AI inference failure stops that scan without placing an order. Starting the engine authorises unattended entries on this DEMO account until you stop it. DEMO ONLY; Stop prevents future entries but does not close existing positions.")
        auto_note.setObjectName("warning"); auto_note.setWordWrap(True); al.addWidget(auto_note); l.addWidget(auto)

        ticket,tl=self._section("MANUAL MARKET ORDER","Manual BUY/SELL ticket. Size is in cTrader units. Both protection distances are mandatory.")
        form=QFormLayout()
        self.demo_symbol=QComboBox(); self.demo_symbol.addItems(WATCHLIST)
        self.demo_volume=QDoubleSpinBox(); self.demo_volume.setRange(0.01,10000000); self.demo_volume.setDecimals(2); self.demo_volume.setSingleStep(100); self.demo_volume.setValue(1000); self.demo_volume.setSuffix(" units")
        self.demo_sl=QDoubleSpinBox(); self.demo_sl.setRange(0.1,100000); self.demo_sl.setDecimals(1); self.demo_sl.setValue(20); self.demo_sl.setSuffix(" pips")
        self.demo_tp=QDoubleSpinBox(); self.demo_tp.setRange(0.1,100000); self.demo_tp.setDecimals(1); self.demo_tp.setValue(40); self.demo_tp.setSuffix(" pips")
        form.addRow("Instrument",self.demo_symbol); form.addRow("Volume",self.demo_volume); form.addRow("Stop loss",self.demo_sl); form.addRow("Take profit",self.demo_tp); tl.addLayout(form)
        buttons=QHBoxLayout(); self.demo_buy_btn=QPushButton("BUY — DEMO"); self.demo_buy_btn.setObjectName("primary"); self.demo_buy_btn.clicked.connect(lambda:self.submit_demo_order("BUY"))
        self.demo_sell_btn=QPushButton("SELL — DEMO"); self.demo_sell_btn.setObjectName("danger"); self.demo_sell_btn.clicked.connect(lambda:self.submit_demo_order("SELL"))
        for b in (self.demo_buy_btn,self.demo_sell_btn): b.setEnabled(False)
        buttons.addWidget(self.demo_buy_btn); buttons.addWidget(self.demo_sell_btn); tl.addLayout(buttons)
        self.demo_order_status=QLabel("No demo orders submitted in this session."); self.demo_order_status.setObjectName("muted"); self.demo_order_status.setWordWrap(True); tl.addWidget(self.demo_order_status); l.addWidget(ticket)
        positions,pl=self._section("BROKER-RECONCILED OPEN POSITIONS","Positions are fetched from cTrader. Select a row to close the entire remaining position.")
        actions=QHBoxLayout(); self.demo_refresh_btn=QPushButton("Refresh positions"); self.demo_refresh_btn.clicked.connect(self.refresh_demo_positions); self.demo_close_btn=QPushButton("CLOSE SELECTED POSITION"); self.demo_close_btn.setObjectName("danger"); self.demo_close_btn.clicked.connect(self.close_selected_demo_position); self.demo_close_btn.setEnabled(False)
        actions.addWidget(self.demo_refresh_btn); actions.addWidget(self.demo_close_btn); actions.addStretch(); pl.addLayout(actions)
        self.demo_positions=QTableWidget(0,7); self.demo_positions.setHorizontalHeaderLabels(["POSITION ID","SYMBOL","SIDE","VOLUME (UNITS)","ENTRY","STOP LOSS","TAKE PROFIT"]); self.demo_positions.verticalHeader().setVisible(False); self.demo_positions.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers); self.demo_positions.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows); self.demo_positions.setSelectionMode(QTableWidget.SelectionMode.SingleSelection); self.demo_positions.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch); self.demo_positions.setMinimumHeight(220); self.demo_positions.itemSelectionChanged.connect(lambda:self.demo_close_btn.setEnabled(self.demo_positions.currentRow()>=0 and self._demo_session_ready()))
        pl.addWidget(self.demo_positions); l.addWidget(positions,1)
        return self._scroll_page(w)

    def data_centre_tab(self):
        w=QWidget(); l=QVBoxLayout(w); l.setContentsMargins(2,2,8,12); l.setSpacing(13)
        intro,il=self._section("HISTORICAL DATA CENTRE","Historical research candles are sourced independently from Dukascopy. cTrader remains your demo account and live-price connection.")
        source_note=QLabel("SOURCE: DUKASCOPY PUBLIC HISTORICAL FEED  •  BID + ASK ARCHIVE  •  MIDPOINT OHLC IMPORTED FOR CHARTS / AI  •  UTC")
        source_note.setObjectName("accent"); source_note.setWordWrap(True); il.addWidget(source_note)
        form=QFormLayout()
        self.history_symbol=QComboBox(); self.history_symbol.addItems([*WATCHLIST,"All four instruments"])
        self.history_timeframe=QComboBox(); self.history_timeframe.addItems(list(SUPPORTED_TIMEFRAMES)); self.history_timeframe.setCurrentText("M5")
        self.history_years=QComboBox(); self.history_years.addItems(["1 year","2 years","3 years","4 years","5 years"]); self.history_years.setCurrentIndex(4)
        form.addRow("Instrument",self.history_symbol); form.addRow("Timeframe",self.history_timeframe); form.addRow("History target",self.history_years)
        il.addLayout(form)
        buttons=QHBoxLayout()
        self.history_start_btn=QPushButton("Download / resume history"); self.history_start_btn.setObjectName("primary"); self.history_start_btn.clicked.connect(self.start_history_download); self.history_start_btn.setEnabled(True)
        self.history_cancel_btn=QPushButton("Pause download"); self.history_cancel_btn.clicked.connect(self.cancel_history_download); self.history_cancel_btn.setEnabled(False)
        refresh=QPushButton("Refresh local coverage"); refresh.clicked.connect(self.refresh_history_coverage)
        buttons.addWidget(self.history_start_btn); buttons.addWidget(self.history_cancel_btn); buttons.addWidget(refresh); il.addLayout(buttons)
        self.history_progress=QProgressBar(); self.history_progress.setRange(0,100); self.history_progress.setValue(0); self.history_progress.setFormat("Idle"); il.addWidget(self.history_progress)
        self.history_status=QLabel("Ready. Historical downloads do not require a cTrader login.")
        self.history_status.setObjectName("muted"); self.history_status.setWordWrap(True); il.addWidget(self.history_status)
        note=QLabel("Dukascopy has published M1 history for these instruments back to May 2003. M5/M15/H4 are resampled from stored source candles. Five-year coverage is the target, not a guarantee; actual rows are counted and gaps are not fabricated. The feed is independent of your broker and can differ from cTrader execution prices/spreads.")
        note.setObjectName("warning"); note.setWordWrap(True); il.addWidget(note); l.addWidget(intro)

        coverage,cl=self._section("LOCAL OHLC COVERAGE","Historical data and its BID/ASK Parquet source archive stay on this PC. They are not uploaded to GitHub.")
        self.history_table=QTableWidget(0,6); self.history_table.setHorizontalHeaderLabels(["SYMBOL","TIMEFRAME","SOURCE","CANDLES","FIRST BAR (UTC)","LAST BAR (UTC)"])
        self.history_table.verticalHeader().setVisible(False); self.history_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers); self.history_table.setSelectionMode(QTableWidget.SelectionMode.NoSelection); self.history_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch); self.history_table.setMinimumHeight(240)
        cl.addWidget(self.history_table); l.addWidget(coverage,1)
        self.refresh_history_coverage()
        return self._scroll_page(w)

    def refresh_history_coverage(self):
        if not hasattr(self,"history_table"): return
        rows=self.store.candle_stats()
        self.history_table.setRowCount(len(rows))
        def date_label(ms):
            try:return datetime.fromtimestamp(int(ms)/1000,timezone.utc).strftime("%Y-%m-%d %H:%M")
            except Exception:return "—"
        for row,record in enumerate(rows):
            symbol,timeframe,source,count,first,last=record
            values=[symbol,timeframe,source,f"{count:,}",date_label(first),date_label(last)]
            for col,value in enumerate(values): self.history_table.setItem(row,col,QTableWidgetItem(str(value)))

    def start_history_download(self):
        if self.history_worker and self.history_worker.isRunning():
            QMessageBox.information(self,"Download running","A historical download is already running."); return
        choice=self.history_symbol.currentText()
        symbols=list(WATCHLIST) if choice=="All four instruments" else [choice]
        timeframe=self.history_timeframe.currentText()
        years=self.history_years.currentIndex()+1
        base_hint={"M1":"M1","M5":"M1 → M5","M15":"M1 → M15","H1":"H1","H4":"H1 → H4","D1":"D1"}.get(timeframe,timeframe)
        answer=QMessageBox.question(self,"Download independent historical OHLC data",
            f"Download up to {years} year(s) of {timeframe} candles for {', '.join(symbols)}?\n\n"
            f"Source: Dukascopy independent historical feed ({base_hint}). The downloader keeps resumable BID and ASK source files locally, then imports midpoint candles for charts and AI.\n\n"
            "These historical prices are not your broker's exact execution feed. No orders will be placed.",
            QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No)
        if answer!=QMessageBox.StandardButton.Yes:return
        self.history_worker=DukascopyHistoryWorker(self.store,symbols,timeframe,years,self)
        self.history_worker.progress.connect(self.on_history_progress)
        self.history_worker.completed.connect(self.on_history_completed)
        self.history_worker.failed.connect(self.on_history_failed)
        self.history_worker.finished.connect(lambda:self.history_cancel_btn.setEnabled(False))
        self.history_start_btn.setEnabled(False); self.history_cancel_btn.setEnabled(True)
        self.history_progress.setRange(0,0); self.history_progress.setFormat("Downloading Dukascopy history…")
        self.history_status.setText("Connecting to the independent historical-data feed…")
        self.history_worker.start()

    def cancel_history_download(self):
        if self.history_worker and self.history_worker.isRunning():
            self.history_worker.cancel(); self.history_status.setText("Pause requested. Current response will be saved before stopping…")
            self.history_cancel_btn.setEnabled(False)

    def on_history_progress(self,message,saved_count,symbol_count):
        if symbol_count and symbol_count > 0:
            self.history_progress.setRange(0, int(symbol_count))
            self.history_progress.setValue(max(0, min(int(saved_count), int(symbol_count))))
        self.history_status.setText(message)

    def on_history_completed(self,result):
        self.history_progress.setRange(0,100); self.history_progress.setValue(0 if result.get("cancelled") else 100)
        self.history_progress.setFormat("Paused — resume available" if result.get("cancelled") else "Download pass complete")
        self.history_start_btn.setEnabled(True)
        summary=f"Imported {result.get('saved_this_run',0):,} {result.get('source','historical')} candles. Completed: {', '.join(result.get('symbols_completed',[])) or 'none'}."
        if result.get("cancelled"):
            summary += " Download paused; run again to resume from completed source chunks."
        if result.get("warnings"):
            summary += " Warnings: " + " | ".join(result["warnings"][:3])
        self.history_status.setText(summary)
        self.refresh_history_coverage(); self.log("INFO","HISTORY",self.history_status.text())

    def on_history_failed(self,message):
        self.history_progress.setRange(0,100); self.history_progress.setValue(0); self.history_progress.setFormat("Download stopped with error")
        self.history_start_btn.setEnabled(True); self.history_cancel_btn.setEnabled(False)
        self.history_status.setText("Historical download failed: "+message); self.log("ERROR","HISTORY",message)

    def ollama_tab(self):
        w=QWidget(); l=QVBoxLayout(w); l.setContentsMargins(2,2,8,12); l.setSpacing(13)
        panel,pl=self._section("LOCAL OLLAMA ENGINE","Connects to the Ollama server on this PC only (127.0.0.1:11434). Prompts and historical features are not sent to a cloud AI service.")
        self.ollama_status_label=QLabel("●  NOT CONNECTED"); self.ollama_status_label.setObjectName("warning"); self.ollama_status_label.setStyleSheet("font-size:15pt;font-weight:750")
        self.ollama_version_label=QLabel("Installed version: not detected"); self.ollama_version_label.setObjectName("muted")
        self.ollama_model_count=QLabel("Installed models: not detected"); self.ollama_model_count.setObjectName("muted")
        pl.addWidget(self.ollama_status_label); pl.addWidget(self.ollama_version_label); pl.addWidget(self.ollama_model_count)
        top=QHBoxLayout()
        self.ollama_connect_btn=QPushButton("Connect / refresh Ollama"); self.ollama_connect_btn.setObjectName("primary"); self.ollama_connect_btn.clicked.connect(lambda:self.run_ollama_task("status"))
        self.ollama_latest_btn=QPushButton("Check latest Ollama version"); self.ollama_latest_btn.clicked.connect(lambda:self.run_ollama_task("latest"))
        self.ollama_download_btn=QPushButton("Download Ollama installer"); self.ollama_download_btn.clicked.connect(lambda:self.run_ollama_task("download_installer"))
        top.addWidget(self.ollama_connect_btn); top.addWidget(self.ollama_latest_btn); top.addWidget(self.ollama_download_btn); pl.addLayout(top)
        model_form=QFormLayout(); self.ollama_model=QComboBox(); self.ollama_model.setEditable(True); self.ollama_model.addItem("qwen3.5:4b"); self.ollama_model.setCurrentText(self.settings.value("ollama_model","qwen3.5:4b"))
        self.ollama_model.setToolTip("Choose a locally installed model, or type a model tag to download it.")
        model_form.addRow("Active local model",self.ollama_model); pl.addLayout(model_form)
        model_buttons=QHBoxLayout()
        self.ollama_pull_btn=QPushButton("Download selected model"); self.ollama_pull_btn.clicked.connect(self.pull_ollama_model)
        self.ollama_test_btn=QPushButton("Test local AI"); self.ollama_test_btn.clicked.connect(self.test_ollama_model)
        model_buttons.addWidget(self.ollama_pull_btn); model_buttons.addWidget(self.ollama_test_btn); pl.addLayout(model_buttons)
        self.ollama_progress=QProgressBar(); self.ollama_progress.setRange(0,100); self.ollama_progress.setValue(0); self.ollama_progress.setFormat("Idle")
        self.ollama_log=QPlainTextEdit(); self.ollama_log.setReadOnly(True); self.ollama_log.setMaximumHeight(120); self.ollama_log.setPlaceholderText("Ollama connection, model download and test messages appear here.")
        pl.addWidget(self.ollama_progress); pl.addWidget(self.ollama_log); l.addWidget(panel)

        risk,rpl=self._section("AI RISK REVIEW","The local model reviews calculated OHLC features and may only reduce your user-selected risk ceiling. It cannot place, amend or close trades.")
        rf=QFormLayout(); self.ai_symbol=QComboBox(); self.ai_symbol.addItems(WATCHLIST); self.ai_timeframe=QComboBox(); self.ai_timeframe.addItems(list(SUPPORTED_TIMEFRAMES)); self.ai_timeframe.setCurrentText("M5")
        rf.addRow("Instrument",self.ai_symbol); rf.addRow("Historical timeframe",self.ai_timeframe); rpl.addLayout(rf)
        self.ai_review_btn=QPushButton("Run AI risk review on saved history"); self.ai_review_btn.setObjectName("primary"); self.ai_review_btn.clicked.connect(self.run_ai_risk_review); rpl.addWidget(self.ai_review_btn)
        self.ai_risk_result=QLabel("AI risk review not run. Download historical OHLC candles first; at least 60 are required. Fewer than 1,000 candles are treated as limited data and cap the advisory risk multiplier at 0.50.")
        self.ai_risk_result.setObjectName("muted"); self.ai_risk_result.setWordWrap(True); rpl.addWidget(self.ai_risk_result); l.addWidget(risk)
        warning=QLabel("Research/advisory only: Ollama is not trained by these candle downloads. It reviews computed multi-horizon market features from up to 20,000 recent local candles. The output is stored for audit, clamped to a 0–1 multiplier and cannot raise your risk ceiling. It is not connected to order execution. A separate supervised ML model, transaction-cost-aware backtests and out-of-sample validation are required before any automated risk control is trusted.")
        warning.setObjectName("warning"); warning.setWordWrap(True); l.addWidget(warning); l.addStretch()
        return self._scroll_page(w)

    def run_ollama_task(self,task,model=None,symbol="XAUUSD",timeframe="M5"):
        if self.ollama_worker and self.ollama_worker.isRunning():
            QMessageBox.information(self,"AI task running","Wait for the current Ollama operation to finish."); return
        model=model if model is not None else (self.ollama_model.currentText().strip() if hasattr(self,"ollama_model") else "")
        self.ollama_worker=OllamaWorker(task,model,store=self.store,symbol=symbol,timeframe=timeframe,
                                        risk_ceiling=(self.risk_slider.value()*.05 if hasattr(self,"risk_slider") else .25),parent=self)
        self.ollama_worker.progress.connect(self.on_ollama_progress); self.ollama_worker.succeeded.connect(self.on_ollama_success); self.ollama_worker.failed.connect(self.on_ollama_failed)
        if hasattr(self,"ollama_progress"):
            self.ollama_progress.setRange(0,0); self.ollama_progress.setFormat("Working…")
        self.ollama_worker.start()

    def on_ollama_progress(self,message):
        if hasattr(self,"ollama_log"): self.ollama_log.appendPlainText(message)
        if hasattr(self,"ollama_progress"): self.ollama_progress.setFormat(message[:90])

    def on_ollama_success(self,result):
        if hasattr(self,"ollama_progress"):
            self.ollama_progress.setRange(0,100); self.ollama_progress.setValue(100); self.ollama_progress.setFormat("Complete")
        if result.get("connected"):
            self.ollama_connected=True; self.ollama_version=result.get("version","unknown"); self.ollama_models=result.get("models",[])
            self.ollama_status_label.setText("●  OLLAMA CONNECTED · LOCAL ONLY"); self.ollama_status_label.setObjectName("positive")
            self.ollama_version_label.setText("Installed version: "+self.ollama_version)
            self.ollama_model_count.setText(f"Installed models: {len(self.ollama_models)}")
            selected=self.ollama_model.currentText().strip()
            self.ollama_model.clear(); self.ollama_model.addItems(self.ollama_models or ["qwen3.5:4b"]); self.ollama_model.setCurrentText(selected or (self.ollama_models[0] if self.ollama_models else "qwen3.5:4b"))
            self.ollama_log.appendPlainText(f"Connected to local Ollama v{self.ollama_version}. Models: {', '.join(self.ollama_models) or 'none installed'}")
            self.log("INFO","OLLAMA",f"Local Ollama connected, version {self.ollama_version}, models={len(self.ollama_models)}")
        elif result.get("task")=="test":
            self.ollama_log.appendPlainText("AI test successful: "+result["response"])
        elif result.get("task")=="download_installer":
            path=result["path"]; self.ollama_log.appendPlainText("Official installer downloaded: "+path)
            QMessageBox.information(self,"Ollama installer downloaded",f"The official Ollama Windows installer has been downloaded to:\n{path}\n\nClose Ollama before running the installer. The installer has not been launched automatically.")
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(path).parent)))
        elif "risk" in result.get("task", "") or "assessment" in result:
            assessment=result["assessment"]
            self.ai_risk_result.setText(
                f"AI assessment for {result['symbol']} {result['timeframe']}\n"
                f"Regime: {assessment['market_regime'].replace('_',' ').upper()}  •  Data quality: {assessment['data_quality'].upper()}\n"
                f"Model risk multiplier: {assessment['risk_multiplier']:.2f}  •  User ceiling: {result['ceiling_pct']:.2f}%  •  Advisory effective risk: {result['effective_risk_pct']:.3f}%\n"
                f"Reason: {assessment['risk_note']}\n"
                "Advisory only; it does not control or submit broker orders.")
            self.log("INFO","AI RISK",self.ai_risk_result.text().replace("\n"," | "))
        elif "version" in result and "html_url" in result:
            latest=result["version"]; self.ollama_log.appendPlainText(f"Latest stable Ollama release: {latest}. Release notes: {result['html_url']}")
            if self.ollama_connected and latest and self.ollama_version != latest:
                answer=QMessageBox.question(self,"Ollama update available",f"Latest stable Ollama is {latest}; locally installed version is {self.ollama_version}.\n\nDownload the official Windows installer?",QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No)
                if answer==QMessageBox.StandardButton.Yes: self.run_ollama_task("download_installer")
        elif "model" in result and result.get("status")=="downloaded":
            self.ollama_log.appendPlainText(f"Model {result['model']} downloaded successfully.")
            # The worker may still be winding down when this signal is handled.
            QTimer.singleShot(500, lambda: self.run_ollama_task("status"))
        else:
            self.ollama_log.appendPlainText(str(result))

    def on_ollama_failed(self,message):
        if hasattr(self,"ollama_progress"):
            self.ollama_progress.setRange(0,100); self.ollama_progress.setValue(0); self.ollama_progress.setFormat("Failed")
        if hasattr(self,"ollama_log"): self.ollama_log.appendPlainText("ERROR: "+message)
        if hasattr(self,"ollama_status_label") and not self.ollama_connected:
            self.ollama_status_label.setText("●  OLLAMA NOT CONNECTED"); self.ollama_status_label.setObjectName("warning")
        self.log("ERROR","OLLAMA",message)

    def pull_ollama_model(self):
        model=self.ollama_model.currentText().strip()
        if not model: QMessageBox.warning(self,"Model required","Enter a model tag such as qwen3.5:4b."); return
        self.settings.setValue("ollama_model",model); self.run_ollama_task("pull",model)

    def test_ollama_model(self):
        model=self.ollama_model.currentText().strip()
        if not model: QMessageBox.warning(self,"Model required","Select or enter an installed model."); return
        self.run_ollama_task("test",model)

    def run_ai_risk_review(self):
        model=self.ollama_model.currentText().strip()
        if not self.ollama_connected:
            QMessageBox.warning(self,"Ollama unavailable","Connect to the local Ollama server first."); return
        if not model or model not in self.ollama_models:
            QMessageBox.warning(self,"Model unavailable","Select a model shown in the installed-model list, or download it first."); return
        self.run_ollama_task("risk",model,symbol=self.ai_symbol.currentText(),timeframe=self.ai_timeframe.currentText())

    def settings_tab(self):
        w=QWidget(); l=QVBoxLayout(w); l.setContentsMargins(2,2,8,12); l.setSpacing(13)
        p,pl=self._section("MARKET CONFIGURATION","Choose which instruments and timeframe you intend to research. These settings do not trigger trades.")
        f=QFormLayout(); self.symbols=QComboBox(); self.symbols.addItems(["XAUUSD, EURUSD, GBPUSD, USDJPY","XAUUSD, EURUSD","XAUUSD only"])
        self.tf=QComboBox(); self.tf.addItems(["M5 — fast (recommended)","M1 — very fast / noisy","M15 — slower"])
        f.addRow("Watchlist",self.symbols); f.addRow("Research timeframe",self.tf); pl.addLayout(f); l.addWidget(p)
        rp,rpl=self._section("RISK CEILING","Adaptive risk logic can reduce the ceiling but can never increase it.")
        self.risk_slider=QSlider(Qt.Orientation.Horizontal); self.risk_slider.setRange(1,20); self.risk_slider.setValue(5); self.risk_slider.setTickInterval(1); self.risk_slider.setTickPosition(QSlider.TickPosition.TicksBelow)
        self.risk_value=QLabel("0.25% maximum risk per trade"); self.risk_value.setStyleSheet("font-size:17pt;font-weight:700;color:#18b7f2")
        # These labels must exist before the slider is connected or its saved
        # value is restored below. Restoring QSettings can emit valueChanged
        # immediately during window construction.
        self.risk_preview=QLabel("MAXIMUM RISK  0.25%   •   EXAMPLE SCALED RISK —")
        self.risk_preview.setObjectName("warning"); self.risk_preview.setWordWrap(True)
        self.risk_hint=QLabel("Advisory risk scaling only. These values do not calculate an exact cash loss for the manual DEMO ticket.")
        self.risk_hint.setObjectName("muted"); self.risk_hint.setWordWrap(True)
        self.risk_slider.valueChanged.connect(self.update_risk_display)
        rpl.addWidget(self.risk_value); rpl.addWidget(self.risk_slider)
        rpl.addWidget(self.risk_preview); rpl.addWidget(self.risk_hint)
        rpl.addWidget(QLabel("Allowed range: 0.05%–1.00%, in 0.05% increments.")); l.addWidget(rp)
        limits,ll=self._section("ACCOUNT PROTECTION LIMITS","Automated DEMO entries check the broker-reported account equity, daily drawdown, maximum simultaneous positions and daily trade cap before placing an order.")
        lf=QFormLayout(); self.daily_loss=QDoubleSpinBox(); self.daily_loss.setRange(.1,3); self.daily_loss.setSingleStep(.1); self.daily_loss.setValue(1.0); self.daily_loss.setSuffix(" %")
        self.max_positions=QSpinBox(); self.max_positions.setRange(1,3); self.max_positions.setValue(1)
        self.max_trades=QSpinBox(); self.max_trades.setRange(1,20); self.max_trades.setValue(8)
        lf.addRow("Daily equity loss stop",self.daily_loss); lf.addRow("Maximum simultaneous positions",self.max_positions); lf.addRow("Maximum trades per day",self.max_trades); ll.addLayout(lf)
        b=QPushButton("Validate and save settings"); b.setObjectName("primary"); b.clicked.connect(self.validate_risk); ll.addWidget(b); l.addWidget(limits)
        self.risk_slider.setValue(int(self.settings.value("risk_slider",5))); self.daily_loss.setValue(float(self.settings.value("daily_loss",1.0)))
        self.max_positions.setValue(int(self.settings.value("max_positions",1))); self.max_trades.setValue(int(self.settings.value("max_trades",8)))
        self.tf.setCurrentIndex(int(self.settings.value("timeframe_index",0))); self.symbols.setCurrentIndex(int(self.settings.value("watchlist_index",0)))
        self.update_risk_display(self.risk_slider.value()); l.addStretch(); return self._scroll_page(w)

    def backtest_tab(self):
        w=QWidget(); l=QVBoxLayout(w); l.setContentsMargins(2,2,8,12); l.setSpacing(13)
        p,pl=self._section("HISTORICAL CSV BACKTEST","Research-only backtesting on imported OHLC CSV data. Transaction costs and live execution are not modelled.")
        f=QFormLayout(); self.symbol=QComboBox(); self.symbol.setEditable(True); self.symbol.addItems(WATCHLIST); self.timeframe=QComboBox(); self.timeframe.addItems(["M5","M1","M15"])
        self.bt_risk=QDoubleSpinBox(); self.bt_risk.setRange(.05,1); self.bt_risk.setSingleStep(.05); self.bt_risk.setValue(.25); self.bt_risk.setSuffix(" %")
        f.addRow("Symbol label",self.symbol); f.addRow("Timeframe label",self.timeframe); f.addRow("Risk per trade",self.bt_risk); pl.addLayout(f)
        b=QPushButton("Import OHLC CSV and run backtest"); b.setObjectName("primary"); b.clicked.connect(self.do_backtest); pl.addWidget(b); l.addWidget(p)
        out,ol=self._section("RESULTS"); self.bt_output=QPlainTextEdit(); self.bt_output.setReadOnly(True); self.bt_output.setPlaceholderText("Expected CSV columns: time, open, high, low, close."); ol.addWidget(self.bt_output); l.addWidget(out,1)
        return self._scroll_page(w)

    def journal_tab(self):
        w=QWidget(); l=QVBoxLayout(w); l.setContentsMargins(2,2,8,12)
        p,pl=self._section("APPLICATION ACTIVITY","Diagnostics and events recorded locally on this PC.")
        self.journal=QPlainTextEdit(); self.journal.setReadOnly(True); self.journal.setMaximumBlockCount(1500); pl.addWidget(self.journal)
        b=QPushButton("Refresh activity"); b.clicked.connect(self.refresh_log); pl.addWidget(b); l.addWidget(p,1)
        return self._scroll_page(w)

    def _demo_session_ready(self):
        return bool(self.connected and self.ctrader_session and self.ctrader_session.can_trade_demo)

    def update_demo_execution_ui(self):
        ready = self._demo_session_ready()
        for name in ("demo_buy_btn", "demo_sell_btn"):
            widget = getattr(self, name, None)
            if widget: widget.setEnabled(ready and not self.demo_execution_busy)
        refresh_widget = getattr(self, "demo_refresh_btn", None)
        if refresh_widget: refresh_widget.setEnabled(ready and not self.demo_execution_busy)
        auto_start = getattr(self, "auto_demo_start_btn", None)
        if auto_start: auto_start.setEnabled(ready and not self.auto_demo_enabled)
        auto_stop = getattr(self, "auto_demo_stop_btn", None)
        if auto_stop: auto_stop.setEnabled(bool(ready and self.auto_demo_enabled))
        if hasattr(self, "demo_execution_state"):
            self.demo_execution_state.setText("READY — cTrader DEMO authenticated; manual and automated demo execution available" if ready else "LOCKED — connect and grant cTrader trading permission; DEMO contract data must load")
            self.demo_execution_state.setObjectName("positive" if ready else "warning")
            self.demo_execution_state.style().unpolish(self.demo_execution_state); self.demo_execution_state.style().polish(self.demo_execution_state)
        if hasattr(self, "demo_close_btn"):
            self.demo_close_btn.setEnabled(ready and not self.demo_execution_busy and self.demo_positions.currentRow() >= 0)

    def _watch_broker_future(self, action, future):
        def done(completed):
            try: self.execution_bridge.completed.emit(action, completed.result())
            except Exception as exc: self.execution_bridge.failed.emit(action, str(exc))
        future.add_done_callback(done)

    def refresh_demo_positions(self):
        if not self._demo_session_ready():
            if hasattr(self, "demo_order_status"):
                self.demo_order_status.setText("Positions unavailable: authorise cTrader DEMO with trading permission first.")
            return
        self.demo_refresh_btn.setEnabled(False)
        self.demo_order_status.setText("Requesting broker-side open positions…")
        self._watch_broker_future("reconcile", self.ctrader_session.reconcile_positions())

    def _position_rows(self, response):
        rows=[]
        name_by_id=getattr(self.ctrader_session,"symbol_names_by_id",{})
        for position in getattr(response,"position",[]):
            trade=getattr(position,"tradeData",None)
            if trade is None: continue
            side="BUY" if int(getattr(trade,"tradeSide",0))==1 else "SELL"
            symbol=name_by_id.get(int(getattr(trade,"symbolId",0)),str(getattr(trade,"symbolId","?")))
            rows.append({"id":int(position.positionId),"symbol":symbol,"side":side,
                         "volume":int(trade.volume)/100.0,"entry":float(getattr(position,"price",0) or 0),
                         "sl":float(getattr(position,"stopLoss",0) or 0),"tp":float(getattr(position,"takeProfit",0) or 0)})
        return rows

    def submit_demo_order(self, side):
        if not self._demo_session_ready():
            QMessageBox.warning(self,"DEMO trading locked","Connect to cTrader DEMO and grant trading permission first."); return
        symbol=self.demo_symbol.currentText(); volume=self.demo_volume.value(); sl=self.demo_sl.value(); tp=self.demo_tp.value()
        answer=QMessageBox.question(self,"Confirm cTrader DEMO order",
            f"Submit a MARKET {side} order to your cTrader DEMO account?\n\n"
            f"Instrument: {symbol}\nVolume: {volume:g} units\nStop loss: {sl:g} pips\nTake profit: {tp:g} pips\n\n"
            "The order will be sent only to the cTrader DEMO gateway. This cannot be undone once filled.",
            QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No)
        if answer != QMessageBox.StandardButton.Yes: return
        self.demo_execution_busy=True; self.update_demo_execution_ui()
        self.demo_order_status.setText("Checking broker positions and daily trade cap before sending…")
        self._pending_demo_order={"side":side,"symbol":symbol,"volume":volume,"sl":sl,"tp":tp}
        self._watch_broker_future("pre_order_reconcile", self.ctrader_session.reconcile_positions())

    def close_selected_demo_position(self):
        if not self._demo_session_ready(): return
        row=self.demo_positions.currentRow()
        if row < 0: return
        item=self.demo_positions.item(row,0)
        if item is None: return
        position_id,volume=item.data(Qt.ItemDataRole.UserRole)
        answer=QMessageBox.question(self,"Close DEMO position",f"Close the entire remaining DEMO position {position_id} ({volume:g} units)?",
                                    QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No)
        if answer != QMessageBox.StandardButton.Yes:return
        self.demo_execution_busy=True; self.update_demo_execution_ui(); self.demo_close_btn.setEnabled(False)
        self._pending_demo_close=int(position_id)
        self.demo_order_status.setText(f"Refreshing DEMO position {position_id} before closing…")
        self._watch_broker_future("pre_close_reconcile", self.ctrader_session.reconcile_positions())

    def start_auto_demo(self):
        if not self._demo_session_ready():
            QMessageBox.warning(self,"DEMO engine locked","Connect to cTrader DEMO and authorise the trading permission before starting automation.")
            return
        model=self.ollama_model.currentText().strip() if hasattr(self,"ollama_model") else ""
        if not self.ollama_connected or not model or model not in self.ollama_models:
            QMessageBox.warning(self,"Local AI unavailable","Connect to Ollama and select an installed model in AI Intelligence before starting autonomous trading.")
            return
        symbol=self.auto_demo_symbol.currentText().strip()
        timeframe=self.auto_demo_timeframe.currentText()
        volume=float(self.auto_demo_volume.value())
        if symbol not in WATCHLIST or timeframe not in {"M5","M15"} or volume <= 0:
            QMessageBox.warning(self,"Invalid automated settings","Select a supported instrument, M5/M15 timeframe and positive fixed volume.")
            return
        answer=QMessageBox.question(
            self,"Start automated cTrader DEMO trading?",
            f"VELA will submit orders automatically to your cTrader DEMO account based on local Ollama decisions.\n\n"
            f"Instrument: {symbol}\nTimeframe: {timeframe}\nAI model: {model}\nFixed volume: {volume:g} units\n"
            "The AI chooses BUY, SELL or WAIT and proposes bounded ATR protection.\n\n"
            "The engine will check account equity, daily loss, open-position count, trade-attempt limit and fresh broker prices.\n"
            "No live account can be selected by this build. Stop the engine at any time to prevent further automatic entries.\n\n"
            "Start automated DEMO execution?",
            QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No)
        if answer != QMessageBox.StandardButton.Yes:
            return
        self.auto_demo_enabled=True
        self.auto_demo_scan_busy=False
        self.auto_demo_last_candle_ms=None
        self.auto_demo_retry_after=0.0
        self.auto_demo_symbol.setEnabled(False)
        self.auto_demo_timeframe.setEnabled(False)
        self.auto_demo_volume.setEnabled(False)
        self.auto_demo_start_btn.setEnabled(False)
        self.auto_demo_stop_btn.setEnabled(True)
        self.auto_demo_state.setText(f"ARMED — cTrader DEMO only · {symbol} {timeframe} · synchronising completed candles before the first possible entry.")
        self.auto_demo_state.setObjectName("positive"); self.auto_demo_state.style().unpolish(self.auto_demo_state); self.auto_demo_state.style().polish(self.auto_demo_state)
        self.metric_mode.set_value("AUTO DEMO")
        self.metric_mode.set_hint(f"{symbol} {timeframe} · automatic entries armed")
        self.footer_mode.setText("AUTO DEMO ACTIVE")
        self.log("INFO","AI DEMO",f"Started autonomous local-AI DEMO engine for {symbol} {timeframe}; model={model}; fixed volume={volume:g} units.")
        self.auto_demo_timer.start()
        self.scan_auto_demo()

    def stop_auto_demo(self, reason="Stopped."):
        was_enabled=self.auto_demo_enabled
        self.auto_demo_enabled=False
        if hasattr(self,"auto_demo_timer"):
            self.auto_demo_timer.stop()
        self.auto_demo_scan_busy=False
        if hasattr(self,"auto_demo_symbol"):
            self.auto_demo_symbol.setEnabled(True)
            self.auto_demo_timeframe.setEnabled(True)
            self.auto_demo_volume.setEnabled(True)
        if hasattr(self,"auto_demo_start_btn"):
            self.auto_demo_start_btn.setEnabled(self._demo_session_ready())
        if hasattr(self,"auto_demo_stop_btn"):
            self.auto_demo_stop_btn.setEnabled(False)
        if hasattr(self,"auto_demo_state"):
            self.auto_demo_state.setText("STOPPED — "+str(reason))
            self.auto_demo_state.setObjectName("warning"); self.auto_demo_state.style().unpolish(self.auto_demo_state); self.auto_demo_state.style().polish(self.auto_demo_state)
        if hasattr(self,"metric_mode"):
            self.metric_mode.set_value("DEMO READY" if self._demo_session_ready() else "DEMO LOCKED")
            self.metric_mode.set_hint("Manual DEMO orders available" if self._demo_session_ready() else "Connect cTrader DEMO")
        if hasattr(self,"footer_mode"):
            self.footer_mode.setText("DEMO READY" if self._demo_session_ready() else "DEMO LOCKED")
        if was_enabled:
            self.log("WARNING","AUTO DEMO",str(reason))

    def scan_auto_demo(self):
        if not self.auto_demo_enabled or self.auto_demo_scan_busy:
            return
        if not self._demo_session_ready():
            self.stop_auto_demo("cTrader DEMO session is no longer ready.")
            return
        self.auto_demo_scan_busy=True
        self.auto_demo_state.setText("RUNNING — checking broker equity and account protection limits…")
        self.log("INFO", "AUTO PIPELINE", "Stage 1/5: requesting broker account snapshot and equity protection data.")
        self._watch_broker_future("auto_account",self.ctrader_session.account_snapshot())

    def _auto_demo_finish_scan(self, status_text=None):
        self.auto_demo_scan_busy=False
        if status_text and hasattr(self,"auto_demo_state") and self.auto_demo_enabled:
            self.auto_demo_state.setText(status_text)

    def on_auto_demo_action_completed(self, action, response):
        if not self.auto_demo_enabled and action != "auto_order":
            self.auto_demo_scan_busy=False
            return
        if action == "auto_account":
            from engine.auto_demo import daily_drawdown_pct
            snapshot=response
            self.log("INFO", "AUTO PIPELINE", f"Stage 1/5 complete: broker account verified; equity={float(snapshot.get('equity', 0)):.2f}.")
            equity=float(snapshot["equity"])
            self.auto_demo_equity=equity
            account=str(snapshot.get("account_id",self.account_id or "unknown"))
            today=datetime.now(timezone.utc).date().isoformat()
            baseline_key=f"auto_demo_baseline_equity_{account}"
            day_key=f"auto_demo_baseline_day_{account}"
            baseline_day=str(self.settings.value(day_key,""))
            baseline_raw=self.settings.value(baseline_key,None)
            try: baseline=float(baseline_raw) if baseline_raw is not None else 0.0
            except (TypeError,ValueError): baseline=0.0
            if baseline_day != today or baseline <= 0:
                baseline=equity
                self.settings.setValue(day_key,today)
                self.settings.setValue(baseline_key,baseline)
                self.log("INFO","AUTO DEMO",f"UTC daily equity baseline set to {baseline:.2f} for account {account}.")
            drawdown=daily_drawdown_pct(baseline,equity)
            limit=float(self.daily_loss.value()) if hasattr(self,"daily_loss") else 1.0
            if hasattr(self,"auto_demo_account"):
                self.auto_demo_account.setText(f"DEMO balance: {snapshot['balance']:.2f} · Net floating P/L: {snapshot['floating_pnl']:+.2f} · Equity estimate: {equity:.2f} · UTC daily drawdown: {drawdown:.2f}% / {limit:.2f}% (broker net P/L excludes potential closing commission)")
            if hasattr(self,"account_data_note"):
                self.account_data_note.setText(f"Broker balance {snapshot['balance']:.2f} · net floating P/L {snapshot['floating_pnl']:+.2f} · calculated equity estimate {equity:.2f}. Refreshed from cTrader DEMO; unrealised net P/L excludes potential closing commission.")
            if drawdown >= limit:
                self.stop_auto_demo(f"DAILY EQUITY STOP: drawdown {drawdown:.2f}% reached the configured {limit:.2f}% limit. No further automatic entries will be sent today.")
                return
            self.log("INFO", "AUTO PIPELINE", "Stage 2/5: sending ProtoOAReconcileReq to cTrader DEMO; waiting for ProtoOAReconcileRes (35s watchdog).")
            self._watch_broker_future("auto_reconcile",self.ctrader_session.reconcile_positions())
            return

        if action == "auto_reconcile":
            if response is None or not hasattr(response, "position"):
                raise RuntimeError("cTrader reconciliation response was empty or missing its position collection; entries remain blocked.")
            self.current_demo_positions=self._position_rows(response)
            self.log("INFO", "AUTO PIPELINE", f"Stage 2/5 complete: ProtoOAReconcileRes received; broker reports {len(self.current_demo_positions)} open position(s).")
            if hasattr(self,"demo_positions"):
                self.demo_positions.setRowCount(len(self.current_demo_positions))
                for row,p in enumerate(self.current_demo_positions):
                    values=[p["id"],p["symbol"],p["side"],f'{p["volume"]:g}',f'{p["entry"]:g}',f'{p["sl"]:g}' if p["sl"] else "—",f'{p["tp"]:g}' if p["tp"] else "—"]
                    for col,value in enumerate(values): self.demo_positions.setItem(row,col,QTableWidgetItem(str(value)))
                    self.demo_positions.item(row,0).setData(Qt.ItemDataRole.UserRole,(p["id"],p["volume"]))
            symbol=self.auto_demo_symbol.currentText()
            max_positions=int(self.max_positions.value())
            max_trades=int(self.max_trades.value())
            if len(self.current_demo_positions) >= max_positions:
                self._auto_demo_finish_scan(f"RUNNING — entry blocked: {len(self.current_demo_positions)} open position(s), configured maximum {max_positions}.")
                return
            if any(p["symbol"] == symbol for p in self.current_demo_positions):
                self._auto_demo_finish_scan(f"RUNNING — {symbol} already has an open position; waiting for broker SL/TP or manual close.")
                return
            trades_today=self.store.count_demo_orders_today()
            if trades_today >= max_trades:
                self.stop_auto_demo(f"DAILY ORDER LIMIT: {trades_today} order attempts reached the configured limit of {max_trades}.")
                return
            timeframe=self.auto_demo_timeframe.currentText()
            now_ms=int(time.time()*1000)
            period_ms=TIMEFRAME_MS[timeframe]
            self.log("INFO", "AUTO PIPELINE", f"Stage 3/5: requesting up to 220 {timeframe} candles for {symbol}.")
            self._watch_broker_future("auto_bars",self.ctrader_session.request_trendbars(symbol,timeframe,now_ms-period_ms*220,now_ms,count=220))
            return

        if action == "auto_bars":
            symbol=self.auto_demo_symbol.currentText()
            timeframe=self.auto_demo_timeframe.currentText()
            try:
                analysis=analyse_closed_bars(response.get("bars",[]),timeframe)
            except Exception as exc:
                self.stop_auto_demo(f"AI market data unavailable; engine stopped rather than guessing: {exc}")
                return
            candle_ms=analysis["bar_time_ms"]
            self.log("INFO", "AUTO PIPELINE", f"Stage 3/5 complete: received {analysis['closed_bars']} completed candles; latest closed candle={datetime.fromtimestamp(candle_ms/1000, timezone.utc).isoformat()}.")
            # Analyse the latest already-completed candle on the first scan. The
            # previous implementation merely synchronised to it and waited for
            # another full timeframe, delaying the first AI call by up to 15m.
            if candle_ms <= (self.auto_demo_last_candle_ms or 0):
                self.log("DEBUG", "AUTO PIPELINE", f"No new completed {timeframe} candle since the previous successful AI decision; waiting for the next candle close.")
                self._auto_demo_finish_scan(f"AI RUNNING — no new completed {timeframe} candle; no duplicate decision requested.")
                return
            if time.time() < self.auto_demo_retry_after:
                remaining=max(1, int(self.auto_demo_retry_after-time.time()))
                self._auto_demo_finish_scan(f"AI RETRY COOLDOWN — retrying the unprocessed candle in {remaining}s.")
                return
            quote=self.ctrader_session.latest.get(symbol,{})
            stamp=quote.get("timestamp")
            age_ms=(int(time.time()*1000)-int(stamp)) if stamp else 10**12
            if quote.get("event_kind") != "market_update" or age_ms < -5000 or age_ms > 90000:
                self._auto_demo_finish_scan("AI decision held: waiting for a fresh live broker quote.")
                return
            period_ms=TIMEFRAME_MS[timeframe]
            now_ms=int(time.time()*1000)
            closed=sorted([dict(b) for b in response.get("bars",[])
                           if int(b.get("time_ms",-1))+period_ms <= now_ms], key=lambda b:int(b["time_ms"]))
            model=self.ollama_model.currentText().strip()
            if not self.ollama_connected or model not in self.ollama_models:
                self.stop_auto_demo("Local Ollama model is no longer available; no order was sent.")
                return
            self.ai_pending_analysis={"analysis":analysis,"candle_ms":candle_ms,"symbol":symbol,"timeframe":timeframe}
            self.log("INFO", "AUTO PIPELINE", f"Stage 4/5: submitting {len(closed)} completed candles and fresh quote to Ollama model {model}.")
            self.log("INFO", "AI REQUEST", f"Requesting BUY/SELL/WAIT decision for {symbol} {timeframe}; candle={datetime.fromtimestamp(candle_ms/1000, timezone.utc).isoformat()}; model={model}.")
            self.auto_demo_state.setText(f"AI ANALYSING — {model} evaluating {symbol} {timeframe} completed candles…")
            self.ai_trade_worker=AITradeDecisionWorker(model,symbol,timeframe,closed,dict(quote),self)
            self.ai_trade_worker.succeeded.connect(self.on_ai_trade_decision)
            self.ai_trade_worker.failed.connect(self.on_ai_trade_decision_failed)
            self.ai_trade_worker.start()
            return

        if action == "auto_order":
            self.auto_demo_scan_busy=False
            order=getattr(response,"order",None); pos=getattr(response,"position",None); deal=getattr(response,"deal",None)
            order_id=getattr(order,"orderId",None) if order else None
            position_id=getattr(pos,"positionId",None) if pos else None
            execution_type=getattr(response,"executionType","UNKNOWN")
            text=f"Automated cTrader DEMO response: {execution_type}. Order ID: {order_id or 'not returned'}; Position ID: {position_id or 'pending reconciliation'}."
            self.demo_order_status.setText(text); self.log("INFO","AUTO DEMO",text)
            if self.auto_demo_enabled:
                self.auto_demo_state.setText("RUNNING — order response received; position will be reconciled from cTrader.")
            QTimer.singleShot(900,self.refresh_demo_positions)

    def on_ai_trade_decision_failed(self, message):
        pending=self.ai_pending_analysis or {}
        self.ai_pending_analysis=None
        # A failed/empty model response must NOT consume this candle. Keep it
        # eligible for a bounded retry, while avoiding a 15-second retry storm.
        self.auto_demo_retry_after=time.time()+60.0
        candle_ms=pending.get("candle_ms")
        self.log("ERROR","AUTO PIPELINE",f"Stage 4/5 failed: Ollama decision request failed; candle {candle_ms} remains unprocessed and will retry after 60s; no order sent: {message}")
        self.log("ERROR","AI ERROR",f"Ollama decision failed for {pending.get('symbol','?')} {pending.get('timeframe','?')}; no order sent: {message}")
        self.log("ERROR","AI DEMO",f"AI decision failed; no order sent: {message}")
        self._auto_demo_finish_scan(f"AI ERROR — candle retained for retry in 60s; no order sent: {message}")

    def on_ai_trade_decision(self, decision):
        pending=self.ai_pending_analysis or {}
        self.ai_pending_analysis=None
        if not self.auto_demo_enabled:
            self.auto_demo_scan_busy=False
            return
        self.auto_demo_last_candle_ms=pending.get("candle_ms",self.auto_demo_last_candle_ms)
        side=decision.get("decision")
        confidence=int(decision.get("confidence",0))
        reason=str(decision.get("reason",""))
        summary=f"{side} · confidence {confidence}% · {reason}"
        self.auto_demo_retry_after=0.0
        self.log("INFO","AUTO PIPELINE","Stage 4/5 complete: Ollama returned a validated structured decision.")
        self.log("INFO","AI RESPONSE",f"Validated structured response received for {pending.get('symbol','?')} {pending.get('timeframe','?')}.")
        self.log("INFO","AI DECISION",summary)
        if side == "WAIT":
            self._auto_demo_finish_scan(f"AI WAIT — confidence {confidence}%. {reason}")
            return
        if side not in {"BUY","SELL"} or confidence < 65:
            self._auto_demo_finish_scan(f"AI decision rejected: invalid direction or confidence below 65%. {summary}")
            return
        symbol=pending.get("symbol",self.auto_demo_symbol.currentText())
        analysis=pending.get("analysis",{})
        quote=self.ctrader_session.latest.get(symbol,{})
        stamp=quote.get("timestamp")
        age_ms=(int(time.time()*1000)-int(stamp)) if stamp else 10**12
        if quote.get("event_kind") != "market_update" or age_ms < -5000 or age_ms > 90000:
            self._auto_demo_finish_scan("AI signal expired before execution: no fresh broker quote.")
            return
        contract=self.ctrader_session.full_symbols.get(symbol)
        if contract is None:
            self.stop_auto_demo(f"No broker contract metadata for {symbol}; AI order blocked.")
            return
        try:
            sl_pips,tp_pips=atr_protection_pips(analysis["atr"],int(contract.pipPosition),
                float(decision["stop_atr_multiple"]),float(decision["reward_risk"]))
            volume=float(self.auto_demo_volume.value())
        except Exception as exc:
            self.stop_auto_demo(f"AI protection calculation failed; no order sent: {exc}")
            return
        attempt=(f"AI DEMO: {symbol} {side}; confidence={confidence}%; volume={volume:g} units; "
                 f"SL={sl_pips:g} pips; TP={tp_pips:g} pips; reason={reason}")
        self.store.log_demo_order(attempt)
        self.demo_order_status.setText("AI decision validated; sending protected order to cTrader DEMO…")
        self.log("INFO","AUTO PIPELINE","Stage 5/5: risk/market-data gates passed; submitting protected DEMO order.")
        self.log("INFO","AI DEMO",attempt)
        self._watch_broker_future("auto_order",self.ctrader_session.submit_market_order(symbol,side,volume,sl_pips,tp_pips))

    def on_demo_action_completed(self, action, response):
        if action.startswith("auto_"):
            self.on_auto_demo_action_completed(action, response)
            return
        if action in {"reconcile", "pre_order_reconcile", "pre_close_reconcile"}:
            self.current_demo_positions=self._position_rows(response)
            if hasattr(self,"demo_positions"):
                self.demo_positions.setRowCount(len(self.current_demo_positions))
                for row,p in enumerate(self.current_demo_positions):
                    values=[p["id"],p["symbol"],p["side"],f'{p["volume"]:g}',f'{p["entry"]:g}',f'{p["sl"]:g}' if p["sl"] else "—",f'{p["tp"]:g}' if p["tp"] else "—"]
                    for col,value in enumerate(values): self.demo_positions.setItem(row,col,QTableWidgetItem(str(value)))
                    self.demo_positions.item(row,0).setData(Qt.ItemDataRole.UserRole,(p["id"],p["volume"]))
            self.demo_order_status.setText(f"Broker reconciliation complete: {len(self.current_demo_positions)} open DEMO position(s).")
            self.demo_refresh_btn.setEnabled(self._demo_session_ready())
            if action=="pre_close_reconcile":
                target_id=getattr(self,"_pending_demo_close",None)
                self._pending_demo_close=None
                current_position=next((p for p in getattr(response,"position",[]) if int(getattr(p,"positionId",0))==int(target_id or 0)),None)
                if current_position is None:
                    self.demo_order_status.setText(f"CLOSE BLOCKED: position {target_id} is no longer open on cTrader DEMO.")
                    self.demo_execution_busy=False
                else:
                    trade=getattr(current_position,"tradeData",None)
                    current_volume=(int(getattr(trade,"volume",0))/100.0) if trade is not None else 0
                    if current_volume <= 0:
                        self.demo_order_status.setText("CLOSE BLOCKED: broker returned an invalid remaining position volume.")
                        self.demo_execution_busy=False
                    else:
                        self.demo_order_status.setText(f"Fresh broker position confirmed. Closing {current_volume:g} units of position {target_id}…")
                        self._watch_broker_future("close", self.ctrader_session.close_position(int(target_id), current_volume))
            pending=getattr(self,"_pending_demo_order",None) if action=="pre_order_reconcile" else None
            if pending:
                self._pending_demo_order=None
                max_positions=int(self.max_positions.value()) if hasattr(self,"max_positions") else 1
                max_trades=int(self.max_trades.value()) if hasattr(self,"max_trades") else 8
                today_count=self.store.count_demo_orders_today()
                if len(self.current_demo_positions) >= max_positions:
                    self.demo_order_status.setText(f"ORDER BLOCKED: {len(self.current_demo_positions)} open positions meets the configured maximum ({max_positions}).")
                    self.demo_execution_busy=False
                elif today_count >= max_trades:
                    self.demo_order_status.setText(f"ORDER BLOCKED: daily demo trade cap reached ({max_trades}).")
                    self.demo_execution_busy=False
                else:
                    self.demo_order_status.setText("Risk gates passed. Sending protected DEMO market order…")
                    attempt=(f"ATTEMPT: MARKET {pending['side']} {pending['symbol']} "
                             f"{pending['volume']:g} units; SL {pending['sl']:g} pips; TP {pending['tp']:g} pips")
                    self.store.log_demo_order(attempt)
                    future=self.ctrader_session.submit_market_order(pending["symbol"],pending["side"],pending["volume"],pending["sl"],pending["tp"])
                    self._watch_broker_future("order",future)
        elif action=="order":
            self.demo_execution_busy=False
            order=getattr(response,"order",None); pos=getattr(response,"position",None); deal=getattr(response,"deal",None)
            order_id=getattr(order,"orderId",None) if order else None
            position_id=getattr(pos,"positionId",None) if pos else None
            execution_type=getattr(response,"executionType", "UNKNOWN")
            text=f"cTrader DEMO execution response: {execution_type}. Order ID: {order_id or 'not returned'}; Position ID: {position_id or 'pending reconcile'}."
            self.demo_order_status.setText(text); self.log("INFO","DEMO ORDER",text)
            QTimer.singleShot(900,self.refresh_demo_positions)
        elif action=="close":
            self.demo_execution_busy=False
            text="DEMO position close request accepted by cTrader. Refreshing positions."
            self.demo_order_status.setText(text); self.log("INFO","DEMO CLOSE",text)
            QTimer.singleShot(900,self.refresh_demo_positions)
        self.update_demo_execution_ui()

    def on_demo_action_failed(self, action, message):
        if action.startswith("auto_"):
            self.auto_demo_scan_busy=False
            self.log("ERROR","AUTO PIPELINE",f"Pipeline stopped at {action}: {message}")
            self.log("ERROR","AUTO DEMO",f"{action.upper()} failed: {message}")
            if self.auto_demo_enabled:
                self.stop_auto_demo(f"Automatic engine paused after broker/data error: {message}")
            return
        text=f"{action.upper()} FAILED: {message}"
        if hasattr(self,"demo_order_status"): self.demo_order_status.setText(text)
        self.log("ERROR","DEMO EXECUTION",text)
        if action in {"pre_order_reconcile", "pre_close_reconcile", "order", "close"}:
            self.demo_execution_busy=False
        if action=="pre_order_reconcile": self._pending_demo_order=None
        if action=="pre_close_reconcile": self._pending_demo_close=None
        self.update_demo_execution_ui()

    def connect_ctrader(self):
        cid=self.client_id.text().strip(); secret=self.client_secret.text().strip()
        if not cid or not secret: QMessageBox.warning(self,"Missing API credentials","Enter your cTrader Client ID and Client Secret."); return
        try:
            keyring.set_password("MT5AutoTrader","ctrader_client_id",cid); keyring.set_password("MT5AutoTrader","ctrader_client_secret",secret)
        except Exception as e: QMessageBox.critical(self,"Secure storage unavailable",f"Windows Credential Manager could not store the credentials: {e}"); return
        self.connect_btn.setEnabled(False); self.broker_status.setText("Preparing secure cTrader authorisation…")
        self.broker_thread=QThread(self); self.broker_worker=BrokerConnectWorker(cid,secret); self.broker_worker.moveToThread(self.broker_thread)
        self.broker_thread.started.connect(self.broker_worker.run); self.broker_worker.status.connect(self.on_broker_status); self.broker_worker.quote.connect(self.on_market_quote)
        self.broker_worker.session_ready.connect(self.on_session_ready)
        self.broker_worker.authorize.connect(lambda url:QDesktopServices.openUrl(QUrl(url)))
        self.broker_worker.finished.connect(lambda:self.connect_btn.setEnabled(True)); self.broker_worker.finished.connect(self.broker_thread.quit); self.broker_thread.start()

    def on_session_ready(self, session):
        self.ctrader_session = session
        self.log("INFO", "BROKER", "Authenticated cTrader DEMO session ready; waiting for broker symbol metadata before enabling manual orders.")
        self.update_demo_execution_ui()
        QTimer.singleShot(1200, self.refresh_demo_positions)

    def on_broker_status(self,message):
        self.broker_status.setText(message)
        if "CONNECTED — cTrader DEMO account" in message:
            self.connected=True; self.connection_badge.setText("●  DEMO CONNECTED"); self.connection_badge.setObjectName("positive")
            self.metric_connection.set_value("Connected"); self.metric_connection.set_hint("cTrader demo account authenticated")
            match=re.search(r"account (\d+)",message,re.IGNORECASE)
            if match:
                self.account_id=match.group(1)
                self.account_id_label.setText("Account ID  "+self.account_id)
            self.engine_status.setText("cTrader demo account authenticated")
            self.log("INFO","BROKER",message)
        elif message.startswith(("DISCONNECTED","CONNECTION FAILED","ERROR")):
            if self.auto_demo_enabled: self.stop_auto_demo("Broker connection lost. Automatic trading stopped.")
            self.connected=False; self.connection_badge.setText("●  DISCONNECTED"); self.connection_badge.setObjectName("negative")
            self.metric_connection.set_value("Disconnected"); self.metric_connection.set_hint("Saved quotes remain available")
            self.engine_status.setText("Broker connection unavailable")
            self.log("ERROR","BROKER",message)
        elif message.startswith(("Spot subscription queued","Live price subscription")):
            self.engine_status.setText("Account authenticated · initial market snapshots requested")
            self.log("INFO","MARKET DATA",message)
        else:self.log("INFO","BROKER",message)
        self.connection_badge.style().unpolish(self.connection_badge); self.connection_badge.style().polish(self.connection_badge)
        self.update_demo_execution_ui()
        self.refresh_feed_state()

    def on_market_quote(self,quote):
        symbol=quote.get("symbol")
        if symbol not in WATCHLIST:return
        bid=quote.get("bid"); ask=quote.get("ask"); event_ts=quote.get("timestamp")
        timestamp_verified=bool(event_ts)
        try:
            stamp=datetime.fromtimestamp(float(event_ts)/1000,timezone.utc).isoformat(timespec="milliseconds") if timestamp_verified else datetime.now(timezone.utc).isoformat(timespec="milliseconds")
        except (TypeError,ValueError,OSError):
            timestamp_verified=False; stamp=datetime.now(timezone.utc).isoformat(timespec="milliseconds")
        event_kind=quote.get("event_kind","initial_snapshot")
        self.latest_quote_stamp[symbol]=stamp
        self.last_quote_received[symbol]=time.monotonic()
        if event_kind=="market_update": self.last_market_update_received[symbol]=time.monotonic()
        source=("PRICE UPDATE" if event_kind=="market_update" else "INITIAL SNAPSHOT")
        if not timestamp_verified: source += " · UNVERIFIED TIME"
        elif max(0.0,(datetime.now(timezone.utc)-datetime.fromisoformat(stamp.replace("Z","+00:00")).astimezone(timezone.utc)).total_seconds()) >= 90:
            source += " · STALE"
        self.quote_meta[symbol]={"stamp":stamp,"event_kind":event_kind,"source":source,"timestamp_verified":timestamp_verified}
        self._set_quote_values(symbol,bid,ask,stamp,source)
        if event_kind=="market_update":
            self.engine_status.setText("cTrader connected · receiving subsequent price updates")
        elif self.connected:
            self.engine_status.setText("cTrader connected · latest spot snapshots loaded")
        now=time.monotonic()
        if now-self.last_quote_persist.get(symbol,0)>=1.0:
            try:self.store.save_quote(symbol,bid,ask,stamp); self.last_quote_persist[symbol]=now
            except Exception as exc:self.log("ERROR","DATA",f"Could not persist quote: {exc}")
        if bid is not None and ask is not None:
            mid=(bid+ask)/2; points=self.price_points.setdefault(symbol,[]); points.append(mid)
            if len(points)>2000:del points[:-2000]
            if symbol not in self.session_baseline:self.session_baseline[symbol]=mid
            if symbol==self.chart_symbol and not self.chart_refresh_timer.isActive():self.chart_refresh_timer.start()
        if now-self.last_quote_log.get(symbol,0)>=10:
            self.log("DEBUG","QUOTE",f"{symbol} bid={bid} ask={ask} event={event_kind} source_ts={stamp}"); self.last_quote_log[symbol]=now
        self.refresh_feed_state()

    def change_chart_symbol(self,symbol):
        self.chart_symbol=symbol; self.refresh_price_chart()

    def refresh_price_chart(self):
        points=self.price_points.get(self.chart_symbol,[])
        self.axis_y.setLabelFormat("%.2f" if self.chart_symbol=="XAUUSD" else ("%.3f" if self.chart_symbol=="USDJPY" else "%.5f"))
        mode=self.chart_range.currentIndex() if hasattr(self,"chart_range") else 1
        limit={0:100,1:300,2:2000}.get(mode,300)
        visible=points[-limit:]
        self.price_series.clear()
        for i,price in enumerate(visible): self.price_series.append(i,price)
        if visible:
            low=min(visible); high=max(visible); spread=high-low
            pad=max(spread*.14,abs(high)*.000015,0.00001)
            self.axis_x.setRange(0,max(10,len(visible)-1)); self.axis_y.setRange(low-pad,high+pad)
            meta=self.quote_meta.get(self.chart_symbol,{})
            source=meta.get("source","LOCAL SAVE")
            stamp=meta.get("stamp",self.latest_quote_stamp.get(self.chart_symbol,""))
            age=self._quote_age(stamp) if stamp else "unknown age"
            meta_live=self.quote_meta.get(self.chart_symbol,{})
            live=False
            if self.connected and self.chart_symbol in self.last_market_update_received and time.monotonic()-self.last_market_update_received[self.chart_symbol]<90 and meta_live.get("timestamp_verified"):
                try:
                    qdt=datetime.fromisoformat(meta_live["stamp"].replace("Z","+00:00"))
                    if qdt.tzinfo is None:qdt=qdt.replace(tzinfo=timezone.utc)
                    live=max(0.0,(datetime.now(timezone.utc)-qdt.astimezone(timezone.utc)).total_seconds())<90
                except Exception:live=False
            self.price_chart.setTitle(f"{self.chart_symbol}  ·  {'LIVE PRICE UPDATES' if live else 'LAST KNOWN PRICE HISTORY'}")
            baseline=visible[0]; delta=visible[-1]-baseline
            pip_size=.01 if self.chart_symbol.endswith("JPY") or self.chart_symbol=="XAUUSD" else .0001
            units=delta/pip_size; unit="points" if self.chart_symbol=="XAUUSD" else "pips"
            self.pips_label.setText(f"CHANGE IN VIEW  {units:+.1f} {unit}")
            self.chart_status.setText(f"{len(visible)} saved samples  •  Latest quote {age} old  •  Source: {source}")
        else:
            self.price_chart.setTitle(f"{self.chart_symbol}  ·  WAITING FOR PRICE HISTORY")
            self.pips_label.setText("CHANGE IN VIEW  —")
            self.chart_status.setText("No saved quote samples are available for this instrument yet.")

    def open_data_folder(self):APP_DATA_DIR.mkdir(parents=True,exist_ok=True); QDesktopServices.openUrl(QUrl.fromLocalFile(str(APP_DATA_DIR)))

    def backup_data(self):
        backup_dir=APP_DATA_DIR/"exports"; backup_dir.mkdir(parents=True,exist_ok=True); path=backup_dir/f"MT5AutoTrader_backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}.zip"
        try:
            with zipfile.ZipFile(path,'w',zipfile.ZIP_DEFLATED) as z:
                if Path(self.store.path).exists():z.write(self.store.path,'trading_journal.db')
                z.writestr('settings.json',json.dumps({k:self.settings.value(k) for k in self.settings.allKeys()},indent=2,default=str))
                for item in (APP_DATA_DIR/"imports").glob('*'):
                    if item.is_file():z.write(item,f"imports/{item.name}")
                z.writestr('BACKUP_INFO.txt',f"VELA {APP_VERSION} backup\nCreated: {datetime.now().isoformat()}\nContains journal, saved quotes, imported CSVs and settings. API credentials remain in Windows Credential Manager and are not included.")
            self.log("INFO","BACKUP",f"Backup created: {path}"); QMessageBox.information(self,"Backup complete",f"Backup created successfully:\n\n{path}\n\nAPI credentials are not included.")
        except Exception as exc:QMessageBox.critical(self,"Backup failed",str(exc))

    def check_updates(self):
        self.update_btn.setEnabled(False); self.update_btn.setText("Checking…")
        try:
            result=check_for_update(APP_VERSION)
            if not result.get("configured"):QMessageBox.information(self,"Updates unavailable",result["message"])
            elif not result.get("available"):QMessageBox.information(self,"Up to date",f"{result['message']}\n\nInstalled: {APP_VERSION}\nLatest: {result['latest']}")
            else:
                answer=QMessageBox.question(self,"Install update",f"Version {result['latest']} is available.\n\nThe installer will be downloaded over HTTPS and checked against its SHA-256 digest. Your local trading data is stored separately. Install now?",QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No)
                if answer==QMessageBox.StandardButton.Yes:
                    installer=download_and_launch_update(result); self.log("INFO","UPDATE",f"Verified installer downloaded: {installer}"); QApplication.instance().quit()
        except Exception as exc:QMessageBox.warning(self,"Update failed",f"The update could not be checked or installed. Your current installation has not been replaced.\n\n{exc}"); self.log("ERROR","UPDATE",str(exc))
        finally:self.update_btn.setEnabled(True); self.update_btn.setText("Check updates")

    def update_risk_display(self,value):
        ceiling=value*.05; self.risk_value.setText(f"{ceiling:.2f}% maximum risk per trade")
        eff,reason=adaptive_risk_pct(ceiling,confidence=.72,volatility_ratio=1.0,recent_trade_returns=[])
        self.risk_preview.setText(f"MAXIMUM RISK  {ceiling:.2f}%   •   EXAMPLE SCALED RISK  {eff:.2f}%")
        self.risk_hint.setText(f"Illustrative rules-based scaling only: {reason}. Manual DEMO order ticket uses a separately entered broker volume and mandatory stop/target distances.")

    def log(self,level,category,message):
        self.store.log(level,category,message)
        if hasattr(self,"journal"):self.journal.appendPlainText(f"{level} | {category} | {message}")

    def refresh_log(self):
        try:
            with self.store.connect() as db:rows=db.execute("SELECT created_at,level,category,message FROM events ORDER BY id DESC LIMIT 300").fetchall()
            if hasattr(self,"journal"):self.journal.setPlainText("\n".join(" | ".join(map(str,row)) for row in rows))
        except Exception:pass

    def validate_risk(self):
        try:
            ceiling=self.risk_slider.value()*.05; settings=RiskSettings(ceiling,self.daily_loss.value(),self.max_positions.value(),self.max_trades.value()); settings.validate()
            self.settings.setValue("risk_slider",self.risk_slider.value()); self.settings.setValue("daily_loss",self.daily_loss.value()); self.settings.setValue("max_positions",self.max_positions.value()); self.settings.setValue("max_trades",self.max_trades.value())
            self.settings.setValue("timeframe_index",self.tf.currentIndex()); self.settings.setValue("watchlist_index",self.symbols.currentIndex())
            self.log("INFO","RISK",f"Validated settings: risk ceiling={ceiling:.2f}%, daily stop={settings.max_daily_loss_pct:.2f}%, max positions={settings.max_open_positions}, max trades={settings.max_trades_per_day}.")
            QMessageBox.information(self,"Settings saved",f"Risk ceiling (advisory): {ceiling:.2f}%\nDaily equity loss stop: {settings.max_daily_loss_pct:.2f}% (enforced by the automated DEMO engine)\nMaximum simultaneous positions: {settings.max_open_positions}\nMaximum trades per UTC day: {settings.max_trades_per_day}\n\nAutomated order volume remains a fixed number of cTrader units. The risk percentage is not converted into cash-risk-based volume sizing in this release.")
        except ValueError as e:QMessageBox.warning(self,"Invalid settings",str(e))

    def do_backtest(self):
        path,_=QFileDialog.getOpenFileName(self,"Select historical OHLC CSV","","CSV files (*.csv)")
        if not path:return
        try:
            source=Path(path); import_dir=APP_DATA_DIR/"imports"; import_dir.mkdir(parents=True,exist_ok=True); stored=import_dir/f"{datetime.now().strftime('%Y%m%d_%H%M%S')}_{source.name}"
            shutil.copy2(source,stored); result=run_backtest(str(stored),risk_pct=self.bt_risk.value()); self.store.save_backtest(self.symbol.currentText(),self.timeframe.currentText(),stored.name,result)
            pf="∞" if result['profit_factor']==float('inf') else f"{result['profit_factor']:.2f}"
            self.bt_output.setPlainText(f"SYMBOL: {self.symbol.currentText()} | TIMEFRAME: {self.timeframe.currentText()}\nTrades: {result['trades']}\nWin rate: {result['win_rate']:.1f}%\nNet P/L: {result['net_pnl']:.2f}\nFinal balance: {result['final_balance']:.2f}\nProfit factor: {pf}\nMax drawdown: {result['max_drawdown_pct']:.2f}%\n\n{result['warning']}\n\nResearch baseline only; transaction costs and live execution are not modelled.")
            self.log("INFO","BACKTEST",f"Backtest completed for {self.symbol.currentText()}: {result['trades']} closed trades.")
        except Exception as e:QMessageBox.critical(self,"Backtest failed",str(e)); self.log("ERROR","BACKTEST",str(e))

    def closeEvent(self,event):
        try:
            backup_dir=APP_DATA_DIR/"automatic_backups"; backup_dir.mkdir(parents=True,exist_ok=True); target=backup_dir/f"autosave_{datetime.now().strftime('%Y%m%d_%H%M%S')}.zip"
            with zipfile.ZipFile(target,'w',zipfile.ZIP_DEFLATED) as z:
                if Path(self.store.path).exists():z.write(self.store.path,'trading_journal.db')
                z.writestr('settings.json',json.dumps({k:self.settings.value(k) for k in self.settings.allKeys()},indent=2,default=str))
                for item in (APP_DATA_DIR/"imports").glob('*'):
                    if item.is_file():z.write(item,f"imports/{item.name}")
            old=sorted(backup_dir.glob('autosave_*.zip'),key=lambda p:p.stat().st_mtime,reverse=True)
            for item in old[10:]:item.unlink(missing_ok=True)
        except Exception as exc:
            try:self.store.log("WARNING","BACKUP",f"Automatic close backup failed: {exc}")
            except Exception:pass
        event.accept()

def main():
    app=QApplication(sys.argv); app.setApplicationName(APP_TITLE); app.setOrganizationName("MT5AutoTrader")
    win=MainWindow(); win.show(); sys.exit(app.exec())

if __name__=="__main__":main()
