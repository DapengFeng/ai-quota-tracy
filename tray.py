#!/usr/bin/python3
"""Entry point shared by the application menu and the source checkout."""

from ai_quota_tray.app import QuotaApp

if __name__ == "__main__":
    raise SystemExit(QuotaApp().run())
