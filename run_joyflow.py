"""Entry point used by PyInstaller (keeps the package importable in dev)."""

from joyflow.__main__ import main

if __name__ == "__main__":
    raise SystemExit(main())
