# AI Quota Tray

[English](README.md) · [Windows](#windows) · [Ubuntu](#ubuntu) · [隐私与缓存](#隐私与缓存)

在 Windows 通知区域或 Ubuntu 顶栏查看 Codex 和 Antigravity（AGY）的剩余额度。一个图标每 4 秒切换一次服务，打开详情即可查看各模型组的额度和本地重置时间。

## 界面示例

下图使用同一组**虚构数据**。Windows 面板和 Ubuntu GTK 菜单分别在对应系统的独立演示窗口中渲染。模型组名称、额度和时间均为示例。

| Windows · 悬停或右键查看 | Ubuntu · 点击指示器查看 |
| :---: | :---: |
| <img src="docs/images/windows-panel-zh.png" alt="Windows 中文浅色面板，展示 Codex 两个额度周期和 Antigravity 两个模型组" width="320"> | <img src="docs/images/ubuntu-menu.png" alt="Ubuntu GTK 菜单，展示相同的四条剩余额度和重置时间" width="408"> |

下面两行是同一图标轮播时的两种状态。为了看清数字，图标示例使用了纯色背景。

| 服务 | Windows 托盘 | Ubuntu 顶栏 | 数字怎么读 |
| --- | :---: | :---: | --- |
| Codex | <img src="docs/images/windows-codex.png" width="52" alt="蓝色进度条上方显示 68"> | ![Codex 上行 68%，下行 84%](docs/images/ubuntu-codex.png) | 5 小时额度剩 **68%**，每周额度剩 **84%**。Windows 显示较低的 **68%**。Ubuntu 上行显示 5 小时额度，下行显示每周额度。 |
| Antigravity | <img src="docs/images/windows-agy.png" width="52" alt="绿色进度条上方显示 42"> | ![AGY 剩余 42%](docs/images/ubuntu-agy.png) | Alpha 和 Beta 的每周额度分别剩 **75%** 和 **42%**。两个系统都显示剩余比例较低的 **42%**。 |

## Windows

适用于 Windows 10 和 11。安装 Python 3.10 或更新版本，启用 Python 启动器或将 Python 加入 `PATH`。程序使用 Python 标准库，详情面板需要 Tk。

1. 登录需要监控的命令行客户端。Codex 需支持 `codex app-server`，Antigravity 需支持 `agy usage --json`。只安装其中一个也可以使用。
2. 双击 [Start.cmd](Start.cmd)。如果时钟旁边没有出现图标，请查看隐藏图标区域。
3. **悬停**打开圆角面板，当前应用保留键盘焦点。鼠标可以移入面板操作，离开图标和面板约 0.3 秒后自动收起。
4. **右键**点击图标可让面板保持打开，点击面板外或按 **Esc** 关闭。**左键**点击图标可手动切换服务。

点击**刷新**会直接更新面板。点击服务名可打开对应的桌面应用。**退出**只会关闭托盘程序。图标和面板跟随任务栏的深浅色设置与系统缩放。[查看英文深色面板](docs/images/windows-panel.png)。如果 Python 未安装 Tk，悬停会显示文字提示，右键会打开系统菜单。

### 运行、安装和更新

在仓库根目录打开 PowerShell。要查看控制台输出，运行 `python -E -s -B tray.py`。使用 Python 启动器时，可将 `python` 换成 `py -3`。从源码运行 `Start.cmd` 或 `tray.py` 不会更改登录自启动设置。

如需安装或更新，先退出托盘程序，运行以下命令，再从开始菜单打开 **AI Quota Tray**。

```powershell
python -E -s -B install.py
```

每次安装或更新时，脚本都会使用 Windows PowerShell 为当前用户创建开始菜单和登录自启动两个快捷方式。下次登录时，托盘程序会自动运行。

| 位置 | 内容 |
| --- | --- |
| `%LOCALAPPDATA%\Programs\ai-quota-tray` | 程序文件 |
| `%APPDATA%\Microsoft\Windows\Start Menu\Programs\AI Quota Tray.lnk` | 开始菜单快捷方式 |
| `%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\AI Quota Tray.lnk` | 登录自启动快捷方式 |
| `%LOCALAPPDATA%\ai-quota-tray` | 缓存和旧版本备份 |

如需**关闭登录自启动**，只删除 `Startup` 文件夹中的快捷方式。下次安装或更新会重新创建它。如需**卸载**，先退出托盘程序，再删除两个快捷方式和程序目录。缓存和备份可按需另行删除。

## Ubuntu

适用于 Ubuntu 24.04 和 GNOME 46。需要系统 Python 3.12、PyGObject、GTK 3、PangoCairo、PyCairo、libayatana-appindicator3 和 Ubuntu AppIndicators。登录需要监控的客户端，确认 Codex 支持 `codex app-server`，Antigravity 支持 `agy usage --json`。

在 GNOME 图形会话中，从仓库根目录运行以下命令即可试用，不会更改登录自启动设置。

```bash
/usr/bin/python3 -E -s -B tray.py
```

- 鼠标移到指示器上，滚动滚轮切换服务。点击指示器查看各组额度和重置时间，菜单打开时暂停轮播。
- 点击服务名打开对应的桌面应用。**Quit** 只关闭指示器。
- 可选的 GNOME 扩展会将指示器固定在右上角状态图标的最左侧。悬停暂停轮播，移开 4 秒后恢复。未启用扩展时，滚轮选中的服务会保留 9 秒。

### 安装和更新

先退出托盘程序，再从仓库根目录执行以下命令。每次安装或更新都会为当前用户复制应用、启动器和扩展，并注册登录自启动。脚本会输出旧版本备份位置，保留已有的 GNOME 扩展启用设置。

```bash
/usr/bin/python3 -E -s install.py
gtk-launch ai-quota-tray
```

如需**关闭登录自启动**，删除 `$XDG_CONFIG_HOME/autostart/ai-quota-tray.desktop` 链接（默认为 `~/.config/autostart/ai-quota-tray.desktop`），保留它指向的应用菜单入口。下次安装或更新会重新创建该链接。

### 可选的 GNOME 扩展

登录自启动不依赖此扩展。首次安装或更新扩展后，注销并重新登录。在仓库根目录读取项目自带的扩展标识，启用扩展并检查状态。

```bash
extension_id=$(/usr/bin/python3 -c 'import json, sys; print(json.load(sys.stdin)["uuid"])' < extension/metadata.json)
gnome-extensions enable "$extension_id"
gnome-extensions info "$extension_id"
```

### 在 Ubuntu 上卸载

退出托盘程序，删除上面的自启动链接。如果已启用扩展，先禁用它。然后在 `$XDG_DATA_HOME`（默认为 `~/.local/share`）下删除 `ai-quota-tray/` 和 `applications/ai-quota-tray.desktop`。在该目录的 `gnome-shell/extensions/` 下，只删除与本扩展标识同名的子目录。

## 刷新与显示

- 每 60 秒自动查询一次。打开面板或菜单时，如果距上次查询已有 10 秒，也会请求刷新。重复启动程序会通知已有实例刷新。
- 同一周期内有多个模型组时，取最低的有效剩余百分比。客户端只提供次数时，界面可以显示剩余次数。破折号表示没有可显示的单一数值。Windows 图标用省略号代替过长的次数，打开面板可查看详情。
- 查询失败时保留上次有效数据。到达重置时间后，对应数据失效。未提供重置时间时，最多保留 24 小时。

## 隐私与缓存

程序通过本机命令行客户端查询该客户端登录的账号。桌面应用可能使用另一个账号。托盘程序不读取凭据文件或聊天记录，命令行客户端可能需要联网查询额度。

本地缓存包含模型组名称、额度周期、剩余百分比或次数以及重置时间。缓存按服务保存，切换账号后，在下一次成功刷新前可能短暂显示上个账号的数据。

- Windows 缓存目录为 `%LOCALAPPDATA%\ai-quota-tray\cache`。
- Ubuntu 缓存目录为 `$XDG_CACHE_HOME/ai-quota-tray`，默认使用 `~/.cache/ai-quota-tray`。

分享示例时，建议使用虚构数据，只截取应用本身。避免在截图和问题报告中附上账号信息、桌面通知、终端输出或缓存文件。

## 开发检查

以下离线测试在仓库根目录运行。安装测试使用临时目录，平台专属测试只在对应系统运行。

**Windows**

```powershell
python -E -s -B -m unittest discover -s tests -v
```

**Ubuntu**

```bash
/usr/bin/python3 -E -s -B -m unittest discover -s tests -v
```

参见英文版的[提交前检查](README.md#development-checks)和[代码结构](README.md#code-overview)。
