"""Zero-dependency CLI for vivo TWS Air3 Pro."""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict
from typing import Any

from vivo_tws import (
    AncLevel,
    EqPreset,
    NoiseMode,
    VivoTwsClient,
    discover_vivo_devices,
)

_NOISE_NAMES = {
    NoiseMode.ANC: "降噪",
    NoiseMode.OFF: "关闭",
    NoiseMode.TRANSPARENCY: "通透",
}
_ANC_LEVEL_MAP = {
    "mild": AncLevel.MILD,
    "balanced": AncLevel.BALANCED,
    "deep": AncLevel.DEEP,
    "adaptive": AncLevel.ADAPTIVE,
}
_ANC_LEVEL_NAMES = {
    AncLevel.MILD: "轻度(1)",
    AncLevel.BALANCED: "均衡(2)",
    AncLevel.DEEP: "深度(3)",
    AncLevel.ADAPTIVE: "智能动态(4)",
}
_EQ_MAP = {
    "standard": EqPreset.STANDARD,
    "vocal": EqPreset.CLEAR_VOICE,
    "bass": EqPreset.MEGA_BASS,
    "treble": EqPreset.CLEAR_TREBLE,
    "audiobook": EqPreset.AUDIOBOOK,
}
_EQ_NAMES = {
    EqPreset.STANDARD: "标准",
    EqPreset.CLEAR_VOICE: "清澈人声",
    EqPreset.MEGA_BASS: "超重低音",
    EqPreset.CLEAR_TREBLE: "清亮高音",
    EqPreset.AUDIOBOOK: "悠扬听书",
}
_MC_STATUS_NAMES = {0: "未连接", 1: "已连接(非活跃)", 2: "已连接(活跃播放)"}


def _json_default(obj: Any) -> Any:
    if isinstance(obj, bytes):
        return ":".join(f"{b:02X}" for b in obj)
    return str(obj)


def _dump_json(data: Any) -> None:
    print(json.dumps(data, ensure_ascii=False, indent=2, default=_json_default))


def _print_dual(mc) -> None:
    if not mc:
        print("多设备列表: 读取失败")
        return
    print(f"多设备列表 ({len(mc.devices)} 台):")
    for d in mc.devices:
        st = _MC_STATUS_NAMES.get(d.status, f"未知({d.status})")
        print(f"  - {d.name} [{d.mac_str}] -> {st}")


