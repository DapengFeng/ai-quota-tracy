# AI Quota Tray

[简体中文](README.zh-CN.md) · [Windows](#windows) · [Ubuntu](#ubuntu) · [Privacy](#privacy)

Check how much Codex and Antigravity (AGY) quota you have left without opening
either app. One indicator switches services every four seconds. Open it for
each model group's remaining quota and next reset in your local time.

## Examples

Both desktops show the same **fictional data**. The Windows panel and Ubuntu
GTK menu were rendered on their respective systems in isolated demo windows.
All values, group names and times are examples.

| Windows · Hover or right-click | Ubuntu · Click the indicator |
| :---: | :---: |
| <img src="docs/images/windows-panel.png" alt="Windows quota panel showing two Codex periods and two Antigravity groups" width="320"> | <img src="docs/images/ubuntu-menu.png" alt="Ubuntu GTK menu listing remaining quota and reset times for the same four entries" width="408"> |

The two rows below show successive views of the same indicator. The icons are
shown on a plain background for contrast.

| Service | Windows tray | Ubuntu panel | How to read it |
| --- | :---: | :---: | --- |
| Codex | <img src="docs/images/windows-codex.png" width="52" alt="68 above a blue bar"> | ![Codex with 68% above 84%](docs/images/ubuntu-codex.png) | The five-hour quota has **68%** left and the weekly quota has **84%** left. Windows shows **68%**. Ubuntu stacks the five-hour value above the weekly one. |
| Antigravity | <img src="docs/images/windows-agy.png" width="52" alt="42 above a green bar"> | ![AGY with 42% remaining](docs/images/ubuntu-agy.png) | Alpha has **75%** left for the week and Beta has **42%**. Both indicators show the lower group's percentage, **42%**. |

## Windows

**Windows 10 or 11** with Python 3.10 or newer. Enable the Python launcher
or add Python to `PATH`. The tray uses the standard library, including Tk for
the details panel.

1. Sign in to the local clients you use. Codex needs `codex app-server` and
   Antigravity needs `agy usage --json`. Either service can work on its own.
2. Double-click [Start.cmd](Start.cmd). If the icon is hidden, open the
   overflow menu beside the clock.
3. **Hover** to preview quotas without moving keyboard focus. Move the pointer
   onto the panel to use it. It closes about 0.3 seconds after you leave both
   the icon and the panel.
4. **Right-click** the icon to keep the panel open. Click elsewhere or press
   **Esc** to dismiss it. **Left-click** the icon to switch services.

Select **Refresh** to update the open panel, a service name to launch its
desktop app, or **Quit** to close only the tray. The tray follows the taskbar
theme and scaling. [See the light panel in Chinese](docs/images/windows-panel-zh.png).
Without Tk, Windows uses a text tooltip and a native menu.

### Run or install

Run commands from the repository root in PowerShell. Substitute `py -3` for
`python` if you use the Python launcher. To run with a console, use
`python -E -s -B tray.py`. Running `Start.cmd` or `tray.py` from source
leaves sign-in settings unchanged.

For optional installation or an update, quit the tray and run the following
command. Then open **AI Quota Tray** from the Start menu.

```powershell
python -E -s -B install.py
```

Each install or update uses Windows PowerShell to create two shortcuts for
the current user. The Startup shortcut starts the tray when you sign in.

| Location | Contents |
| --- | --- |
| `%LOCALAPPDATA%\Programs\ai-quota-tray` | Installed application |
| `%APPDATA%\Microsoft\Windows\Start Menu\Programs\AI Quota Tray.lnk` | Start menu shortcut |
| `%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\AI Quota Tray.lnk` | Startup shortcut |
| `%LOCALAPPDATA%\ai-quota-tray` | Cache and previous installation backups |

To **stop launching at sign-in**, delete only the Startup shortcut. The next
install or update recreates it. To **uninstall**, quit the tray and remove
both shortcuts and the installed application. Keep or remove the cache and
backups as needed.

## Ubuntu

**Ubuntu 24.04 with GNOME 46** uses the system Python 3.12, PyGObject, GTK 3,
PangoCairo, PyCairo, libayatana-appindicator3 and Ubuntu AppIndicators.
Sign in to the local clients you use. Codex needs `codex app-server` and
Antigravity needs `agy usage --json`.

From the repository root in a graphical GNOME session, run the tray directly
without changing login settings.

```bash
/usr/bin/python3 -E -s -B tray.py
```

- Scroll over the indicator in either direction to switch services. Click
  to see every group and reset time. Opening the menu pauses rotation.
- Select a service name to open its desktop app. **Quit** closes only the tray.
- The optional GNOME extension keeps the indicator at the left edge of the
  status icons and pauses rotation on hover. Rotation resumes four seconds
  after the pointer leaves. Without the extension, scrolling holds the
  selected service for nine seconds.

### Install or update

Quit the running tray first. Each install or update copies the application,
launcher and extension for the current user and registers the tray to start
at login. The installer reports the backup location and leaves the list of
enabled GNOME extensions unchanged.

```bash
/usr/bin/python3 -E -s install.py
gtk-launch ai-quota-tray
```

To **stop launching at login**, remove the link
`$XDG_CONFIG_HOME/autostart/ai-quota-tray.desktop`
(default `~/.config/autostart/ai-quota-tray.desktop`). Keep the application
menu entry it points to. The next install or update recreates the link.

### Optional GNOME extension

The tray starts at login independently of the extension.
After first installing or updating the extension, log out and back in.
From the repository root, read its ID from the bundled metadata, enable it
and check its status.

```bash
extension_id=$(/usr/bin/python3 -c 'import json, sys; print(json.load(sys.stdin)["uuid"])' < extension/metadata.json)
gnome-extensions enable "$extension_id"
gnome-extensions info "$extension_id"
```

### Uninstall on Ubuntu

Quit the tray and remove the autostart link above. Disable the extension if
enabled. Under `$XDG_DATA_HOME` (default `~/.local/share`), remove
`ai-quota-tray/` and `applications/ai-quota-tray.desktop`. In
`gnome-shell/extensions/`, remove only the subfolder named after this
extension's ID.

## Refresh and display

- The tray checks every 60 seconds. Opening the panel or menu requests a
  refresh if at least 10 seconds have passed since the last query. Starting
  the tray again asks the running instance to refresh.
- For each period, the indicator shows the lowest active percentage among
  model groups. Counts can appear when a client reports units instead of a
  percentage. A dash means there is no single value to show. Windows uses
  an ellipsis for long counts. Open the panel to see the individual entries.
- A failed query leaves the last valid values in place. Each entry expires
  at its reset time, or after 24 hours if the client supplies no reset time.

## Privacy

The tray asks each local CLI for the account signed in there. A desktop app
may use a different account. The tray does not read credential files or chat
history. The clients may contact their services to retrieve quotas.

The local cache contains group names, periods, remaining percentages or
counts, and reset times. It is stored per service, so after switching accounts
you may briefly see the previous account's values until a successful refresh.

- Windows stores snapshots in `%LOCALAPPDATA%\ai-quota-tray\cache`.
- Ubuntu uses `$XDG_CACHE_HOME/ai-quota-tray`, defaulting to
  `~/.cache/ai-quota-tray`.

When sharing an example, use fictional data and capture only the application.
Leave account details, desktop notifications, terminal output and cache files
out of screenshots and bug reports.

## Development checks

Run the offline tests from the repository root. Installation tests use
temporary directories. Platform-specific tests run on their respective OS.

**Windows**

```powershell
python -E -s -B -m unittest discover -s tests -v
```

**Ubuntu**

```bash
/usr/bin/python3 -E -s -B -m unittest discover -s tests -v
```

Install `pre-commit` and run the following commands from the repository root
to enable the formatting, linting and conventional commit checks.

```bash
pre-commit install --hook-type pre-commit --hook-type commit-msg
pre-commit run --all-files
```

## Code overview

| File | Purpose |
| --- | --- |
| `tray.py`, `ai_quota_tray/monitor.py` | Platform selection, background queries and refresh scheduling |
| `ai_quota_tray/windows.py`, `win32.py`, `windows_icon.py`, `windows_panel.py` | Windows notification area, native menu, numeric icons and quota panel |
| `ai_quota_tray/app.py` | GTK startup, single-instance handling and D-Bus events |
| `ai_quota_tray/providers.py` | Quota queries and parsing for Codex `account/rateLimits/read` and AGY `usage --json` |
| `ai_quota_tray/models.py`, `ai_quota_tray/cache.py` | Quota types, reset times, cache storage and expiration |
| `ai_quota_tray/presentation.py`, `ai_quota_tray/menu.py` | Shared panel and menu text, and desktop app launchers |
| `ai_quota_tray/carousel.py` | Rotation timing, scroll debouncing and pauses for hover and menu events |
| `ai_quota_tray/indicator.py`, `ai_quota_tray/rendering.py` | Ayatana bindings, icon rendering and fallback animations |
| `extension/` | GNOME 46 hover events and compositor animations lasting 680 ms for automatic transitions and 240 ms for scrolling |
| `tests/` | Offline tests with temporary files and mock CLI responses |
