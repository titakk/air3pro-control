# air3pro-control

[中文说明](#中文说明) | [English](#english)

---

## 中文说明

> **免责声明**：本项目为非官方开源工具，与 vivo 无关，仅用于个人设备互操作性与学习交流，不用于任何商业用途。

轻量级、零第三方依赖的 **vivo TWS Air3 Pro (`DPD2431A`)** 控制工具，基于蓝牙经典 RFCOMM（Compact GAIA 私有通道）通信。

### 功能特性

- **Windows 任务栏托盘小组件**（`tray_widget.py` + 静默启动 `启动托盘小组件.vbs`）
  - 左键点击托盘图标弹出迷你悬浮卡片：左右耳与充电盒电量、佩戴状态、降噪模式（降噪 / 关闭 / 通透）+ 4 档降噪深度 / 通透人声增强、5 档 EQ 音效、游戏低延迟、空间音频、佩戴检测、只读已配对设备状态。
  - 右键点击托盘图标可直接快速切换降噪模式。
  - 纯 Python 标准库（`ctypes` + `tkinter`），无需安装任何第三方包，8 秒空闲自动释放蓝牙通道。
- **Windows 命令行工具**（`cli.py`）
  - 支持 `devices` / `status` / `battery` / `anc` / `eq` / `game` / `spatial` / `wear` / `dual`（只读）/ `find`，并支持 `--json` 输出。
- **Android 桌面小组件 & 快捷面板磁贴**（`android/`）
  - 纯 Java 实现（`minSdk 31`, `targetSdk 35`），无需 Gradle 或 AndroidX，直接通过 JDK + Android SDK 编译。
  - 桌面小组件：半透明圆角卡片，显示电量与连接设备摘要，一键切换降噪 / 关闭 / 通透及降噪深度。
  - 控制中心磁贴（`Air3 Pro 降噪`）：下拉即可查看电量并点击循环切换降噪模式。
  - 连接设备列表仅做只读状态显示，不在软件内修改连接表。

### 使用方法

#### Windows
```powershell
# 双击或运行 VBS 静默启动任务栏托盘小组件
.\启动托盘小组件.vbs

# 或使用命令行
python cli.py status
python cli.py anc on --level deep
```

#### Android（从源码构建 APK）
需要 JDK 17 与 Android SDK（`platforms\android-35`、`build-tools\35.0.0`）：
```powershell
powershell -ExecutionPolicy Bypass -File android\build_apk.ps1
```
安装到手机：
```powershell
adb install -r --user 0 android\vivo-tws-widget.apk
```

#### 运行单元测试
```powershell
python -m unittest discover -s tests -v
```

---

## English

> **Disclaimer**: Unofficial open-source project. Not affiliated with, endorsed by, or sponsored by vivo. For personal interoperability and learning purposes only.

Lightweight, zero-dependency control tools for **vivo TWS Air3 Pro (`DPD2431A`)** over Bluetooth Classic RFCOMM (Compact GAIA protocol).

### Features

- **Windows System Tray Widget** (`tray_widget.py` + silent `启动托盘小组件.vbs`)
  - Left-click tray icon for a compact taskbar flyout (battery, wear state, ANC mode + 4 depth levels / vocal transparency, 5 EQ presets, game low-latency, spatial audio, wear detection, read-only paired devices list).
  - Right-click tray icon for quick ANC mode switching.
  - Pure Python standard library (`ctypes` + `tkinter`), zero third-party packages, 8-second idle RFCOMM auto-release.
- **Windows CLI** (`cli.py`)
  - `python cli.py devices` / `status` / `battery` / `anc` / `eq` / `game` / `spatial` / `wear` / `dual` (read-only) / `find`, with `--json` output support.
- **Android Home-Screen Widget & Quick Settings Tile** (`android/`)
  - Pure Java (`minSdk 31`, `targetSdk 35`), no Gradle or AndroidX required.
  - Translucent rounded home-screen widget showing battery and one-tap ANC / Off / Transparency controls.
  - Quick Settings Tile (`Air3 Pro 降噪`) to view battery and cycle ANC modes from the notification shade.
  - Read-only display of connected devices (`0x0249`).

### Usage

#### Windows
```powershell
# Launch silent taskbar tray widget
.\启动托盘小组件.vbs

# Or run CLI
python cli.py status
python cli.py anc on --level deep
```

#### Android (build APK from source)
Requires JDK 17 and Android SDK (`platforms\android-35`, `build-tools\35.0.0`):
```powershell
powershell -ExecutionPolicy Bypass -File android\build_apk.ps1
```
Install on your phone:
```powershell
adb install -r --user 0 android\vivo-tws-widget.apk
```

#### Run Unit Tests
```powershell
python -m unittest discover -s tests -v
```

---

## Protocol Documentation & Credits / 协议文档与致谢

See [PROTOCOL.md](PROTOCOL.md) for the verified wire protocol summary.

Protocol framing and initial command references are informed by public open-source interoperability research:
- [Zhaoyi-ya/TWS-Pods-PC](https://github.com/Zhaoyi-ya/TWS-Pods-PC) (GPL-3.0)
- [FxRayHughes/vivopods-mac](https://github.com/FxRayHughes/vivopods-mac) (GPL-3.0)

## License / 开源协议

GNU General Public License v3.0 only (`GPL-3.0-only`). See [LICENSE](LICENSE).
