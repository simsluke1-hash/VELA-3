from pathlib import Path

ROOT = Path(__file__).parents[1]


def test_vela_branding_and_release_artifact_are_aligned():
    main = (ROOT / "app" / "main.py").read_text(encoding="utf-8")
    workflow = (ROOT / ".github" / "workflows" / "windows-release.yml").read_text(encoding="utf-8")
    installer = (ROOT / "installer.iss").read_text(encoding="utf-8")

    assert 'APP_TITLE = "VELA"' in main
    assert 'APP_VERSION = "3.2.3"' in main
    assert 'OutputBaseFilename=VELA-Setup' in installer
    assert 'dist/VELA-Setup.exe' in workflow
    assert 'releases/latest/download/VELA-Setup.exe' in workflow


def test_upgrade_keeps_existing_user_identity_and_data_paths():
    main = (ROOT / "app" / "main.py").read_text(encoding="utf-8")
    store = (ROOT / "data" / "store.py").read_text(encoding="utf-8")
    updater = (ROOT / "app" / "update.py").read_text(encoding="utf-8")
    installer = (ROOT / "installer.iss").read_text(encoding="utf-8")

    assert 'QSettings("MT5AutoTrader","MT5AutoTrader")' in main
    assert 'set_password("MT5AutoTrader"' in main
    assert "/ 'MT5AutoTrader'" in store
    assert 'DefaultDirName={localappdata}\\Programs\\MT5AutoTrader' in installer
    assert '"MT5AutoTrader.exe"' in updater
    assert 'target_dir / "VELA-Setup.exe"' in updater


def test_windows_file_properties_match_release_version():
    version_info = (ROOT / "version_info.txt").read_text(encoding="utf-8")

    assert "filevers=(3,2,3,0), prodvers=(3,2,3,0)" in version_info
    assert "FileVersion','3.2.3'" in version_info
    assert "ProductVersion','3.2.3'" in version_info
