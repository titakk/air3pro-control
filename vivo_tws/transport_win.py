"""Zero-dependency Windows WinSock2 Bluetooth RFCOMM transport and registry discovery."""

from __future__ import annotations

import ctypes
import time
import uuid as _uuid
import winreg
from dataclasses import dataclass
from typing import List, Optional

from .protocol import VIVO_GAIA_UUID

AF_BTH = 32
SOCK_STREAM = 1
BTHPROTO_RFCOMM = 3
FIONBIO = 0x8004667E
WSAEWOULDBLOCK = 10035
INVALID_SOCKET = ctypes.c_size_t(-1).value

_BTH_DEVICES_KEY = r"SYSTEM\CurrentControlSet\Services\BTHPORT\Parameters\Devices"
_BTH_RADIO_KEY = r"SYSTEM\CurrentControlSet\Services\BTHPORT\Parameters\LocalServices"


class _GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", ctypes.c_uint32),
        ("Data2", ctypes.c_uint16),
        ("Data3", ctypes.c_uint16),
        ("Data4", ctypes.c_ubyte * 8),
    ]


class _SOCKADDR_BTH(ctypes.Structure):
    _pack_ = 1
    _fields_ = [
        ("addressFamily", ctypes.c_uint16),
        ("btAddr", ctypes.c_uint64),
        ("serviceClassId", _GUID),
        ("port", ctypes.c_uint32),
    ]


class _WSADATA(ctypes.Structure):
    _fields_ = [
        ("wVersion", ctypes.c_uint16),
        ("wHighVersion", ctypes.c_uint16),
        ("iMaxSockets", ctypes.c_uint16),
        ("iMaxUdpDg", ctypes.c_uint16),
        ("lpVendorInfo", ctypes.c_void_p),
        ("szDescription", ctypes.c_char * 257),
        ("szSystemStatus", ctypes.c_char * 129),
    ]


_WS = ctypes.windll.ws2_32
_WS.WSAStartup.argtypes = [ctypes.c_uint16, ctypes.POINTER(_WSADATA)]
_WS.WSAStartup.restype = ctypes.c_int
_WS.socket.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_int]
_WS.socket.restype = ctypes.c_size_t
_WS.connect.argtypes = [ctypes.c_size_t, ctypes.c_void_p, ctypes.c_int]
_WS.connect.restype = ctypes.c_int
_WS.send.argtypes = [ctypes.c_size_t, ctypes.c_char_p, ctypes.c_int, ctypes.c_int]
_WS.send.restype = ctypes.c_int
_WS.recv.argtypes = [ctypes.c_size_t, ctypes.c_void_p, ctypes.c_int, ctypes.c_int]
_WS.recv.restype = ctypes.c_int
_WS.ioctlsocket.argtypes = [ctypes.c_size_t, ctypes.c_long, ctypes.POINTER(ctypes.c_ulong)]
_WS.ioctlsocket.restype = ctypes.c_int
_WS.closesocket.argtypes = [ctypes.c_size_t]
_WS.closesocket.restype = ctypes.c_int
_WS.WSAGetLastError.argtypes = []
_WS.WSAGetLastError.restype = ctypes.c_int

_WSA_INITIALIZED = False


def _ensure_wsa() -> None:
    global _WSA_INITIALIZED
    if not _WSA_INITIALIZED:
        wd = _WSADATA()
        rc = _WS.WSAStartup(0x0202, ctypes.byref(wd))
        if rc != 0:
            raise OSError(f"WSAStartup failed with code {rc}")
        _WSA_INITIALIZED = True


def _wsa_error_hint(err: int) -> str:
    hints = {
        10048: "RFCOMM 通道正被占用 (WSAEADDRINUSE)",
        10051: "蓝牙网络不可达 (WSAENETUNREACH)",
        10053: "蓝牙连接已中止 (WSAECONNABORTED)",
        10054: "蓝牙连接被耳机重置 (WSAECONNRESET)",
        10057: "蓝牙通道尚未连接 (WSAENOTCONN)",
        10058: "蓝牙通道已关闭 (WSAESHUTDOWN)",
        10060: "连接超时 (WSAETIMEDOUT)，请确认耳机已开机且在蓝牙范围内",
        10061: "目标拒绝连接 (WSAECONNREFUSED)",
        10064: "目标蓝牙设备未连接或已入盒休眠 (WSAEHOSTDOWN)",
        10065: "蓝牙适配器不可用或无法路由 (WSAEHOSTUNREACH)",
    }
    return hints.get(err, f"WinSock 错误码 {err}")


