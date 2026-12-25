"""Ultra-lightweight Windows System Tray Widget for vivo TWS Air3 Pro.

Zero third-party dependencies: Win32 Shell_NotifyIconW + tkinter taskbar flyout.
"""

from __future__ import annotations

import ctypes
import ctypes.wintypes as w
import queue
import struct
import threading
import time
import tkinter as tk
import zlib
from pathlib import Path
from typing import Any, Callable, Optional

from vivo_tws import (
    AncLevel,
    DeviceStatus,
    EqPreset,
    NoiseMode,
    VivoTwsClient,
    get_local_bluetooth_mac,
)

_DIR = Path(__file__).resolve().parent
_ICON_PATH = _DIR / "tray_icon.ico"

# Win32 Constants
WM_USER = 0x0400
WM_TRAY = WM_USER + 20
WM_DESTROY = 0x0002
WM_COMMAND = 0x0111
WM_LBUTTONUP = 0x0202
WM_RBUTTONUP = 0x0205

NIM_ADD = 0x00000000
NIM_MODIFY = 0x00000001
NIM_DELETE = 0x00000002
NIF_MESSAGE = 0x00000001
NIF_ICON = 0x00000002
NIF_TIP = 0x00000004

IMAGE_ICON = 1
LR_LOADFROMFILE = 0x0010
IDI_APPLICATION = 32512
TPM_RIGHTALIGN = 0x0008
TPM_BOTTOMALIGN = 0x0020
TPM_RETURNCMD = 0x0100
SPI_GETWORKAREA = 0x0030
MF_STRING = 0x0000
MF_SEPARATOR = 0x0800

CMD_OPEN = 1001
CMD_ANC_ON = 1002
CMD_ANC_TRANS = 1003
CMD_ANC_OFF = 1004
CMD_REFRESH = 1005
CMD_EXIT = 1006


def ensure_tray_icon(path: Path = _ICON_PATH) -> Path:
    """Generate a crisp 32x32 PNG-in-ICO file if not already present."""
    if path.is_file():
        return path
    size = 32
    rows = bytearray()
    cx = cy = (size - 1) / 2.0
    for y in range(size):
        rows.append(0)  # PNG filter type 0
        for x in range(size):
            dx, dy = x - cx, y - cy
            r2 = dx * dx + dy * dy
            if r2 <= 14.5 * 14.5:
                # Draw a stylized white 'V' earbud mark inside #3B66F5 circle
                in_left_leg = abs((y - 9) * 0.45 - (x - 9.5)) < 1.7 and 9 <= y <= 23
                in_right_leg = abs((y - 9) * 0.45 + (x - 21.5)) < 1.7 and 9 <= y <= 23
                if in_left_leg or in_right_leg:
                    rows.extend((255, 255, 255, 255))
                else:
                    rows.extend((59, 102, 245, 255))
            else:
                rows.extend((0, 0, 0, 0))

    def _chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)
    png = b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr) + _chunk(b"IDAT", zlib.compress(bytes(rows))) + _chunk(b"IEND", b"")
    ico_hdr = struct.pack("<HHH", 0, 1, 1)
    ico_dir = struct.pack("<BBBBHHII", size, size, 0, 0, 1, 32, len(png), 22)
    path.write_bytes(ico_hdr + ico_dir + png)
    return path