def main(argv: list[str] | None = None) -> int:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--mac", help="指定耳机蓝牙 MAC (默认自动发现)")
    common.add_argument("--json", action="store_true", help="输出 JSON 格式")

    parser = argparse.ArgumentParser(prog="vivo-tws", description="vivo TWS 耳机控制 CLI", parents=[common])
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("devices", help="列出已配对的 vivo/iQOO TWS 耳机", parents=[common])
    sub.add_parser("status", help="读取耳机完整状态", parents=[common])
    sub.add_parser("battery", help="读取电量", parents=[common])

    p_anc = sub.add_parser("anc", help="查询或切换降噪模式", parents=[common])
    p_anc.add_argument("mode", nargs="?", default="status", choices=["status", "on", "off", "trans"])
    p_anc.add_argument("--level", choices=list(_ANC_LEVEL_MAP.keys()), help="降噪深度")
    p_anc.add_argument("--vocal-trans", action="store_true", help="通透人声增强 (sub=1)")

    p_eq = sub.add_parser("eq", help="查询或切换 EQ 音效", parents=[common])
    p_eq.add_argument("preset", nargs="?", default="status", choices=["status", *_EQ_MAP.keys()])

    p_game = sub.add_parser("game", help="查询或开关游戏低延迟", parents=[common])
    p_game.add_argument("state", nargs="?", default="status", choices=["status", "on", "off"])

    p_sp = sub.add_parser("spatial", help="查询或开关空间音频", parents=[common])
    p_sp.add_argument("state", nargs="?", default="status", choices=["status", "on", "off"])
    p_sp.add_argument("--mode", type=int, default=0, help="空间音频子模式字节")

    p_wear = sub.add_parser("wear", help="查询或开关佩戴检测", parents=[common])
    p_wear.add_argument("state", nargs="?", default="status", choices=["status", "on", "off"])

    sub.add_parser("dual", help="只读查看多设备连接状态", parents=[common])

    p_find = sub.add_parser("find", help="查找耳机响铃", parents=[common])
    p_find.add_argument("state", nargs="?", default="on", choices=["on", "off"])

    p_raw = sub.add_parser("raw", help="发送原始 GAIA 命令", parents=[common])
    p_raw.add_argument("cmd_hex", help="4 位十六进制命令字，如 0230")
    p_raw.add_argument("payload_hex", nargs="?", default="", help="十六进制 payload，如 000400")
    p_raw.add_argument("--ver", type=int, default=3, help="GAIA 版本 (3 或 4)")
    p_raw.add_argument("--vendor", default="001B", help="厂商 ID (默认 001B)")

    args = parser.parse_args(argv)

    if args.cmd == "devices":
        devs = discover_vivo_devices()
        if args.json:
            _dump_json([asdict(d) for d in devs])
        else:
            if not devs:
                print("未找到已配对的 vivo/iQOO TWS 设备")
            for d in devs:
                print(f"{d.name}  [{d.mac}]")
        return 0

    with VivoTwsClient(mac=args.mac) as tws:
        if args.cmd == "status":
            st = tws.get_status()
            if args.json:
                _dump_json(asdict(st))
            else:
                print(f"型号: {st.info.model_code} ({st.info.board_code}) | SN: {st.info.serial} | 固件: {st.info.firmware or '未知'}")
                if st.battery:
                    print(f"电量: 左 {st.battery.left_percent}% | 右 {st.battery.right_percent}% | 仓 {st.battery.case_percent}%")
                if st.noise:
                    lvl = _ANC_LEVEL_NAMES.get(st.noise.anc_level, str(st.noise.anc_level))
                    print(f"降噪: {_NOISE_NAMES.get(st.noise.mode)} | 深度 {lvl} | 通透子模式 {st.noise.transparency_submode}")
                if st.eq_preset is not None:
                    print(f"音效: {_EQ_NAMES.get(st.eq_preset, st.eq_preset)}")
                print(f"游戏低延迟: {'开' if st.game_mode else '关'} | 佩戴检测: {'开' if st.wear_detection_enabled else '关'}")
                if st.spatial_audio:
                    print(f"空间音频: {'开' if st.spatial_audio.enabled else '关'} (mode={st.spatial_audio.mode})")
                if st.wear_state:
                    print(f"佩戴状态: 左={st.wear_state.left_label}, 右={st.wear_state.right_label}")
                _print_dual(st.dual_devices)
            return 0

        if args.cmd == "battery":
            b = tws.get_battery()
            if args.json:
                _dump_json(asdict(b) if b else None)
            else:
                print(f"左 {b.left_percent}% | 右 {b.right_percent}% | 仓 {b.case_percent}%" if b else "读取失败")
            return 0

        if args.cmd == "anc":
            if args.mode == "status":
                ns = tws.get_noise()
            else:
                mode_map = {"on": NoiseMode.ANC, "off": NoiseMode.OFF, "trans": NoiseMode.TRANSPARENCY}
                lvl = _ANC_LEVEL_MAP[args.level] if args.level else None
                sub = 1 if args.vocal_trans else (0 if args.mode == "trans" else None)
                ns = tws.set_noise(mode_map[args.mode], anc_level=lvl, transparency_submode=sub)
            if args.json:
                _dump_json(asdict(ns) if ns else None)
            elif ns:
                print(f"降噪: {_NOISE_NAMES.get(ns.mode)} | 深度 {_ANC_LEVEL_NAMES.get(ns.anc_level, ns.anc_level)} | 通透子模式 {ns.transparency_submode}")
            return 0

        if args.cmd == "eq":
            val = tws.get_eq() if args.preset == "status" else tws.set_eq(_EQ_MAP[args.preset])
            if args.json:
                _dump_json({"eq": val, "label": _EQ_NAMES.get(val, str(val))})
            else:
                print(f"音效: {_EQ_NAMES.get(val, val)}")
            return 0

        if args.cmd == "game":
            val = tws.get_game_mode() if args.state == "status" else tws.set_game_mode(args.state == "on")
            if args.json:
                _dump_json({"game_mode": val})
            else:
                print(f"游戏低延迟: {'开' if val else '关'}")
            return 0

        if args.cmd == "spatial":
            sp = tws.get_spatial_audio() if args.state == "status" else tws.set_spatial_audio(args.state == "on", args.mode)
            if args.json:
                _dump_json(asdict(sp) if sp else None)
            elif sp:
                print(f"空间音频: {'开' if sp.enabled else '关'} (mode={sp.mode})")
            return 0

        if args.cmd == "wear":
            if args.state == "status":
                en = tws.get_wear_detection()
                ws = tws.get_wear_state()
                if args.json:
                    _dump_json({"enabled": en, "state": asdict(ws) if ws else None})
                else:
                    print(f"佩戴检测: {'开' if en else '关'}" + (f" | 左={ws.left_label}, 右={ws.right_label}" if ws else ""))
            else:
                en = tws.set_wear_detection(args.state == "on")
                _dump_json({"enabled": en}) if args.json else print(f"佩戴检测: {'开' if en else '关'}")
            return 0

        if args.cmd == "dual":
            mc = tws.get_dual_devices()
            _dump_json(asdict(mc) if mc else None) if args.json else _print_dual(mc)
            return 0

        if args.cmd == "find":
            ok = tws.find_earbuds(args.state == "on")
            _dump_json({"ringing": args.state == "on", "ack": ok}) if args.json else print("已发送" if ok else "无 ACK")
            return 0

        if args.cmd == "raw":
            frames = tws.send_raw(
                command=int(args.cmd_hex, 16),
                payload=bytes.fromhex(args.payload_hex) if args.payload_hex else b"",
                version=args.ver,
                vendor=int(args.vendor, 16),
            )
            out = [{"ver": f.version, "vendor": f"{f.vendor:04X}", "cmd": f"{f.command:04X}", "payload": f.payload.hex()} for f in frames]
            _dump_json(out) if args.json else print(out)
            return 0

    return 0


if __name__ == "__main__":
    sys.exit(main())
