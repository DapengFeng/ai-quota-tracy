# AI Quota Tray

AI Quota Tray shows your remaining Codex and Antigravity (AGY) quotas in a single
panel indicator on Ubuntu 24.04 with GNOME 46. Each service reports usage for the
account signed in to its local CLI, even if the desktop app uses another account.

## Using the indicator

- The indicator switches services every 4 seconds. Scroll in either direction to
  switch manually. Opening the menu pauses rotation.
- The GNOME extension keeps the indicator at the left edge of the status icons
  in the top-right corner, even when new icons appear. Hover to pause rotation.
  It resumes 4 seconds after the pointer leaves. Without the extension, scrolling
  keeps the selected service visible for 9 seconds.
- A weekly quota appears on one line. When a 5-hour quota is available, it
  appears above the weekly quota. For each period, the indicator shows the lowest
  remaining percentage across model groups. Open the menu to see each group and
  its reset time in your local time zone.
- Quotas refresh every 60 seconds and when you open the menu at least 10 seconds
  after the last query. If a query fails, the indicator keeps the last valid
  results. Entries expire at their reset time or after 24 hours if no reset time
  is available.
- Click a service name to open its desktop app. **Quit** closes only the
  indicator. To reopen it, select **AI Quota Tray** in Ubuntu's applications menu.

## Installation and updates

Use the system Python 3.12 with PyGObject, GTK 3, PangoCairo, PyCairo,
libayatana-appindicator3 and Ubuntu AppIndicators. The local clients must support
`codex app-server` and `agy usage --json`.

Run the offline tests and installer from the repository root.

```bash
/usr/bin/python3 -E -s -B -m unittest discover -s tests -v
/usr/bin/python3 -E -s install.py
```

The installer updates the app, launcher and extension for the current user only.
It prints the backup location for previous versions and leaves the existing
autostart link and GNOME's list of enabled extensions unchanged.

After an update, choose **Quit** from the indicator menu and relaunch the app.

```bash
gtk-launch ai-quota-tray
```

### First-time setup

On a new machine, enable login autostart and the GNOME extension separately.
GNOME 46 discovers new extensions at login. After installing the extension for
the first time or changing its code, log out of Ubuntu and back in. Then enable
the extension and check its status.

```bash
gnome-extensions enable ai-quota-hover@jarvis.local
gnome-extensions info ai-quota-hover@jarvis.local
```

### Running from source

Quit the installed instance, then run `/usr/bin/python3 -E -s -B tray.py` from
the repository root. Only one instance runs per user session. Launching the app
again activates the running instance and requests a refresh.

### Development checks

Install `pre-commit` and run the following commands from the repository root
to enable the formatting, linting and conventional commit checks.

```bash
pre-commit install --hook-type pre-commit --hook-type commit-msg
pre-commit run --all-files
```

## Code overview

| File | Purpose |
| --- | --- |
| `tray.py`, `ai_quota_tray/app.py` | Startup, single-instance handling, background refreshes and D-Bus events |
| `ai_quota_tray/providers.py` | Quota queries and parsing for Codex `account/rateLimits/read` and AGY `usage --json` |
| `ai_quota_tray/models.py`, `ai_quota_tray/cache.py` | Quota types, reset times, cache storage and expiration |
| `ai_quota_tray/presentation.py`, `ai_quota_tray/menu.py` | Shared panel and menu text, and desktop app launchers |
| `ai_quota_tray/carousel.py` | Rotation timing, scroll debouncing and pauses for hover and menu events |
| `ai_quota_tray/indicator.py`, `ai_quota_tray/rendering.py` | Ayatana bindings, icon rendering and fallback animations |
| `extension/` | GNOME 46 hover events and compositor animations lasting 680 ms for automatic transitions and 240 ms for scrolling |
| `tests/` | Offline tests with temporary files and mock CLI responses |