class _SessionWorker:
    """Single-thread RFCOMM worker with 8s idle-timeout pooling + 1 auto-retry."""

    def __init__(self, idle_sec: float = 8.0) -> None:
        self._idle_sec = idle_sec
        self._q: queue.Queue = queue.Queue()
        self._client: Optional[VivoTwsClient] = None
        self._last_used = 0.0
        self._stop = False
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def submit(self, fn: Callable[[VivoTwsClient], Any], cb: Callable[[Any, Optional[Exception]], None]) -> None:
        self._q.put((fn, cb))

    def stop(self) -> None:
        self._stop = True
        self._q.put(None)

    def _drop(self) -> None:
        if self._client is not None:
            try:
                self._client.close()
            except Exception:
                pass
            self._client = None

    def _loop(self) -> None:
        while not self._stop:
            try:
                item = self._q.get(timeout=0.5)
            except queue.Empty:
                if self._client is not None and (time.monotonic() - self._last_used) >= self._idle_sec:
                    self._drop()
                continue

            if item is None:
                self._drop()
                break

            fn, cb = item
            result = None
            err: Optional[Exception] = None
            for attempt in range(2):
                try:
                    if self._client is None:
                        self._client = VivoTwsClient()
                        self._client.connect()
                    result = fn(self._client)
                    self._last_used = time.monotonic()
                    err = None
                    break
                except (ConnectionError, OSError, TimeoutError, RuntimeError) as exc:
                    err = exc
                    self._drop()
                    if attempt == 0 and not isinstance(exc, RuntimeError):
                        time.sleep(0.35)
                        continue
                    break
                except Exception as exc:
                    err = exc
                    break
            cb(result, err)


_WNDPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t, ctypes.c_ssize_t)


class _WNDCLASSW(ctypes.Structure):
    _fields_ = [
        ("style", ctypes.c_uint),
        ("lpfnWndProc", _WNDPROC),
        ("cbClsExtra", ctypes.c_int),
        ("cbWndExtra", ctypes.c_int),
        ("hInstance", ctypes.c_void_p),
        ("hIcon", ctypes.c_void_p),
        ("hCursor", ctypes.c_void_p),
        ("hbrBackground", ctypes.c_void_p),
        ("lpszMenuName", ctypes.c_wchar_p),
        ("lpszClassName", ctypes.c_wchar_p),
    ]


class _NOTIFYICONDATAW(ctypes.Structure):
    _fields_ = [
        ("cbSize", w.DWORD),
        ("hWnd", ctypes.c_void_p),
        ("uID", ctypes.c_uint),
        ("uFlags", ctypes.c_uint),
        ("uCallbackMessage", ctypes.c_uint),
        ("hIcon", ctypes.c_void_p),
        ("szTip", ctypes.c_wchar * 128),
        ("dwState", w.DWORD),
        ("dwStateMask", w.DWORD),
        ("szInfo", ctypes.c_wchar * 256),
        ("uTimeoutOrVersion", ctypes.c_uint),
        ("szInfoTitle", ctypes.c_wchar * 64),
        ("dwInfoFlags", w.DWORD),
    ]


