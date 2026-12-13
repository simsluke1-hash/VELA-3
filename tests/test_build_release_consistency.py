from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_release_version_is_consistent_across_application_installer_and_file_metadata():
    main = (ROOT / "app" / "main.py").read_text(encoding="utf-8")
    launcher = (ROOT / "run.py").read_text(encoding="utf-8")
    installer = (ROOT / "installer.iss").read_text(encoding="utf-8")
    version_info = (ROOT / "version_info.txt").read_text(encoding="utf-8")
    assert 'APP_TITLE = "VELA"' in main
    assert 'APP_VERSION = "3.2.1"' in main
    assert 'from app.main import APP_TITLE, APP_VERSION, main' in launcher
    assert '#define MyAppVersion "3.2.1"' in installer
    assert "filevers=(3,2,1,0), prodvers=(3,2,1,0)" in version_info
    assert "FileVersion','3.2.1'" in version_info
    assert "ProductVersion','3.2.1'" in version_info


def test_packaged_entrypoint_targets_demo_capable_app_and_runs_self_test():
    main = (ROOT / "app" / "main.py").read_text(encoding="utf-8")
    launcher = (ROOT / "run.py").read_text(encoding="utf-8")
    assert "cTrader DEMO execution only" in main
    assert "user-armed automated strategy execution" in main
    assert "--self-test" in launcher
    assert "VELA-self-test.log" in launcher


def test_windows_workflow_builds_and_tests_the_frozen_app():
    workflow = (ROOT / ".github" / "workflows" / "windows-release.yml").read_text(encoding="utf-8")
    assert "python -m pytest tests -q" in workflow
    assert "--collect-submodules engine" in workflow
    assert "MT5AutoTrader.exe" in workflow
    assert "Start-Process" in workflow
    assert "dist/VELA-Setup.exe" in workflow
