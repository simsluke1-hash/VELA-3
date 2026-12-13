from pathlib import Path

def test_app_is_a_regular_package_for_pyinstaller():
    root = Path(__file__).resolve().parents[1]
    assert (root / "app" / "__init__.py").is_file()
    assert (root / "app" / "main.py").is_file()