class _Win32Tray:
    """Native Windows notification area icon + right-click context menu."""

    def __init__(self, icon_path: Path, on_left_click, on_menu_cmd) -> None:
        self._icon_path = icon_path
        self._on_left_click = on_left_click
        self._on_menu_cmd = on_menu_cmd
        self._hwnd: Optional[int] = None
        self._hicon: Optional[int] = None
        self._ready = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
        self._ready.wait(timeout=3.0)

    def _run(self) -> None:
        u32 = ctypes.windll.user32
        k32 = ctypes.windll.kernel32
        s32 = ctypes.windll.shell32

        u32.DefWindowProcW.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t, ctypes.c_ssize_t]
        u32.DefWindowProcW.restype = ctypes.c_ssize_t
        u32.RegisterClassW.argtypes = [ctypes.POINTER(_WNDCLASSW)]
        u32.CreateWindowExW.argtypes = [
            w.DWORD, ctypes.c_wchar_p, ctypes.c_wchar_p, w.DWORD,
            ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
            ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
        ]
        u32.CreateWindowExW.restype = ctypes.c_void_p
        u32.LoadImageW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_uint, ctypes.c_int, ctypes.c_int, ctypes.c_uint]
        u32.LoadImageW.restype = ctypes.c_void_p
        u32.LoadIconW.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        u32.LoadIconW.restype = ctypes.c_void_p
        u32.CreatePopupMenu.restype = ctypes.c_void_p
        u32.AppendMenuW.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t, ctypes.c_wchar_p]
        u32.TrackPopupMenu.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p]
        u32.DestroyMenu.argtypes = [ctypes.c_void_p]
        u32.SetForegroundWindow.argtypes = [ctypes.c_void_p]
        u32.PostMessageW.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t, ctypes.c_ssize_t]
        u32.DestroyWindow.argtypes = [ctypes.c_void_p]
        s32.Shell_NotifyIconW.argtypes = [w.DWORD, ctypes.POINTER(_NOTIFYICONDATAW)]
        k32.GetModuleHandleW.argtypes = [ctypes.c_wchar_p]
        k32.GetModuleHandleW.restype = ctypes.c_void_p

        hinst = k32.GetModuleHandleW(None)

        def wndproc(hwnd, msg, wparam, lparam):
            if msg == WM_TRAY:
                ev = lparam & 0xFFFF
                if ev == WM_LBUTTONUP:
                    self._on_left_click()
                elif ev == WM_RBUTTONUP:
                    self._show_menu(u32, hwnd)
                return 0
            if msg == WM_DESTROY:
                u32.PostQuitMessage(0)
                return 0
            return u32.DefWindowProcW(hwnd, msg, wparam, lparam)

        self._wndproc = _WNDPROC(wndproc)
        wc = _WNDCLASSW()
        wc.lpfnWndProc = self._wndproc
        wc.hInstance = hinst
        wc.lpszClassName = "VivoTwsTrayClass"
        u32.RegisterClassW(ctypes.byref(wc))

        self._hwnd = u32.CreateWindowExW(0, wc.lpszClassName, "VivoTwsTray", 0, 0, 0, 0, 0, None, None, hinst, None)
        self._hicon = u32.LoadImageW(None, str(self._icon_path), IMAGE_ICON, 32, 32, LR_LOADFROMFILE)
        if not self._hicon:
            self._hicon = u32.LoadIconW(None, ctypes.c_void_p(IDI_APPLICATION))

        nid = self._make_nid("vivo TWS Air3 Pro")
        s32.Shell_NotifyIconW(NIM_ADD, ctypes.byref(nid))
        self._ready.set()

        msg = w.MSG()
        while u32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            u32.TranslateMessage(ctypes.byref(msg))
            u32.DispatchMessageW(ctypes.byref(msg))

        s32.Shell_NotifyIconW(NIM_DELETE, ctypes.byref(nid))

    def _make_nid(self, tip: str) -> _NOTIFYICONDATAW:
        nid = _NOTIFYICONDATAW()
        nid.cbSize = ctypes.sizeof(_NOTIFYICONDATAW)
        nid.hWnd = self._hwnd
        nid.uID = 1
        nid.uFlags = NIF_MESSAGE | NIF_ICON | NIF_TIP
        nid.uCallbackMessage = WM_TRAY
        nid.hIcon = self._hicon
        nid.szTip = tip[:127]
        return nid

    def _show_menu(self, u32, hwnd) -> None:
        menu = u32.CreatePopupMenu()
        u32.AppendMenuW(menu, MF_STRING, CMD_OPEN, "打开控制面板")
        u32.AppendMenuW(menu, MF_SEPARATOR, 0, None)
        u32.AppendMenuW(menu, MF_STRING, CMD_ANC_ON, "降噪")
        u32.AppendMenuW(menu, MF_STRING, CMD_ANC_TRANS, "通透")
        u32.AppendMenuW(menu, MF_STRING, CMD_ANC_OFF, "关闭降噪")
        u32.AppendMenuW(menu, MF_SEPARATOR, 0, None)
        u32.AppendMenuW(menu, MF_STRING, CMD_REFRESH, "刷新状态")
        u32.AppendMenuW(menu, MF_STRING, CMD_EXIT, "退出")

        pt = w.POINT()
        u32.GetCursorPos(ctypes.byref(pt))
        u32.SetForegroundWindow(hwnd)
        cmd = u32.TrackPopupMenu(menu, TPM_RIGHTALIGN | TPM_BOTTOMALIGN | TPM_RETURNCMD, pt.x, pt.y, 0, hwnd, None)
        u32.DestroyMenu(menu)
        if cmd:
            self._on_menu_cmd(cmd)

    def set_tooltip(self, tip: str) -> None:
        if self._hwnd:
            nid = self._make_nid(tip)
            ctypes.windll.shell32.Shell_NotifyIconW(NIM_MODIFY, ctypes.byref(nid))

    def close(self) -> None:
        if self._hwnd:
            ctypes.windll.user32.PostMessageW(self._hwnd, WM_DESTROY, 0, 0)


