# VELA 3 recovery baseline

This repository is based on the user's last-known-working MT5 Auto Trader 1.4.2 source archive.

## Preservation rules
- The application source, dependencies, directory structure, tests, PyInstaller command, Inno Setup script, executable name (`MT5AutoTrader.exe`), installer filename (`MT5AutoTrader-Setup.exe`), and installed data directory are retained.
- The redundant nested `MT5_Auto_Trader_GitHub_Initial_Repository` copy was excluded; the top-level 1.4.2 project is the canonical project.
- The GitHub Actions workflow was changed only for workflow/release display naming and default release version. Its build/test/package steps are preserved.
- The updater release target is set to `simsluke1-hash/VELA-3`. If the actual repository owner/name differs, update `updates/update_config.json` before publishing releases.
- No new trading features or application architecture changes are included.

## Build
Run `.github/workflows/windows-release.yml` manually with version `3.0.0`. The workflow runs the existing pytest suite, creates the same PyInstaller onedir build, builds the Inno Setup installer, generates a SHA-256 installer digest, and publishes a GitHub release.

## Compatibility
The internal executable and install identity remain `MT5AutoTrader` intentionally. Renaming those now could break upgrades and the existing updater's restart path. Rebranding can be done separately after the recovered build is reproduced successfully.
