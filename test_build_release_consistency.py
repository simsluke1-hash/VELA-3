from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

def test_release_version_is_consistent_across_application_installer_and_file_metadata():
    main = (ROOT / "app" / "main.py").read_text(encoding="utf-8")
    installer = (ROOT / "installer.iss").read_text(encoding="utf-8")
    version_info = (ROOT / "version_info.txt").read_text(encoding="utf-8")
    assert 'APP_VERSION = "3.2.3"' in main
    assert '#define MyAppVersion "3.2.3"' in installer
    assert "filevers=(3,2,3,0), prodvers=(3,2,3,0)" in version_info

def test_windows_workflow_cleans_output_and_runs_frozen_self_test():
    workflow = (ROOT / ".github" / "workflows" / "windows-release.yml").read_text(encoding="utf-8")
    assert 'Remove-Item dist -Recurse -Force' in workflow
    assert '--collect-all app' in workflow
    assert 'VELA-self-test.log' in workflow
    assert '3.2.3' in workflow
    assert 'MT5AutoTrader.exe" --self-test' in workflow
    assert 'dist/VELA-Setup.exe' in workflow
