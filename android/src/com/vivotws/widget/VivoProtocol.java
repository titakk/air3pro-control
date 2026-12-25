package com.vivotws.widget;

import java.io.ByteArrayOutputStream;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Calendar;
import java.util.List;
import java.util.UUID;

public final class VivoProtocol {
    public static final UUID GAIA_UUID = UUID.fromString("00000837-d102-11e1-9b23-00025b00a5a5");

    public static final int GAIA_VENDOR = 0x000A;
    public static final int VIVO_VENDOR = 0x001B;

    public static final int CMD_HANDSHAKE = 0x0300;
    public static final int RSP_HANDSHAKE = 0x8300;
    public static final int CMD_BATTERY = 0x0207;
    public static final int RSP_BATTERY = 0x8207;
    public static final int CMD_SET_NOISE = 0x0130;
    public static final int CMD_QUERY_NOISE = 0x0230;
    public static final int ACK_NOISE = 0x8130;
    public static final int RSP_NOISE = 0x8230;
    public static final int CMD_SET_EQ = 0x0118;
    public static final int CMD_QUERY_EQ = 0x0218;
    public static final int ACK_EQ = 0x8118;
    public static final int RSP_EQ = 0x8218;
    public static final int CMD_SET_GAME = 0x0151;
    public static final int CMD_QUERY_GAME = 0x0251;
    public static final int ACK_GAME = 0x8151;
    public static final int RSP_GAME = 0x8251;
    public static final int CMD_SET_SPATIAL = 0x0139;
    public static final int CMD_QUERY_SPATIAL = 0x0239;
    public static final int ACK_SPATIAL = 0x8139;
    public static final int RSP_SPATIAL = 0x8239;
    public static final int CMD_SET_WEAR = 0x0103;
    public static final int CMD_QUERY_WEAR = 0x0203;
    public static final int ACK_WEAR = 0x8103;
    public static final int RSP_WEAR = 0x8203;
    public static final int CMD_QUERY_DUAL = 0x0249;
    public static final int RSP_DUAL = 0x8249;
    public static final int REQ_PEER_TIME = 0x8509;
    public static final int CMD_HOST_TIME = 0x0509;

    public static final int NOISE_ANC = 0;
    public static final int NOISE_OFF = 1;
    public static final int NOISE_TRANS = 2;

    public static final class Frame {
        public final int version;
        public final int vendor;
        public final int command;
        public final byte[] payload;

        public Frame(int version, int vendor, int command, byte[] payload) {
            this.version = version;
            this.vendor = vendor;
            this.command = command;
            this.payload = payload;
        }
    }

    public static final class ConnectedDevice {
        public final String mac;
        public final int status; // 0=offline, 1=connected, 2=active
        public final String name;

        public ConnectedDevice(String mac, int status, String name) {
            this.mac = mac;
            this.status = status;
            this.name = name;
        }
    }

    public static final class Snapshot {
        public int leftBat = -1;
        public int rightBat = -1;
        public int caseBat = -1;
        public int noiseMode = NOISE_OFF;
        public int ancLevel = 4;
        public int transSub = 0;
        public int eqPreset = 0;
        public boolean gameMode = false;
        public boolean spatialAudio = false;
        public boolean wearDetection = true;
        public final List<ConnectedDevice> devices = new ArrayList<>();
        public long updatedAt = 0;
    }

    public static final class FrameDecoder {
        private final ByteArrayOutputStream buf = new ByteArrayOutputStream();

        public List<Frame> feed(byte[] chunk, int len) {
            buf.write(chunk, 0, len);
            byte[] data = buf.toByteArray();
            List<Frame> out = new ArrayList<>();
            int i = 0;
            while (i < data.length) {
                if ((data[i] & 0xFF) != 0xFF) {
                    i++;
                    continue;
                }
                if (i + 4 > data.length) break;
                int flags = data[i + 2] & 0xFF;
                boolean ext = (flags & 0x02) != 0;
                int hsz = ext ? 5 : 4;
                if (i + hsz > data.length) break;
                int plen = ext
                    ? (((data[i + 3] & 0xFF) << 8) | (data[i + 4] & 0xFF))
                    : (data[i + 3] & 0xFF);
                int csz = (flags & 0x01) != 0 ? 1 : 0;
                int total = hsz + 4 + plen + csz;
                if (i + total > data.length) break;
                int vendor = ((data[i + hsz] & 0xFF) << 8) | (data[i + hsz + 1] & 0xFF);
                int cmd = ((data[i + hsz + 2] & 0xFF) << 8) | (data[i + hsz + 3] & 0xFF);
                byte[] pl = new byte[plen];
                System.arraycopy(data, i + hsz + 4, pl, 0, plen);
                out.add(new Frame(data[i + 1] & 0xFF, vendor, cmd, pl));
                i += total;
            }
            buf.reset();
            if (i < data.length) {
                buf.write(data, i, data.length - i);
            }
            return out;
        }
    }

    public static byte[] encode(int ver, int vendor, int cmd, byte[] payload) {
        int plen = payload == null ? 0 : payload.length;
        byte[] out = new byte[8 + plen];
        out[0] = (byte) 0xFF;
        out[1] = (byte) ver;
        out[2] = 0;
        out[3] = (byte) plen;
        out[4] = (byte) ((vendor >> 8) & 0xFF);
        out[5] = (byte) (vendor & 0xFF);
        out[6] = (byte) ((cmd >> 8) & 0xFF);
        out[7] = (byte) (cmd & 0xFF);
        if (plen > 0) {
            System.arraycopy(payload, 0, out, 8, plen);
        }
        return out;
    }

