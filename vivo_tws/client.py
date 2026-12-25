"""High-level on-demand short-connection client for vivo TWS earbuds."""

from __future__ import annotations

import time
from typing import Callable, List, Optional, Tuple

from .protocol import (
    ACK_EQ,
    ACK_FIND_EARBUDS,
    ACK_GAME_MODE,
    ACK_LONG_PRESS,
    ACK_NOISE,
    ACK_SPATIAL_AUDIO,
    ACK_TOUCH_BUTTON,
    ACK_WEAR_DETECTION,
    EVT_TELEMETRY,
    REQ_PEER_TIME,
    RSP_BATTERY,
    RSP_DOUBLE_TAP,
    RSP_EQ,
    RSP_FEATURES,
    RSP_GAME_MODE,
    RSP_HANDSHAKE,
    RSP_LONG_PRESS,
    RSP_MODEL,
    RSP_MULTI_CONNECT,
    RSP_NOISE,
    RSP_SERIAL,
    RSP_SPATIAL_AUDIO,
    RSP_TOUCH_BUTTON,
    RSP_WEAR_DETECTION,
    RSP_WEAR_STATE,
    VER_CONTROL,
    VIVO_VENDOR,
    AncLevel,
    BatteryState,
    DeviceInfo,
    DeviceStatus,
    Frame,
    FrameDecoder,
    GestureConfig,
    MultiConnectState,
    NoiseMode,
    NoiseState,
    SpatialAudioState,
    WearState,
    encode_find_earbuds,
    encode_frame,
    encode_handshake,
    encode_host_time,
    encode_query_battery,
    encode_query_double_tap,
    encode_query_eq,
    encode_query_features,
    encode_query_game_mode,
    encode_query_long_press,
    encode_query_model,
    encode_query_multi_connect,
    encode_query_noise,
    encode_query_serial,
    encode_query_spatial_audio,
    encode_query_touch_button,
    encode_query_wear_detection,
    encode_query_wear_state,
    encode_set_double_tap,
    encode_set_eq,
    encode_set_game_mode,
    encode_set_long_press,
    encode_set_noise,
    encode_set_spatial_audio,
    encode_set_touch_button,
    encode_set_wear_detection,
    parse_battery,
    parse_double_tap,
    parse_eq,
    parse_features,
    parse_game_mode,
    parse_long_press,
    parse_model,
    parse_multi_connect,
    parse_noise,
    parse_serial,
    parse_spatial_audio,
    parse_telemetry_firmware,
    parse_touch_button,
    parse_wear_detection,
    parse_wear_state,
)
from .transport_win import WinRfcommTransport, discover_vivo_devices