_TRANSIENT_WSA_ERRORS = {10048, 10053, 10054, 10060, 10064}


@dataclass(frozen=True)
class PairedBluetoothDevice:
    name: str
    mac: str
    vid: Optional[int] = None
    pid: Optional[int] = None


def _decode_reg_name(raw) -> str:
    if isinstance(raw, bytes):
        text = raw.decode("utf-8", errors="replace")
    elif isinstance(raw, str):
        try:
            text = bytes.fromhex(raw).decode("utf-8", errors="replace")
        except ValueError:
            text = raw
    else:
        return ""
    return text.rstrip("\x00").strip()


def list_paired_devices() -> List[PairedBluetoothDevice]:
    """Enumerate paired Classic Bluetooth devices from Windows registry."""
    devices: List[PairedBluetoothDevice] = []
    try:
        root = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, _BTH_DEVICES_KEY)
    except OSError:
        return devices

    try:
        idx = 0
        while True:
            try:
                sub = winreg.EnumKey(root, idx)
            except OSError:
                break
            idx += 1
            if len(sub) != 12:
                continue
            mac = ":".join(sub[j : j + 2].upper() for j in range(0, 12, 2))
            name = ""
            vid = None
            pid = None
            try:
                dk = winreg.OpenKey(root, sub)
                try:
                    for val_name in ("Name", "LEName"):
                        try:
                            val, _ = winreg.QueryValueEx(dk, val_name)
                            name = _decode_reg_name(val)
                            if name:
                                break
                        except FileNotFoundError:
                            continue
                    try:
                        vid, _ = winreg.QueryValueEx(dk, "VID")
                    except FileNotFoundError:
                        pass
                    try:
                        pid, _ = winreg.QueryValueEx(dk, "PID")
                    except FileNotFoundError:
                        pass
                finally:
                    winreg.CloseKey(dk)
            except OSError:
                pass
            devices.append(PairedBluetoothDevice(name=name or mac, mac=mac, vid=vid, pid=pid))
    finally:
        winreg.CloseKey(root)
    return devices


def discover_vivo_devices() -> List[PairedBluetoothDevice]:
    """Return paired vivo / iQOO TWS devices."""
    out: List[PairedBluetoothDevice] = []
    for dev in list_paired_devices():
        low = dev.name.lower().replace(" ", "")
        if "vivotws" in low or "iqootws" in low or dev.vid == 0x05D6:
            out.append(dev)
    return out


def get_local_bluetooth_mac() -> Optional[str]:
    """Best-effort lookup of local PC's Bluetooth radio MAC via Bthprops."""
    try:
        bthprops = ctypes.windll.LoadLibrary("Bthprops.cpl")

        class _BLUETOOTH_RADIO_INFO(ctypes.Structure):
            _fields_ = [
                ("dwSize", ctypes.c_uint32),
                ("address", ctypes.c_uint64),
                ("szName", ctypes.c_wchar * 248),
                ("ulClassofDevice", ctypes.c_uint32),
                ("lmpSubversion", ctypes.c_uint16),
                ("manufacturer", ctypes.c_uint16),
            ]

        class _BLUETOOTH_FIND_RADIO_PARAMS(ctypes.Structure):
            _fields_ = [("dwSize", ctypes.c_uint32)]

        bthprops.BluetoothFindFirstRadio.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)]
        bthprops.BluetoothFindFirstRadio.restype = ctypes.c_void_p
        bthprops.BluetoothGetRadioInfo.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        bthprops.BluetoothGetRadioInfo.restype = ctypes.c_uint32
        bthprops.BluetoothFindRadioClose.argtypes = [ctypes.c_void_p]
        bthprops.BluetoothFindRadioClose.restype = ctypes.c_int
        ctypes.windll.kernel32.CloseHandle.argtypes = [ctypes.c_void_p]

        params = _BLUETOOTH_FIND_RADIO_PARAMS(ctypes.sizeof(_BLUETOOTH_FIND_RADIO_PARAMS))
        h_radio = ctypes.c_void_p()
        h_find = bthprops.BluetoothFindFirstRadio(ctypes.byref(params), ctypes.byref(h_radio))
        if h_find:
            try:
                info = _BLUETOOTH_RADIO_INFO()
                info.dwSize = ctypes.sizeof(_BLUETOOTH_RADIO_INFO)
                if bthprops.BluetoothGetRadioInfo(h_radio, ctypes.byref(info)) == 0:
                    addr = info.address
                    octets = [(addr >> (8 * i)) & 0xFF for i in range(5, -1, -1)]
                    return ":".join(f"{b:02X}" for b in octets)
            finally:
                ctypes.windll.kernel32.CloseHandle(h_radio)
                bthprops.BluetoothFindRadioClose(h_find)
    except Exception:
        pass
    return None