    public static byte[] handshake() { return encode(4, GAIA_VENDOR, CMD_HANDSHAKE, null); }
    public static byte[] queryBattery() { return encode(4, VIVO_VENDOR, CMD_BATTERY, null); }
    public static byte[] queryNoise() { return encode(3, VIVO_VENDOR, CMD_QUERY_NOISE, null); }
    public static byte[] setNoise(int mode, int level, int sub) {
        return encode(3, VIVO_VENDOR, CMD_SET_NOISE, new byte[]{(byte) mode, (byte) level, (byte) sub});
    }
    public static byte[] queryEq() { return encode(3, VIVO_VENDOR, CMD_QUERY_EQ, null); }
    public static byte[] setEq(int eq) { return encode(3, VIVO_VENDOR, CMD_SET_EQ, new byte[]{(byte) eq}); }
    public static byte[] queryGame() { return encode(3, VIVO_VENDOR, CMD_QUERY_GAME, null); }
    public static byte[] setGame(boolean on) { return encode(3, VIVO_VENDOR, CMD_SET_GAME, new byte[]{(byte) (on ? 1 : 0)}); }
    public static byte[] querySpatial() { return encode(3, VIVO_VENDOR, CMD_QUERY_SPATIAL, null); }
    public static byte[] setSpatial(boolean on) { return encode(3, VIVO_VENDOR, CMD_SET_SPATIAL, new byte[]{(byte) (on ? 1 : 0), 0}); }
    public static byte[] queryWear() { return encode(3, VIVO_VENDOR, CMD_QUERY_WEAR, null); }
    public static byte[] setWear(boolean on) { return encode(3, VIVO_VENDOR, CMD_SET_WEAR, new byte[]{(byte) (on ? 1 : 0)}); }
    public static byte[] queryDual() { return encode(3, VIVO_VENDOR, CMD_QUERY_DUAL, null); }

    public static byte[] hostTime() {
        Calendar c = Calendar.getInstance();
        int y = c.get(Calendar.YEAR);
        return encode(3, VIVO_VENDOR, CMD_HOST_TIME, new byte[]{
            (byte) (y / 100), (byte) (y % 100),
            (byte) (c.get(Calendar.MONTH) + 1), (byte) c.get(Calendar.DAY_OF_MONTH),
            (byte) c.get(Calendar.HOUR_OF_DAY), (byte) c.get(Calendar.MINUTE), (byte) c.get(Calendar.SECOND)
        });
    }

    public static void applyFrame(Frame f, Snapshot s) {
        if (f.vendor != VIVO_VENDOR || f.payload.length == 0 || (f.payload[0] & 0xFF) != 0) return;
        byte[] p = f.payload;
        if (f.command == RSP_BATTERY && p.length >= 4) {
            int l = p[1] & 0xFF, r = p[2] & 0xFF, c = p[3] & 0xFF;
            s.leftBat = l <= 100 ? l : -1;
            s.rightBat = r <= 100 ? r : -1;
            s.caseBat = c <= 100 ? c : -1;
        } else if ((f.command == ACK_NOISE || f.command == RSP_NOISE) && p.length >= 2) {
            s.noiseMode = p[1] & 0xFF;
            if (p.length >= 3) s.ancLevel = p[2] & 0xFF;
            if (p.length >= 4) s.transSub = p[3] & 0xFF;
        } else if ((f.command == ACK_EQ || f.command == RSP_EQ) && p.length >= 2) {
            s.eqPreset = p[1] & 0xFF;
        } else if ((f.command == ACK_GAME || f.command == RSP_GAME) && p.length >= 2) {
            s.gameMode = (p[1] & 0xFF) != 0;
        } else if ((f.command == ACK_SPATIAL || f.command == RSP_SPATIAL) && p.length >= 2) {
            s.spatialAudio = (p[1] & 0xFF) != 0;
        } else if ((f.command == ACK_WEAR || f.command == RSP_WEAR) && p.length >= 2) {
            s.wearDetection = (p[1] & 0xFF) != 0;
        } else if (f.command == RSP_DUAL && p.length >= 2) {
            int cnt = p[1] & 0xFF;
            int off = 2;
            s.devices.clear();
            for (int k = 0; k < cnt && off + 11 <= p.length; k++) {
                String mac = String.format("%02X:%02X:%02X:%02X:%02X:%02X",
                    p[off] & 0xFF, p[off + 1] & 0xFF, p[off + 2] & 0xFF,
                    p[off + 3] & 0xFF, p[off + 4] & 0xFF, p[off + 5] & 0xFF);
                int st = p[off + 9] & 0xFF;
                int nlen = p[off + 10] & 0xFF;
                if (off + 11 + nlen > p.length) break;
                String name = new String(p, off + 11, nlen, StandardCharsets.UTF_8);
                s.devices.add(new ConnectedDevice(mac, st, name));
                off += 11 + nlen;
            }
        }
    }

    public static String noiseLabel(int mode) {
        if (mode == NOISE_ANC) return "降噪";
        if (mode == NOISE_TRANS) return "通透";
        return "关闭";
    }

    public static String depthLabel(int level) {
        switch (level) {
            case 1: return "轻度";
            case 2: return "均衡";
            case 3: return "深度";
            default: return "智能动态";
        }
    }
}
