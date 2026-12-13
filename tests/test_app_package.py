from pathlib import Path


def test_demo_engine_modules_required_by_app_are_packaged():
    root = Path(__file__).resolve().parents[1]
    assert (root / "engine" / "auto_demo.py").is_file()
    assert (root / "engine" / "demo_execution.py").is_file()