class WinRfcommTransport:
    """Windows WinSock2 RFCOMM client transport."""

    def __init__(
        self,
        mac: str,
        service_uuid: str = VIVO_GAIA_UUID,
        port: int = 0,
        timeout: float = 3.0,
    ) -> None:
        self.mac = mac
        self.service_uuid = service_uuid
        self.port = port
        self.timeout = timeout
        self._sock: Optional[int] = None

    @property
    def connected(self) -> bool:
        return self._sock is not None

    def connect(self, retries: int = 3, retry_delay: float = 0.45) -> None:
        if self._sock is not None:
            return
        _ensure_wsa()

        u = _uuid.UUID(self.service_uuid)
        guid = _GUID(
            u.time_low,
            u.time_mid,
            u.time_hi_version,
            (ctypes.c_ubyte * 8)(*u.bytes[8:]),
        )
        bt_addr = int(self.mac.replace(":", "").replace("-", ""), 16)
        sa = _SOCKADDR_BTH(AF_BTH, bt_addr, guid, self.port)

        last_err = 0
        for attempt in range(max(1, retries)):
            sock = _WS.socket(AF_BTH, SOCK_STREAM, BTHPROTO_RFCOMM)
            if sock == INVALID_SOCKET:
                err = _WS.WSAGetLastError()
                raise OSError(f"创建蓝牙 socket 失败: {_wsa_error_hint(err)}")

            rc = _WS.connect(sock, ctypes.byref(sa), ctypes.sizeof(sa))
            if rc == 0:
                non_blocking = ctypes.c_ulong(1)
                _WS.ioctlsocket(sock, FIONBIO, ctypes.byref(non_blocking))
                self._sock = sock
                return

            last_err = _WS.WSAGetLastError()
            _WS.closesocket(sock)
            if last_err in _TRANSIENT_WSA_ERRORS and attempt + 1 < retries:
                time.sleep(retry_delay * (attempt + 1))
                continue
            break

        raise ConnectionError(f"连接 {self.mac} 失败: {_wsa_error_hint(last_err)}")

    def send(self, data: bytes) -> None:
        if self._sock is None:
            raise ConnectionResetError("RFCOMM 未连接")
        rc = _WS.send(self._sock, data, len(data), 0)
        if rc < 0:
            err = _WS.WSAGetLastError()
            self.close()
            raise ConnectionResetError(f"发送失败: {_wsa_error_hint(err)}")

    def recv(self, timeout: Optional[float] = None) -> bytes:
        if self._sock is None:
            return b""
        wait = self.timeout if timeout is None else timeout
        deadline = time.monotonic() + wait
        out = bytearray()
        buf = (ctypes.c_ubyte * 2048)()
        while time.monotonic() < deadline:
            n = _WS.recv(self._sock, buf, 2048, 0)
            if n > 0:
                out.extend(buf[:n])
                # Once we start receiving data, allow a brief settle window for coalesced packets
                deadline = min(deadline, time.monotonic() + 0.06)
            elif n == 0:
                self.close()
                if out:
                    break
                raise ConnectionResetError("耳机已断开 RFCOMM 连接")
            else:
                err = _WS.WSAGetLastError()
                if err == WSAEWOULDBLOCK:
                    time.sleep(0.015)
                else:
                    self.close()
                    if out:
                        break
                    raise ConnectionResetError(f"接收失败: {_wsa_error_hint(err)}")
        return bytes(out)

    def close(self) -> None:
        if self._sock is not None:
            try:
                _WS.closesocket(self._sock)
            finally:
                self._sock = None

    def __enter__(self) -> "WinRfcommTransport":
        self.connect()
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()
