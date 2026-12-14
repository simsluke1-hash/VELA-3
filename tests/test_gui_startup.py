"""Windows/CI smoke test for constructing the real Qt main window."""
import os

# Ensure CI can instantiate Qt widgets without an interactive desktop session.
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
pytest.importorskip("PySide6.QtWidgets")
from PySide6.QtWidgets import QApplication
from app.main import MainWindow


def test_main_window_builds_and_risk_preview_updates():
    app = QApplication.instance() or QApplication([])
    window = MainWindow()
    try:
        assert hasattr(window, "risk_preview")
        assert hasattr(window, "risk_hint")
        assert "MAXIMUM RISK" in window.risk_preview.text()

        # Exercise the saved/user slider path that previously crashed startup.
        window.risk_slider.setValue(6)
        assert "0.30%" in window.risk_preview.text()
        assert window.risk_hint.text()
    finally:
        window.close()
        app.processEvents()


def test_ai_intelligence_page_is_present_and_not_replaced_by_v4_placeholder():
    app = QApplication.instance() or QApplication([])
    window = MainWindow()
    try:
        labels = [button.text() for button in window.nav_buttons]
        assert any("AI Intelligence" in label for label in labels)
        assert hasattr(window, "ollama_page")
        assert window.stack.count() == len(window.nav_buttons)
        ai_index = next(i for i, label in enumerate(labels) if "AI Intelligence" in label)
        window.navigate(ai_index)
        assert window.page_title.text() == "AI Intelligence"
        assert hasattr(window, "ollama_connect_btn")
        assert hasattr(window, "ollama_model")
    finally:
        window.close()
        app.processEvents()
