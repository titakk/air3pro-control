# air3pro-control

> **Disclaimer**: Unofficial open-source project. Not affiliated with, endorsed by, or sponsored by vivo. For personal interoperability and learning purposes only.

Lightweight, zero-dependency control tools for **vivo TWS Air3 Pro (`DPD2431A`)** over Bluetooth Classic RFCOMM (Compact GAIA protocol).

## Features

- **Windows System Tray Widget** (`tray_widget.py` + silent `启动托盘小组件.vbs`)
  - Left-click tray icon for compact taskbar flyout (battery, wear state, ANC mode + 4 depth levels / vocal transparency, EQ presets, game low-latency, spatial audio, wear detection, read-only paired devices list).
  - Right-click tray icon for quick ANC mode switching.
  - Pure Python standard library (`ctypes` + `tkinter`), zero third-party packages.
- **Windows CLI** (`cli.py`)
  - `python cli.py devices` / `status` / `battery` / `anc` / `eq` / `game` / `spatial` / `wear` / `dual` / `find`.
  - Supports `--json` output.
- **Android Home-Screen Widget & Quick Settings Tile** (`android/`)
  - Pure Java (`minSdk 31`, `targetSdk 35`), no Gradle or AndroidX required.
  - Translucent rounded home-screen widget showing battery and one-tap ANC / Off / Transparency controls.
  - Quick Settings Tile (`Air3 Pro 降噪`) to view battery and cycle ANC modes from the notification shade.
  - Read-only display of connected devices (`0x0249`).

## Usage

### Windows
```powershell
# Launch silent taskbar tray widget
.\启动托盘小组件.vbs

# Or run CLI
python cli.py status
python cli.py anc on --level deep
```

### Android (build APK from source)
Requires JDK 17 and Android SDK (`platforms\android-35`, `build-tools\35.0.0`):
```powershell
powershell -ExecutionPolicy Bypass -File android\build_apk.ps1
```
Install on your phone:
```powershell
adb install -r --user 0 android\vivo-tws-widget.apk
```

### Run Unit Tests
```powershell
python -m unittest discover -s tests -v
```

## Protocol Documentation & Credits

See [PROTOCOL.md](PROTOCOL.md) for the verified wire protocol summary.

Protocol framing and initial command references are informed by public open-source interoperability research:
- [Zhaoyi-ya/TWS-Pods-PC](https://github.com/Zhaoyi-ya/TWS-Pods-PC) (GPL-3.0)
- [FxRayHughes/vivopods-mac](https://github.com/FxRayHughes/vivopods-mac) (GPL-3.0)

## License

GNU General Public License v3.0 only (`GPL-3.0-only`). See [LICENSE](LICENSE).
