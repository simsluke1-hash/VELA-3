"""VELA launcher with a frozen-build import self-test."""
import sys
from app.main import APP_TITLE, APP_VERSION, main

if __name__ == "__main__":
    if "--self-test" in sys.argv:
        # Importing app.main above verifies the package and its runtime imports.
        if APP_TITLE != "VELA" or APP_VERSION != "3.2.2":
            raise SystemExit(2)
        raise SystemExit(0)
    main()