class TrayFlyoutApp:
    """Compact Windows taskbar flyout UI."""

    def __init__(self) -> None:
        ensure_tray_icon()
        self.worker = _SessionWorker(idle_sec=8.0)
        self.status: Optional[DeviceStatus] = None
        self.local_mac = (get_local_bluetooth_mac() or "").upper()

        self.root = tk.Tk()
        self.root.withdraw()
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True)
        self.root.configure(bg="#dfe4ef")
        self.root.bind("<FocusOut>", self._on_focus_out)
        self.root.bind("<Escape>", lambda _e: self.hide_flyout())

        self._visible = False
        self._build_ui()

        self.tray = _Win32Tray(
            _ICON_PATH,
            on_left_click=lambda: self.root.after(0, self.toggle_flyout),
            on_menu_cmd=lambda cmd: self.root.after(0, lambda: self._handle_menu(cmd)),
        )
        self.refresh_status()

    def _build_ui(self) -> None:
        outer = tk.Frame(self.root, bg="#f5f7fb", padx=12, pady=12, width=320)
        outer.pack(fill="both", expand=True, padx=1, pady=1)

        # Header
        hdr = tk.Frame(outer, bg="#f5f7fb")
        hdr.pack(fill="x", pady=(0, 8))
        title_col = tk.Frame(hdr, bg="#f5f7fb")
        title_col.pack(side="left", fill="x", expand=True)
        tk.Label(title_col, text="vivo TWS Air3 Pro", font=("Microsoft YaHei UI", 11, "bold"), bg="#f5f7fb", fg="#161b26").pack(anchor="w")
        self.lbl_sub = tk.Label(title_col, text="正在连接...", font=("Microsoft YaHei UI", 8), bg="#f5f7fb", fg="#6b7280")
        self.lbl_sub.pack(anchor="w")

        tk.Button(hdr, text="刷新", font=("Microsoft YaHei UI", 8), bg="#ffffff", fg="#161b26", relief="solid", bd=1, padx=8, pady=2, command=self.refresh_status).pack(side="right", padx=(4, 0))
        tk.Button(hdr, text="×", font=("Microsoft YaHei UI", 9, "bold"), bg="#ffffff", fg="#6b7280", relief="solid", bd=1, padx=6, pady=1, command=self.hide_flyout).pack(side="right")

        # Battery Card
        bat_card = tk.Frame(outer, bg="#ffffff", padx=10, pady=8, highlightbackground="#e5e9f2", highlightthickness=1)
        bat_card.pack(fill="x", pady=(0, 8))
        self.lbl_bat = tk.Label(bat_card, text="左 --%   |   右 --%   |   盒 --%", font=("Microsoft YaHei UI", 10, "bold"), bg="#ffffff", fg="#161b26")
        self.lbl_bat.pack(anchor="w")
        self.lbl_wear = tk.Label(bat_card, text="佩戴: 未知", font=("Microsoft YaHei UI", 8), bg="#ffffff", fg="#6b7280")
        self.lbl_wear.pack(anchor="w", pady=(2, 0))

        # Noise Card
        anc_card = tk.Frame(outer, bg="#ffffff", padx=10, pady=8, highlightbackground="#e5e9f2", highlightthickness=1)
        anc_card.pack(fill="x", pady=(0, 8))
        tk.Label(anc_card, text="噪声控制", font=("Microsoft YaHei UI", 8, "bold"), bg="#ffffff", fg="#6b7280").pack(anchor="w", pady=(0, 6))

        anc_row = tk.Frame(anc_card, bg="#ffffff")
        anc_row.pack(fill="x")
        self.anc_btns = {}
        for idx, (mode, label) in enumerate([(NoiseMode.ANC, "降噪"), (NoiseMode.OFF, "关闭"), (NoiseMode.TRANSPARENCY, "通透")]):
            b = tk.Button(anc_row, text=label, font=("Microsoft YaHei UI", 9, "bold"), relief="flat", pady=5, command=lambda m=mode: self._set_noise(m))
            b.pack(side="left", fill="x", expand=True, padx=(0 if idx == 0 else 4, 0))
            self.anc_btns[mode] = b

        self.lvl_row = tk.Frame(anc_card, bg="#ffffff")
        self.lvl_btns = {}
        for idx, (lvl, label) in enumerate([(AncLevel.MILD, "轻度"), (AncLevel.BALANCED, "均衡"), (AncLevel.DEEP, "深度"), (AncLevel.ADAPTIVE, "动态")]):
            b = tk.Button(self.lvl_row, text=label, font=("Microsoft YaHei UI", 8), relief="flat", pady=3, command=lambda l=lvl: self._set_anc_level(l))
            b.pack(side="left", fill="x", expand=True, padx=(0 if idx == 0 else 4, 0))
            self.lvl_btns[lvl] = b

        self.var_vocal = tk.BooleanVar(value=False)
        self.chk_vocal = tk.Checkbutton(anc_card, text="通透人声增强", variable=self.var_vocal, font=("Microsoft YaHei UI", 8), bg="#ffffff", fg="#161b26", activebackground="#ffffff", command=self._toggle_vocal)

        # EQ & Switches Card
        eq_card = tk.Frame(outer, bg="#ffffff", padx=10, pady=8, highlightbackground="#e5e9f2", highlightthickness=1)
        eq_card.pack(fill="x", pady=(0, 8))
        tk.Label(eq_card, text="音效预设", font=("Microsoft YaHei UI", 8, "bold"), bg="#ffffff", fg="#6b7280").pack(anchor="w", pady=(0, 5))
        eq_row = tk.Frame(eq_card, bg="#ffffff")
        eq_row.pack(fill="x", pady=(0, 6))
        self.eq_btns = {}
        for idx, (preset, label) in enumerate([(EqPreset.STANDARD, "标准"), (EqPreset.CLEAR_VOICE, "人声"), (EqPreset.MEGA_BASS, "低音"), (EqPreset.CLEAR_TREBLE, "高音"), (EqPreset.AUDIOBOOK, "听书")]):
            b = tk.Button(eq_row, text=label, font=("Microsoft YaHei UI", 8), relief="flat", pady=3, command=lambda p=preset: self._set_eq(p))
            b.pack(side="left", fill="x", expand=True, padx=(0 if idx == 0 else 3, 0))
            self.eq_btns[preset] = b

        sw_row = tk.Frame(eq_card, bg="#ffffff")
        sw_row.pack(fill="x")
        self.var_game = tk.BooleanVar()
        self.var_spatial = tk.BooleanVar()
        self.var_wear = tk.BooleanVar()
        tk.Checkbutton(sw_row, text="低延迟", variable=self.var_game, font=("Microsoft YaHei UI", 8), bg="#ffffff", command=self._toggle_game).pack(side="left")
        tk.Checkbutton(sw_row, text="空间音频", variable=self.var_spatial, font=("Microsoft YaHei UI", 8), bg="#ffffff", command=self._toggle_spatial).pack(side="left", padx=8)
        tk.Checkbutton(sw_row, text="佩戴检测", variable=self.var_wear, font=("Microsoft YaHei UI", 8), bg="#ffffff", command=self._toggle_wear).pack(side="left")

        # Read-only Dual Device Card
        dev_card = tk.Frame(outer, bg="#ffffff", padx=10, pady=8, highlightbackground="#e5e9f2", highlightthickness=1)
        dev_card.pack(fill="x")
        tk.Label(dev_card, text="连接设备（只读）", font=("Microsoft YaHei UI", 8, "bold"), bg="#ffffff", fg="#6b7280").pack(anchor="w", pady=(0, 4))
        self.dev_container = tk.Frame(dev_card, bg="#ffffff")
        self.dev_container.pack(fill="x")
        tk.Label(self.dev_container, text="等待读取...", font=("Microsoft YaHei UI", 8), bg="#ffffff", fg="#9ca3af").pack(anchor="w")

    def _on_focus_out(self, _evt) -> None:
        if self._visible and self.root.focus_get() is None:
            self.hide_flyout()

    def _position_near_tray(self) -> None:
        self.root.update_idletasks()
        rect = w.RECT()
        ctypes.windll.user32.SystemParametersInfoW(SPI_GETWORKAREA, 0, ctypes.byref(rect), 0)
        ww = self.root.winfo_reqwidth()
        wh = self.root.winfo_reqheight()
        x = max(8, rect.right - ww - 12)
        y = max(8, rect.bottom - wh - 12)
        self.root.geometry(f"{ww}x{wh}+{x}+{y}")

    def show_flyout(self) -> None:
        self._position_near_tray()
        self.root.deiconify()
        self.root.lift()
        self.root.focus_force()
        self._visible = True
        self.refresh_status()

    def hide_flyout(self) -> None:
        self.root.withdraw()
        self._visible = False

    def toggle_flyout(self) -> None:
        if self._visible:
            self.hide_flyout()
        else:
            self.show_flyout()

    def _handle_menu(self, cmd: int) -> None:
        if cmd == CMD_OPEN:
            self.show_flyout()
        elif cmd == CMD_ANC_ON:
            self._set_noise(NoiseMode.ANC)
        elif cmd == CMD_ANC_TRANS:
            self._set_noise(NoiseMode.TRANSPARENCY)
        elif cmd == CMD_ANC_OFF:
            self._set_noise(NoiseMode.OFF)
        elif cmd == CMD_REFRESH:
            self.refresh_status()
        elif cmd == CMD_EXIT:
            self.quit()

    def _run_bt(self, fn: Callable[[VivoTwsClient], Any], on_ok: Callable[[Any], None]) -> None:
        self.lbl_sub.configure(text="通信中...", fg="#3b66f5")

        def _done(res: Any, err: Optional[Exception]) -> None:
            def _ui() -> None:
                if err is not None:
                    self.lbl_sub.configure(text=f"未连接: {err}", fg="#ef4444")
                else:
                    on_ok(res)
            self.root.after(0, _ui)

        self.worker.submit(fn, _done)

    def refresh_status(self) -> None:
        self._run_bt(lambda tws: tws.get_status(), self._apply_status)

    def _apply_status(self, st: DeviceStatus) -> None:
        self.status = st
        mode_names = {NoiseMode.ANC: "降噪", NoiseMode.OFF: "关闭", NoiseMode.TRANSPARENCY: "通透"}
        b = st.battery
        l_txt = f"{b.left_percent}%" if b and b.left_percent is not None else "--"
        r_txt = f"{b.right_percent}%" if b and b.right_percent is not None else "--"
        c_txt = f"{b.case_percent}%" if b and b.case_percent is not None else "--"
        self.lbl_bat.configure(text=f"左 {l_txt}   |   右 {r_txt}   |   盒 {c_txt}")

        if st.wear_state:
            wm = {"worn": "佩戴", "in_case": "在盒", "removed": "摘下"}
            self.lbl_wear.configure(text=f"佩戴: 左 {wm.get(st.wear_state.left_label, '?')} · 右 {wm.get(st.wear_state.right_label, '?')}")

        m_label = mode_names.get(st.noise.mode, "未知") if st.noise else "未知"
        self.lbl_sub.configure(text=f"已连接 ({st.info.model_code or 'Air3 Pro'}) · {m_label}", fg="#10b981")
        self.tray.set_tooltip(f"Air3 Pro | 左{l_txt} 右{r_txt} | {m_label}")

        self._render_noise(st.noise)
        for p, btn in self.eq_btns.items():
            active = st.eq_preset == int(p)
            btn.configure(bg="#3b66f5" if active else "#f1f4f9", fg="#ffffff" if active else "#161b26")
        self.var_game.set(bool(st.game_mode))
        self.var_spatial.set(bool(st.spatial_audio and st.spatial_audio.enabled))
        self.var_wear.set(bool(st.wear_detection_enabled))

        for child in self.dev_container.winfo_children():
            child.destroy()
        if st.dual_devices and st.dual_devices.devices:
            for d in st.dual_devices.devices:
                st_str = {2: "正在播放", 1: "已连接", 0: "未连接"}.get(d.status, "?")
                tag = " [本机]" if self.local_mac and d.mac_str.upper() == self.local_mac else ""
                color = "#10b981" if d.status == 2 else ("#3b66f5" if d.status == 1 else "#9ca3af")
                row = tk.Frame(self.dev_container, bg="#ffffff")
                row.pack(fill="x", pady=1)
                tk.Label(row, text=f"{d.name}{tag}", font=("Microsoft YaHei UI", 8), bg="#ffffff", fg="#161b26", anchor="w").pack(side="left")
                tk.Label(row, text=st_str, font=("Microsoft YaHei UI", 8, "bold"), bg="#ffffff", fg=color).pack(side="right")

        if self._visible:
            self._position_near_tray()

    def _render_noise(self, ns) -> None:
        if not ns:
            return
        for m, btn in self.anc_btns.items():
            active = ns.mode == m
            btn.configure(bg="#3b66f5" if active else "#f1f4f9", fg="#ffffff" if active else "#161b26")
        self.lvl_row.pack_forget()
        self.chk_vocal.pack_forget()
        if ns.mode == NoiseMode.ANC:
            self.lvl_row.pack(fill="x", pady=(6, 0))
            for lvl, btn in self.lvl_btns.items():
                active = ns.anc_level == int(lvl)
                btn.configure(bg="#dbeafe" if active else "#f1f4f9", fg="#1d4ed8" if active else "#4b5563")
        elif ns.mode == NoiseMode.TRANSPARENCY:
            self.var_vocal.set(ns.transparency_submode == 1)
            self.chk_vocal.pack(anchor="w", pady=(6, 0))

    def _set_noise(self, mode: NoiseMode) -> None:
        def _op(tws: VivoTwsClient):
            cur = self.status.noise if self.status else None
            lvl = cur.anc_level if cur else AncLevel.ADAPTIVE
            sub = cur.transparency_submode if cur else 0
            return tws.set_noise(mode, lvl, sub)

        def _ok(ns) -> None:
            if self.status:
                self.status.noise = ns
                self._apply_status(self.status)
            else:
                self.refresh_status()

        self._run_bt(_op, _ok)

    def _set_anc_level(self, lvl: AncLevel) -> None:
        def _op(tws: VivoTwsClient):
            cur = self.status.noise if self.status else None
            return tws.set_noise(NoiseMode.ANC, lvl, cur.transparency_submode if cur else 0)

        self._run_bt(_op, lambda ns: self._apply_status(self._update_noise_cache(ns)))

    def _toggle_vocal(self) -> None:
        sub = 1 if self.var_vocal.get() else 0
        self._run_bt(
            lambda tws: tws.set_noise(NoiseMode.TRANSPARENCY, self.status.noise.anc_level if (self.status and self.status.noise) else AncLevel.ADAPTIVE, sub),
            lambda ns: self._apply_status(self._update_noise_cache(ns)),
        )

    def _update_noise_cache(self, ns) -> DeviceStatus:
        assert self.status is not None
        self.status.noise = ns
        return self.status

    def _set_eq(self, preset: EqPreset) -> None:
        def _ok(val) -> None:
            if self.status:
                self.status.eq_preset = val
                self._apply_status(self.status)
        self._run_bt(lambda tws: tws.set_eq(preset), _ok)

    def _toggle_game(self) -> None:
        val = self.var_game.get()
        self._run_bt(lambda tws: tws.set_game_mode(val), lambda res: setattr(self.status, "game_mode", res) if self.status else None)

    def _toggle_spatial(self) -> None:
        val = self.var_spatial.get()
        self._run_bt(lambda tws: tws.set_spatial_audio(val, 0), lambda res: setattr(self.status, "spatial_audio", res) if self.status else None)

    def _toggle_wear(self) -> None:
        val = self.var_wear.get()
        self._run_bt(lambda tws: tws.set_wear_detection(val), lambda res: setattr(self.status, "wear_detection_enabled", res) if self.status else None)

    def quit(self) -> None:
        self.tray.close()
        self.worker.stop()
        self.root.destroy()

    def run(self) -> None:
        self.root.mainloop()


if __name__ == "__main__":
    TrayFlyoutApp().run()
