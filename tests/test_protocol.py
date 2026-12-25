"""Unit tests for vivo TWS GAIA protocol codec using live Air3 Pro captures."""

import unittest

from vivo_tws.protocol import (
    RSP_BATTERY,
    RSP_EQ,
    RSP_FEATURES,
    RSP_GAME_MODE,
    RSP_HANDSHAKE,
    RSP_MODEL,
    RSP_MULTI_CONNECT,
    RSP_NOISE,
    RSP_SPATIAL_AUDIO,
    RSP_WEAR_STATE,
    AncLevel,
    FrameDecoder,
    NoiseMode,
    encode_frame,
    encode_host_time,
    encode_set_noise,
    encode_set_spatial_audio,
    parse_battery,
    parse_eq,
    parse_features,
    parse_game_mode,
    parse_model,
    parse_multi_connect,
    parse_noise,
    parse_spatial_audio,
    parse_telemetry_firmware,
    parse_wear_state,
)


class TestProtocolCodec(unittest.TestCase):
    def test_split_and_coalesced_frames_with_noise_preamble(self) -> None:
        f1 = encode_frame(4, 0x000A, 0x8300, bytes.fromhex("00030301"))
        f2 = encode_frame(3, 0x001B, 0x8207, bytes.fromhex("005e5eff00"))
        stream = b"\x12\x34" + f1 + f2
        dec = FrameDecoder()
        got = dec.feed(stream[:5]) + dec.feed(stream[5:12]) + dec.feed(stream[12:])
        self.assertEqual(len(got), 2)
        self.assertEqual(got[0].command, RSP_HANDSHAKE)
        self.assertEqual(got[1].command, RSP_BATTERY)

    def test_checksum_and_length_extension(self) -> None:
        payload = bytes(range(256))
        raw = encode_frame(3, 0x001B, 0x0224, payload, flags=0x01)
        dec = FrameDecoder()
        frames = dec.feed(raw)
        self.assertEqual(len(frames), 1)
        self.assertEqual(frames[0].payload, payload)

        corrupted = bytearray(raw)
        corrupted[-1] ^= 0xFF
        self.assertEqual(dec.feed(bytes(corrupted)), [])

    def test_live_air3_pro_captures(self) -> None:
        dec = FrameDecoder()

        # Battery: 94% / 94% / case unknown
        f_bat = dec.feed(bytes.fromhex("ff030005001b8207005e5eff00"))[0]
        bat = parse_battery(f_bat)
        self.assertIsNotNone(bat)
        self.assertEqual((bat.left_percent, bat.right_percent, bat.case_percent), (94, 94, None))
        self.assertFalse(bat.left_charging or bat.right_charging or bat.case_charging)

        # Noise: OFF, level 4, trans sub 0
        f_noise = dec.feed(bytes.fromhex("ff030004001b823000010400"))[0]
        ns = parse_noise(f_noise)
        self.assertIsNotNone(ns)
        self.assertEqual(ns.mode, NoiseMode.OFF)
        self.assertEqual(ns.anc_level, AncLevel.ADAPTIVE)
        self.assertEqual(ns.transparency_submode, 0)

        # EQ: Clear Voice
        f_eq = dec.feed(bytes.fromhex("ff030002001b82180001"))[0]
        self.assertEqual(parse_eq(f_eq), 1)

        # Game Mode: On
        f_gm = dec.feed(bytes.fromhex("ff030002001b82510001"))[0]
        self.assertTrue(parse_game_mode(f_gm))

        # Spatial Audio: On, mode 0
        f_sp = dec.feed(bytes.fromhex("ff030003001b8239000100"))[0]
        sp = parse_spatial_audio(f_sp)
        self.assertIsNotNone(sp)
        self.assertTrue(sp.enabled)
        self.assertEqual(sp.mode, 0)

        # Model & Features
        f_mod = dec.feed(bytes.fromhex("ff030010001b821b00084450443234333141055656393644"))[0]
        self.assertEqual(parse_model(f_mod), ("DPD2431A", "VV96D"))

        f_feat = dec.feed(bytes.fromhex("ff03000d001b821c000102030405090c0d11121513"))[0]
        self.assertEqual(parse_features(f_feat), [1, 2, 3, 4, 5, 9, 12, 13, 17, 18, 21, 19])

        # Wear state flags: 0x0C = both worn, 0x03 = both in case
        f_w = dec.feed(encode_frame(3, 0x001B, RSP_WEAR_STATE, b"\x00\x0c"))[0]
        ws = parse_wear_state(f_w)
        self.assertTrue(ws.left_worn and ws.right_worn)
        self.assertFalse(ws.left_in_case or ws.right_in_case)

        # Multi-connect table (synthetic anonymized sample)
        dev1_name = "Phone Demo".encode("utf-8")
        dev2_name = "Laptop Demo".encode("utf-8")
        mc_payload = (
            bytes([0x00, 0x02])
            + bytes.fromhex("aabbcc1122335a020c01")
            + bytes([len(dev1_name)])
            + dev1_name
            + bytes.fromhex("ddeeff4455662a410c02")
            + bytes([len(dev2_name)])
            + dev2_name
        )
        f_mc = dec.feed(encode_frame(3, 0x001B, RSP_MULTI_CONNECT, mc_payload))[0]
        self.assertEqual(f_mc.command, RSP_MULTI_CONNECT)
        mc = parse_multi_connect(f_mc)
        self.assertIsNotNone(mc)
        self.assertEqual(len(mc.devices), 2)
        self.assertEqual(mc.devices[0].name, "Phone Demo")
        self.assertEqual(mc.devices[0].status, 1)
        self.assertEqual(mc.devices[1].name, "Laptop Demo")
        self.assertEqual(mc.devices[1].status, 2)

        # Telemetry firmware extraction
        f_tel = dec.feed(
            bytes.fromhex(
                "ff0300bb001b82240000ba7b226576656e744964223a22413130327c3130303632222c"
                "22706172616d73223a7b22726573756c74223a2232222c226661696c5f726561736f6e5f3122"
                "3a2231222c226661696c5f726561736f6e5f32223a2230222c226661696c5f726561736f6e5f3322"
                "3a2230227d2c2256223a22362e35352e33355f362e35352e3335222c2243223a2239395f3939222c"
                "2250223a22335f33222c2242223a22315f31222c2241223a2230222c2244223a22333137373031227d00"
            )
        )[0]
        self.assertEqual(parse_telemetry_firmware(f_tel), "6.55.35")

    def test_encoders(self) -> None:
        self.assertEqual(
            encode_set_noise(NoiseMode.ANC, AncLevel.DEEP, 0).hex(),
            "ff030003001b0130000300",
        )
        self.assertEqual(
            encode_set_spatial_audio(True, 0).hex(),
            "ff030002001b01390100",
        )
        from datetime import datetime
        t_pkt = encode_host_time(datetime(2026, 12, 22, 0, 10, 5))
        self.assertEqual(t_pkt.hex(), "ff030007001b0509141a0c16000a05")


if __name__ == "__main__":
    unittest.main()
