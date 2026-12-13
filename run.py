"""VELA launcher with a file-based frozen-build diagnostic self-test."""
from __future__ import annotations

import sys
import tempfile
import traceback
from pathlib import Path


def _write_self_test_log(message: str) -> None:
    log_path = Path(tempfile.gettempdir()) / "VELA-self-test.log"
    log_path.write_text(message, encoding="utf-8")


def _load_application():
    from app.main import APP_TITLE, APP_VERSION, main
    return APP_TITLE, APP_VERSION, main


if __name__ == "__main__":
    if "--self-test" in sys.argv:
        try:
            title, version, _main = _load_application()
            if title != "VELA":
                raise RuntimeError(f"Unexpected application title: {title!r}")
            if version != "3.2.1":
                raise RuntimeError(
                    f"Unexpected application version: {version!r}; expected 3.2.1"
                )
            _write_self_test_log(
                f"PASS: imported app.main; title={title}; version={version}"
            )
            raise SystemExit(0)
        except BaseException as exc:
            detail = "VELA frozen self-test FAILED\n" + "".join(
                traceback.format_exception(type(exc), exc, exc.__traceback__)
            )
            try:
                _write_self_test_log(detail)
            finally:
                raise SystemExit(1)

    title, version, main = _load_application()
    main()
