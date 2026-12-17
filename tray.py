#!/usr/bin/python3
"""Entry point shared by the application menu and the source checkout."""

import sys

if sys.platform == "win32":
    from ai_quota_tray.windows import WindowsApp as QuotaApp
else:
    from ai_quota_tray.app import QuotaApp

if __name__ == "__main__":
    raise SystemExit(QuotaApp().run())
