"""Pure-Python vivo TWS GAIA protocol codec (zero OS/third-party dependencies).

Designed as a portable reference implementation for Windows, Android (Kotlin),
and macOS (Swift). Verified against live vivo TWS Air3 Pro (DPD2431A).
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime
from enum import IntEnum
from typing import List, Optional, Tuple

VIVO_GAIA_UUID = "00000837-d102-11e1-9b23-00025b00a5a5"

PREAMBLE = 0xFF
FLAG_CHECKSUM = 0x01
FLAG_LENGTH_EXTENSION = 0x02
MAX_FRAME_BYTES = 65544

GAIA_VENDOR = 0x000A
VIVO_VENDOR = 0x001B

VER_CONTROL = 3
VER_HANDSHAKE = 4
VER_BATTERY = 4  # 0x0207/0x8207 always uses v4

# Commands
CMD_HANDSHAKE = 0x0300
RSP_HANDSHAKE = 0x8300

CMD_QUERY_BATTERY = 0x0207
RSP_BATTERY = 0x8207

CMD_SET_NOISE = 0x0130
CMD_QUERY_NOISE = 0x0230
ACK_NOISE = 0x8130
RSP_NOISE = 0x8230

CMD_SET_EQ = 0x0118
CMD_QUERY_EQ = 0x0218
ACK_EQ = 0x8118
RSP_EQ = 0x8218

CMD_SET_GAME_MODE = 0x0151
CMD_QUERY_GAME_MODE = 0x0251
ACK_GAME_MODE = 0x8151
RSP_GAME_MODE = 0x8251

CMD_SET_SPATIAL_AUDIO = 0x0139
CMD_QUERY_SPATIAL_AUDIO = 0x0239
ACK_SPATIAL_AUDIO = 0x8139
RSP_SPATIAL_AUDIO = 0x8239

CMD_SET_WEAR_DETECTION = 0x0103
CMD_QUERY_WEAR_DETECTION = 0x0203
ACK_WEAR_DETECTION = 0x8103
RSP_WEAR_DETECTION = 0x8203

CMD_QUERY_WEAR_STATE = 0x020D
RSP_WEAR_STATE = 0x820D

CMD_QUERY_MULTI_CONNECT = 0x0249
RSP_MULTI_CONNECT = 0x8249

CMD_SET_DOUBLE_TAP = 0x0102
CMD_QUERY_DOUBLE_TAP = 0x0202
ACK_DOUBLE_TAP = 0x8102
RSP_DOUBLE_TAP = 0x8202

CMD_SET_LONG_PRESS = 0x0131
CMD_QUERY_LONG_PRESS = 0x0231
ACK_LONG_PRESS = 0x8131
RSP_LONG_PRESS = 0x8231

CMD_SET_TOUCH_BUTTON = 0x0150
CMD_QUERY_TOUCH_BUTTON = 0x0250
ACK_TOUCH_BUTTON = 0x8150
RSP_TOUCH_BUTTON = 0x8250

CMD_FIND_EARBUDS = 0x0120
ACK_FIND_EARBUDS = 0x8120

CMD_QUERY_MODEL = 0x021B
RSP_MODEL = 0x821B
CMD_QUERY_FEATURES = 0x021C  # Returns feature ID list on Air3 Pro
RSP_FEATURES = 0x821C
CMD_QUERY_SERIAL = 0x0215
RSP_SERIAL = 0x8215

REQ_PEER_TIME = 0x8509
CMD_HOST_TIME = 0x0509
EVT_TELEMETRY = 0x8224


class NoiseMode(IntEnum):
    ANC = 0x00
    OFF = 0x01
    TRANSPARENCY = 0x02


class AncLevel(IntEnum):
    MILD = 0x01
    BALANCED = 0x02
    DEEP = 0x03
    ADAPTIVE = 0x04  # Default on Air3 Pro


class EqPreset(IntEnum):
    STANDARD = 0x00
    CLEAR_VOICE = 0x01
    MEGA_BASS = 0x02
    CLEAR_TREBLE = 0x03
    AUDIOBOOK = 0x05


class DoubleTapAction(IntEnum):
    VOICE_ASSISTANT = 0x00
    PLAY_PAUSE = 0x01
    PREV_TRACK = 0x02
    NEXT_TRACK = 0x03
    TRANSLATE = 0x05
    NONE = 0x06


class LongPressCycle(IntEnum):
    """Bitmask-like cycle codes for 0x0131 [0x05, left, right]."""
    OFF_ANC = 0x08
    OFF_TRANS = 0x09
    TRANS_ANC = 0x0A
    ALL = 0x0B
    NONE = 0xFF


class TouchButtonFunc(IntEnum):
    NONE = 0x01
    SWITCH_NOISE = 0x02
    REJECT_CALL = 0x03


class MultiConnectStatus(IntEnum):
    DISCONNECTED = 0x00
    CONNECTED_INACTIVE = 0x01
    CONNECTED_ACTIVE = 0x02


@dataclass(frozen=True)
class Frame:
    version: int
    flags: int
    vendor: int
    command: int
    payload: bytes
    raw: bytes = b""


@dataclass
class BatteryState:
    left_percent: Optional[int]
    right_percent: Optional[int]
    case_percent: Optional[int]
    left_charging: bool
    right_charging: bool
    case_charging: bool


@dataclass
class NoiseState:
    mode: NoiseMode
    anc_level: int = AncLevel.ADAPTIVE
    transparency_submode: int = 0  # 0=normal, 1=vocal-enhanced


@dataclass
class SpatialAudioState:
    enabled: bool
    mode: int = 0


@dataclass
class WearState:
    left_in_case: bool
    right_in_case: bool
    left_worn: bool
    right_worn: bool
    flags: int

    @property
    def left_label(self) -> str:
        if self.left_worn:
            return "worn"
        if self.left_in_case:
            return "in_case"
        return "removed"

    @property
    def right_label(self) -> str:
        if self.right_worn:
            return "worn"
        if self.right_in_case:
            return "in_case"
        return "removed"


@dataclass
class MultiConnectDevice:
    mac: bytes
    raw3: bytes
    status: int
    name: str

    @property
    def mac_str(self) -> str:
        return ":".join(f"{b:02X}" for b in self.mac)


@dataclass
class MultiConnectState:
    status: int
    devices: List[MultiConnectDevice]


@dataclass
class GestureConfig:
    left_double_tap: Optional[int] = None
    right_double_tap: Optional[int] = None
    long_press_left: Optional[int] = None
    long_press_right: Optional[int] = None
    triple_press_left: Optional[int] = None
    triple_press_right: Optional[int] = None
    touch_button_func: Optional[int] = None


@dataclass
class DeviceInfo:
    model_code: Optional[str] = None
    board_code: Optional[str] = None
    serial: Optional[str] = None
    firmware: Optional[str] = None
    supported_features: List[int] = field(default_factory=list)


@dataclass
class DeviceStatus:
    info: DeviceInfo
    battery: Optional[BatteryState] = None
    noise: Optional[NoiseState] = None
    eq_preset: Optional[int] = None
    game_mode: Optional[bool] = None
    spatial_audio: Optional[SpatialAudioState] = None
    wear_detection_enabled: Optional[bool] = None
    wear_state: Optional[WearState] = None
    dual_devices: Optional[MultiConnectState] = None
    gestures: Optional[GestureConfig] = None


def _xor_checksum(data: bytes) -> int:
    val = 0
    for b in data:
        val ^= b
    return val & 0xFF


def format_mac(mac_bytes: bytes) -> str:
    return ":".join(f"{b:02X}" for b in mac_bytes[:6])


def parse_mac(mac_str: str) -> bytes:
    cleaned = mac_str.replace(":", "").replace("-", "").strip()
    if len(cleaned) != 12:
        raise ValueError(f"Invalid MAC address: {mac_str!r}")
    return bytes.fromhex(cleaned)


def encode_frame(
    version: int,
    vendor: int,
    command: int,
    payload: bytes = b"",
    flags: int = 0,
) -> bytes:
    """Encode a Compact GAIA frame."""
    if not (0 <= version <= 255):
        raise ValueError("version out of range")
    if not (0 <= vendor <= 0xFFFF):
        raise ValueError("vendor out of range")
    if not (0 <= command <= 0xFFFF):
        raise ValueError("command out of range")

    extended = bool(flags & FLAG_LENGTH_EXTENSION) or len(payload) > 255
    if extended:
        flags |= FLAG_LENGTH_EXTENSION
        header = bytes([
            PREAMBLE,
            version & 0xFF,
            flags & 0xFF,
            (len(payload) >> 8) & 0xFF,
            len(payload) & 0xFF,
        ])
    else:
        header = bytes([
            PREAMBLE,
            version & 0xFF,
            flags & 0xFF,
            len(payload) & 0xFF,
        ])

    body = bytes([
        (vendor >> 8) & 0xFF,
        vendor & 0xFF,
        (command >> 8) & 0xFF,
        command & 0xFF,
    ]) + payload

    raw = header + body
    if flags & FLAG_CHECKSUM:
        raw += bytes([_xor_checksum(raw)])
    return raw


class FrameDecoder:
    """Streaming Compact GAIA frame decoder handling split/coalesced packets."""

    def __init__(self) -> None:
        self._buf = bytearray()

    def feed(self, chunk: bytes) -> List[Frame]:
        self._buf.extend(chunk)
        out: List[Frame] = []
        while self._buf:
            idx = self._buf.find(PREAMBLE)
            if idx < 0:
                self._buf.clear()
                break
            if idx > 0:
                del self._buf[:idx]

            if len(self._buf) < 4:
                break

            flags = self._buf[2]
            extended = bool(flags & FLAG_LENGTH_EXTENSION)
            hsz = 5 if extended else 4
            if len(self._buf) < hsz:
                break

            plen = ((self._buf[3] << 8) | self._buf[4]) if extended else self._buf[3]
            csz = 1 if (flags & FLAG_CHECKSUM) else 0
            total = hsz + 4 + plen + csz
            if total > MAX_FRAME_BYTES:
                del self._buf[:1]
                continue
            if len(self._buf) < total:
                break

            raw = bytes(self._buf[:total])
            del self._buf[:total]

            if csz and _xor_checksum(raw[:-1]) != raw[-1]:
                continue

            vendor = (raw[hsz] << 8) | raw[hsz + 1]
            command = (raw[hsz + 2] << 8) | raw[hsz + 3]
            payload = raw[hsz + 4 : hsz + 4 + plen]
            out.append(
                Frame(
                    version=raw[1],
                    flags=flags,
                    vendor=vendor,
                    command=command,
                    payload=payload,
                    raw=raw,
                )
            )
        return out

    def reset(self) -> None:
        self._buf.clear()


# ---- Encoders ----

def encode_handshake() -> bytes:
    return encode_frame(VER_HANDSHAKE, GAIA_VENDOR, CMD_HANDSHAKE)


def encode_query_battery() -> bytes:
    return encode_frame(VER_BATTERY, VIVO_VENDOR, CMD_QUERY_BATTERY)


def encode_query_noise() -> bytes:
    return encode_frame(VER_CONTROL, VIVO_VENDOR, CMD_QUERY_NOISE)


def encode_set_noise(
    mode: NoiseMode,
    anc_level: int = AncLevel.ADAPTIVE,
    transparency_submode: int = 0,
) -> bytes:
    payload = bytes([int(mode) & 0xFF, anc_level & 0xFF, transparency_submode & 0xFF])
    return encode_frame(VER_CONTROL, VIVO_VENDOR, CMD_SET_NOISE, payload)


def encode_query_eq() -> bytes:
    return encode_frame(VER_CONTROL, VIVO_VENDOR, CMD_QUERY_EQ)


def encode_set_eq(preset: int) -> bytes:
    return encode_frame(VER_CONTROL, VIVO_VENDOR, CMD_SET_EQ, bytes([int(preset) & 0xFF]))


def encode_query_game_mode() -> bytes:
    return encode_frame(VER_CONTROL, VIVO_VENDOR, CMD_QUERY_GAME_MODE)


def encode_set_game_mode(enabled: bool) -> bytes:
    return encode_frame(VER_CONTROL, VIVO_VENDOR, CMD_SET_GAME_MODE, bytes([1 if enabled else 0]))


def encode_query_spatial_audio() -> bytes:
    return encode_frame(VER_CONTROL, VIVO_VENDOR, CMD_QUERY_SPATIAL_AUDIO)


def encode_set_spatial_audio(enabled: bool, mode: int = 0) -> bytes:
    return encode_frame(
        VER_CONTROL,
        VIVO_VENDOR,
        CMD_SET_SPATIAL_AUDIO,
        bytes([1 if enabled else 0, mode & 0xFF]),
    )


def encode_query_wear_detection() -> bytes:
    return encode_frame(VER_CONTROL, VIVO_VENDOR, CMD_QUERY_WEAR_DETECTION)


def encode_set_wear_detection(enabled: bool) -> bytes:
    return encode_frame(VER_CONTROL, VIVO_VENDOR, CMD_SET_WEAR_DETECTION, bytes([1 if enabled else 0]))


def encode_query_wear_state() -> bytes:
    return encode_frame(VER_CONTROL, VIVO_VENDOR, CMD_QUERY_WEAR_STATE)


def encode_query_multi_connect() -> bytes:
    return encode_frame(VER_CONTROL, VIVO_VENDOR, CMD_QUERY_MULTI_CONNECT)


def encode_query_double_tap() -> bytes:
    return encode_frame(VER_CONTROL, VIVO_VENDOR, CMD_QUERY_DOUBLE_TAP)


def encode_set_double_tap(side: str, action: int) -> bytes:
    s = side.lower()
    if s not in ("left", "right", "l", "r"):
        raise ValueError(f"Invalid side: {side!r}")
    code = (int(action) & 0x0F) | (0x10 if s in ("right", "r") else 0x00)
    return encode_frame(VER_CONTROL, VIVO_VENDOR, CMD_SET_DOUBLE_TAP, bytes([code]))


def encode_query_long_press(press_type: int = 5) -> bytes:
    return encode_frame(VER_CONTROL, VIVO_VENDOR, CMD_QUERY_LONG_PRESS, bytes([press_type & 0xFF]))


def encode_set_long_press(left_code: int, right_code: int, press_type: int = 5) -> bytes:
    return encode_frame(
        VER_CONTROL,
        VIVO_VENDOR,
        CMD_SET_LONG_PRESS,
        bytes([press_type & 0xFF, left_code & 0xFF, right_code & 0xFF]),
    )


def encode_query_touch_button() -> bytes:
    return encode_frame(VER_CONTROL, VIVO_VENDOR, CMD_QUERY_TOUCH_BUTTON)


def encode_set_touch_button(func_code: int, subcmd: int = 0x03) -> bytes:
    return encode_frame(
        VER_CONTROL,
        VIVO_VENDOR,
        CMD_SET_TOUCH_BUTTON,
        bytes([subcmd & 0xFF, func_code & 0xFF]),
    )


def encode_find_earbuds(ring: bool = True) -> bytes:
    return encode_frame(VER_CONTROL, VIVO_VENDOR, CMD_FIND_EARBUDS, bytes([1 if ring else 0]))


def encode_query_model() -> bytes:
    return encode_frame(VER_CONTROL, VIVO_VENDOR, CMD_QUERY_MODEL)


def encode_query_features() -> bytes:
    return encode_frame(VER_CONTROL, VIVO_VENDOR, CMD_QUERY_FEATURES)


def encode_query_serial() -> bytes:
    return encode_frame(VER_CONTROL, VIVO_VENDOR, CMD_QUERY_SERIAL)


def encode_host_time(dt: Optional[datetime] = None) -> bytes:
    dt = dt or datetime.now()
    payload = bytes([
        (dt.year // 100) & 0xFF,
        dt.year % 100,
        dt.month,
        dt.day,
        dt.hour,
        dt.minute,
        dt.second,
    ])
    return encode_frame(VER_CONTROL, VIVO_VENDOR, CMD_HOST_TIME, payload)


# ---- Parsers ----

def _pct(b: int) -> Optional[int]:
    return b if b <= 100 else None


def parse_battery(f: Frame) -> Optional[BatteryState]:
    if f.vendor != VIVO_VENDOR or f.command != RSP_BATTERY or len(f.payload) < 5:
        return None
    if f.payload[0] != 0:
        return None
    flags = f.payload[4]
    return BatteryState(
        left_percent=_pct(f.payload[1]),
        right_percent=_pct(f.payload[2]),
        case_percent=_pct(f.payload[3]),
        left_charging=bool(flags & 0x01),
        right_charging=bool(flags & 0x02),
        case_charging=bool(flags & 0x04),
    )


def parse_noise(f: Frame) -> Optional[NoiseState]:
    if f.vendor != VIVO_VENDOR or f.command not in (ACK_NOISE, RSP_NOISE):
        return None
    p = f.payload
    if len(p) < 2 or p[0] != 0:
        return None
    try:
        mode = NoiseMode(p[1])
    except ValueError:
        return None
    level = p[2] if len(p) >= 3 else AncLevel.ADAPTIVE
    sub = p[3] if len(p) >= 4 else 0
    return NoiseState(mode=mode, anc_level=level, transparency_submode=sub)


def parse_eq(f: Frame) -> Optional[int]:
    if f.vendor != VIVO_VENDOR or f.command not in (ACK_EQ, RSP_EQ):
        return None
    if len(f.payload) < 2 or f.payload[0] != 0:
        return None
    return f.payload[1]


def parse_game_mode(f: Frame) -> Optional[bool]:
    if f.vendor != VIVO_VENDOR or f.command not in (ACK_GAME_MODE, RSP_GAME_MODE):
        return None
    if len(f.payload) < 2 or f.payload[0] != 0:
        return None
    return bool(f.payload[1])


def parse_spatial_audio(f: Frame) -> Optional[SpatialAudioState]:
    if f.vendor != VIVO_VENDOR or f.command not in (ACK_SPATIAL_AUDIO, RSP_SPATIAL_AUDIO):
        return None
    if len(f.payload) < 2 or f.payload[0] != 0:
        return None
    enabled = bool(f.payload[1])
    mode = f.payload[2] if len(f.payload) >= 3 else 0
    return SpatialAudioState(enabled=enabled, mode=mode)


def parse_wear_detection(f: Frame) -> Optional[bool]:
    if f.vendor != VIVO_VENDOR or f.command not in (ACK_WEAR_DETECTION, RSP_WEAR_DETECTION):
        return None
    if len(f.payload) < 2 or f.payload[0] != 0:
        return None
    return bool(f.payload[1])


def parse_wear_state(f: Frame) -> Optional[WearState]:
    if f.vendor != VIVO_VENDOR or f.command != RSP_WEAR_STATE:
        return None
    if len(f.payload) < 2 or f.payload[0] != 0:
        return None
    flags = f.payload[1]
    return WearState(
        left_in_case=bool(flags & 0x01),
        right_in_case=bool(flags & 0x02),
        left_worn=bool(flags & 0x04),
        right_worn=bool(flags & 0x08),
        flags=flags,
    )


def parse_multi_connect(f: Frame) -> Optional[MultiConnectState]:
    if f.vendor != VIVO_VENDOR or f.command != RSP_MULTI_CONNECT:
        return None
    p = f.payload
    if len(p) < 2 or p[0] != 0:
        return None
    count = p[1]
    offset = 2
    devices: List[MultiConnectDevice] = []
    for _ in range(count):
        if offset + 11 > len(p):
            return None
        mac = bytes(p[offset : offset + 6])
        raw3 = bytes(p[offset + 6 : offset + 9])
        st = p[offset + 9]
        nlen = p[offset + 10]
        if offset + 11 + nlen > len(p):
            return None
        name = p[offset + 11 : offset + 11 + nlen].decode("utf-8", errors="replace")
        devices.append(MultiConnectDevice(mac=mac, raw3=raw3, status=st, name=name))
        offset += 11 + nlen
    return MultiConnectState(status=p[0], devices=devices)


def parse_double_tap(f: Frame) -> Optional[Tuple[int, int]]:
    if f.vendor != VIVO_VENDOR or f.command != RSP_DOUBLE_TAP:
        return None
    if len(f.payload) < 3 or f.payload[0] != 0:
        return None
    return f.payload[1], f.payload[2]


def parse_long_press(f: Frame) -> Optional[Tuple[int, int, int]]:
    """Returns (press_type, left_code, right_code)."""
    if f.vendor != VIVO_VENDOR or f.command not in (ACK_LONG_PRESS, RSP_LONG_PRESS):
        return None
    if len(f.payload) < 4 or f.payload[0] != 0:
        return None
    return f.payload[1], f.payload[2], f.payload[3]


def parse_touch_button(f: Frame) -> Optional[Tuple[int, int]]:
    if f.vendor != VIVO_VENDOR or f.command not in (ACK_TOUCH_BUTTON, RSP_TOUCH_BUTTON):
        return None
    if len(f.payload) < 3 or f.payload[0] != 0:
        return None
    return f.payload[1], f.payload[2]


def parse_model(f: Frame) -> Optional[Tuple[str, Optional[str]]]:
    """Parse 0x821B -> (model_code, board_code), e.g. ('DPD2431A', 'VV96D')."""
    if f.vendor != VIVO_VENDOR or f.command != RSP_MODEL:
        return None
    p = f.payload
    if len(p) < 3 or p[0] != 0:
        return None
    mlen = p[1]
    if 2 + mlen > len(p):
        return None
    model_code = p[2 : 2 + mlen].decode("utf-8", errors="replace").rstrip("\x00")
    off = 2 + mlen
    board_code = None
    if off < len(p):
        blen = p[off]
        if off + 1 + blen <= len(p):
            board_code = p[off + 1 : off + 1 + blen].decode("utf-8", errors="replace").rstrip("\x00")
    return model_code, board_code


def parse_features(f: Frame) -> Optional[List[int]]:
    """Parse 0x821C on Air3 Pro -> list of supported FeatureIDs."""
    if f.vendor != VIVO_VENDOR or f.command != RSP_FEATURES:
        return None
    p = f.payload
    if len(p) < 2 or p[0] != 0:
        return None
    return list(p[1:])


def parse_serial(f: Frame) -> Optional[str]:
    if f.vendor != VIVO_VENDOR or f.command != RSP_SERIAL:
        return None
    if len(f.payload) < 2 or f.payload[0] != 0:
        return None
    return f.payload[1:].decode("utf-8", errors="replace").rstrip("\x00")


def parse_telemetry_firmware(f: Frame) -> Optional[str]:
    if f.vendor != VIVO_VENDOR or f.command != EVT_TELEMETRY:
        return None
    text = f.payload.decode("utf-8", errors="replace")
    start = text.find("{")
    end = text.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        data = json.loads(text[start : end + 1])
    except ValueError:
        return None
    ver = data.get("V")
    if isinstance(ver, str) and "." in ver:
        return ver.partition("_")[0]
    return None