class VivoTwsClient:
    """Short-lived RFCOMM client: connect -> handshake -> command(s) -> close."""

    def __init__(self, mac: Optional[str] = None, timeout: float = 1.2) -> None:
        self.mac = mac or self._resolve_default_mac()
        self.timeout = timeout
        self._transport = WinRfcommTransport(self.mac, timeout=timeout)
        self._decoder = FrameDecoder()
        self._handshaken = False
        self._cached_firmware: Optional[str] = None
        self._cached_mc: Optional[MultiConnectState] = None

    @staticmethod
    def _resolve_default_mac() -> str:
        devs = discover_vivo_devices()
        if not devs:
            raise RuntimeError("未在 Windows 已配对设备中找到 vivo/iQOO TWS 耳机")
        return devs[0].mac

    def connect(self) -> None:
        if not self._transport.connected:
            self._transport.connect()
        if not self._handshaken:
            frames = self._exchange(encode_handshake(), wait=0.6, match=lambda f: f.command == RSP_HANDSHAKE)
            if not any(f.command == RSP_HANDSHAKE for f in frames):
                self.close()
                raise TimeoutError("GAIA 握手 (0x0300) 超时，请确认耳机已连接且未被其他程序占用")
            self._handshaken = True

    def close(self) -> None:
        self._handshaken = False
        self._decoder.reset()
        self._transport.close()

    def __enter__(self) -> "VivoTwsClient":
        self.connect()
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()

    def _absorb_unsolicited(self, frames: List[Frame]) -> None:
        for f in frames:
            if f.vendor != VIVO_VENDOR:
                continue
            if f.command == REQ_PEER_TIME:
                self._transport.send(encode_host_time())
            elif f.command == EVT_TELEMETRY:
                fw = parse_telemetry_firmware(f)
                if fw:
                    self._cached_firmware = fw
            elif f.command == RSP_MULTI_CONNECT:
                mc = parse_multi_connect(f)
                if mc:
                    self._cached_mc = mc

    def _exchange(
        self,
        packet: bytes,
        wait: Optional[float] = None,
        match: Optional[Callable[[Frame], bool]] = None,
    ) -> List[Frame]:
        self.connect() if self._handshaken else None
        self._transport.send(packet)
        deadline = time.monotonic() + (self.timeout if wait is None else wait)
        collected: List[Frame] = []
        while time.monotonic() < deadline:
            remaining = max(0.05, deadline - time.monotonic())
            chunk = self._transport.recv(timeout=min(remaining, 0.25))
            if not chunk:
                if match and any(match(f) for f in collected):
                    break
                continue
            frames = self._decoder.feed(chunk)
            self._absorb_unsolicited(frames)
            collected.extend(frames)
            if match and any(match(f) for f in collected):
                break
        return collected

    def _query(self, packet: bytes, expected_cmd: int, wait: float = 0.6) -> Optional[Frame]:
        frames = self._exchange(packet, wait=wait, match=lambda f: f.command == expected_cmd)
        for f in reversed(frames):
            if f.command == expected_cmd:
                return f
        return None

    # ---- Queries & Controls ----

    def get_battery(self) -> Optional[BatteryState]:
        self.connect()
        f = self._query(encode_query_battery(), RSP_BATTERY)
        return parse_battery(f) if f else None

    def get_noise(self) -> Optional[NoiseState]:
        self.connect()
        f = self._query(encode_query_noise(), RSP_NOISE)
        return parse_noise(f) if f else None

    def set_noise(
        self,
        mode: NoiseMode,
        anc_level: Optional[int] = None,
        transparency_submode: Optional[int] = None,
    ) -> Optional[NoiseState]:
        self.connect()
        if anc_level is None or transparency_submode is None:
            cur = self.get_noise()
            if cur:
                if anc_level is None:
                    anc_level = cur.anc_level
                if transparency_submode is None:
                    transparency_submode = cur.transparency_submode
        level = AncLevel.ADAPTIVE if anc_level is None else anc_level
        sub = 0 if transparency_submode is None else transparency_submode
        pkt = encode_set_noise(mode, level, sub)
        frames = self._exchange(pkt, wait=0.6, match=lambda f: f.command in (ACK_NOISE, RSP_NOISE))
        for f in reversed(frames):
            parsed = parse_noise(f)
            if parsed:
                return parsed
        return self.get_noise()

    def get_eq(self) -> Optional[int]:
        self.connect()
        f = self._query(encode_query_eq(), RSP_EQ)
        return parse_eq(f) if f else None

    def set_eq(self, preset: int) -> Optional[int]:
        self.connect()
        frames = self._exchange(encode_set_eq(preset), wait=0.5, match=lambda f: f.command in (ACK_EQ, RSP_EQ))
        for f in reversed(frames):
            val = parse_eq(f)
            if val is not None:
                return val
        return self.get_eq()

    def get_game_mode(self) -> Optional[bool]:
        self.connect()
        f = self._query(encode_query_game_mode(), RSP_GAME_MODE)
        return parse_game_mode(f) if f else None

    def set_game_mode(self, enabled: bool) -> Optional[bool]:
        self.connect()
        frames = self._exchange(
            encode_set_game_mode(enabled),
            wait=0.5,
            match=lambda f: f.command in (ACK_GAME_MODE, RSP_GAME_MODE),
        )
        for f in reversed(frames):
            val = parse_game_mode(f)
            if val is not None:
                return val
        return self.get_game_mode()

    def get_spatial_audio(self) -> Optional[SpatialAudioState]:
        self.connect()
        f = self._query(encode_query_spatial_audio(), RSP_SPATIAL_AUDIO)
        return parse_spatial_audio(f) if f else None

    def set_spatial_audio(self, enabled: bool, mode: int = 0) -> Optional[SpatialAudioState]:
        self.connect()
        frames = self._exchange(
            encode_set_spatial_audio(enabled, mode),
            wait=0.5,
            match=lambda f: f.command in (ACK_SPATIAL_AUDIO, RSP_SPATIAL_AUDIO),
        )
        for f in reversed(frames):
            val = parse_spatial_audio(f)
            if val is not None:
                return val
        return self.get_spatial_audio()

    def get_wear_detection(self) -> Optional[bool]:
        self.connect()
        f = self._query(encode_query_wear_detection(), RSP_WEAR_DETECTION)
        return parse_wear_detection(f) if f else None

    def set_wear_detection(self, enabled: bool) -> Optional[bool]:
        self.connect()
        frames = self._exchange(
            encode_set_wear_detection(enabled),
            wait=0.5,
            match=lambda f: f.command in (ACK_WEAR_DETECTION, RSP_WEAR_DETECTION),
        )
        for f in reversed(frames):
            val = parse_wear_detection(f)
            if val is not None:
                return val
        return self.get_wear_detection()

    def get_wear_state(self) -> Optional[WearState]:
        self.connect()
        f = self._query(encode_query_wear_state(), RSP_WEAR_STATE)
        return parse_wear_state(f) if f else None

    def get_dual_devices(self) -> Optional[MultiConnectState]:
        """Read-only query of paired devices and connection status (0x0249)."""
        self.connect()
        f = self._query(encode_query_multi_connect(), RSP_MULTI_CONNECT, wait=0.7)
        if f:
            mc = parse_multi_connect(f)
            if mc:
                self._cached_mc = mc
                return mc
        return self._cached_mc

    def get_gestures(self) -> GestureConfig:
        self.connect()
        cfg = GestureConfig()
        f_dt = self._query(encode_query_double_tap(), RSP_DOUBLE_TAP)
        if f_dt:
            dt = parse_double_tap(f_dt)
            if dt:
                cfg.left_double_tap, cfg.right_double_tap = dt
        f_lp = self._query(encode_query_long_press(5), RSP_LONG_PRESS)
        if f_lp:
            lp = parse_long_press(f_lp)
            if lp:
                cfg.long_press_left, cfg.long_press_right = lp[1], lp[2]
        f_tp = self._query(encode_query_long_press(6), RSP_LONG_PRESS)
        if f_tp:
            tp = parse_long_press(f_tp)
            if tp:
                cfg.triple_press_left, cfg.triple_press_right = tp[1], tp[2]
        f_tb = self._query(encode_query_touch_button(), RSP_TOUCH_BUTTON)
        if f_tb:
            tb = parse_touch_button(f_tb)
            if tb:
                cfg.touch_button_func = tb[1]
        return cfg

    def set_double_tap(self, side: str, action: int) -> Optional[Tuple[int, int]]:
        self.connect()
        self._exchange(encode_set_double_tap(side, action), wait=0.4)
        f = self._query(encode_query_double_tap(), RSP_DOUBLE_TAP)
        return parse_double_tap(f) if f else None

    def set_long_press_cycle(self, left_code: int, right_code: int, press_type: int = 5) -> Optional[Tuple[int, int, int]]:
        self.connect()
        frames = self._exchange(
            encode_set_long_press(left_code, right_code, press_type),
            wait=0.5,
            match=lambda f: f.command in (ACK_LONG_PRESS, RSP_LONG_PRESS),
        )
        for f in reversed(frames):
            parsed = parse_long_press(f)
            if parsed:
                return parsed
        return None

    def set_touch_button(self, func_code: int) -> Optional[Tuple[int, int]]:
        self.connect()
        frames = self._exchange(
            encode_set_touch_button(func_code),
            wait=0.5,
            match=lambda f: f.command in (ACK_TOUCH_BUTTON, RSP_TOUCH_BUTTON),
        )
        for f in reversed(frames):
            parsed = parse_touch_button(f)
            if parsed:
                return parsed
        return None

    def find_earbuds(self, ring: bool = True) -> bool:
        self.connect()
        frames = self._exchange(
            encode_find_earbuds(ring),
            wait=0.5,
            match=lambda f: f.command == ACK_FIND_EARBUDS,
        )
        return any(f.command == ACK_FIND_EARBUDS for f in frames)

    def get_info(self) -> DeviceInfo:
        self.connect()
        info = DeviceInfo(firmware=self._cached_firmware)
        f_m = self._query(encode_query_model(), RSP_MODEL)
        if f_m:
            m = parse_model(f_m)
            if m:
                info.model_code, info.board_code = m
        f_f = self._query(encode_query_features(), RSP_FEATURES)
        if f_f:
            feats = parse_features(f_f)
            if feats is not None:
                info.supported_features = feats
        f_s = self._query(encode_query_serial(), RSP_SERIAL)
        if f_s:
            info.serial = parse_serial(f_s)
        if not info.firmware:
            info.firmware = self._cached_firmware
        return info

    def get_status(self) -> DeviceStatus:
        self.connect()
        return DeviceStatus(
            info=self.get_info(),
            battery=self.get_battery(),
            noise=self.get_noise(),
            eq_preset=self.get_eq(),
            game_mode=self.get_game_mode(),
            spatial_audio=self.get_spatial_audio(),
            wear_detection_enabled=self.get_wear_detection(),
            wear_state=self.get_wear_state(),
            dual_devices=self.get_dual_devices(),
            gestures=self.get_gestures(),
        )

    def send_raw(
        self,
        command: int,
        payload: bytes = b"",
        version: int = VER_CONTROL,
        vendor: int = VIVO_VENDOR,
        wait: float = 0.6,
    ) -> List[Frame]:
        self.connect()
        pkt = encode_frame(version, vendor, command, payload)
        return self._exchange(pkt, wait=wait)
