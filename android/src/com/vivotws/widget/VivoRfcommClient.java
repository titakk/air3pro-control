package com.vivotws.widget;

import android.Manifest;
import android.bluetooth.BluetoothAdapter;
import android.bluetooth.BluetoothDevice;
import android.bluetooth.BluetoothManager;
import android.bluetooth.BluetoothSocket;
import android.content.Context;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import java.io.InputStream;
import java.io.OutputStream;
import java.util.List;
import java.util.Set;

public final class VivoRfcommClient {
    private static final String PREFS = "tws_cache";

    public interface SessionTask {
        void run(BluetoothSocket sock, InputStream in, OutputStream out, VivoProtocol.FrameDecoder dec, VivoProtocol.Snapshot snap) throws Exception;
    }

    public static boolean hasPermission(Context ctx) {
        return ctx.checkSelfPermission(Manifest.permission.BLUETOOTH_CONNECT) == PackageManager.PERMISSION_GRANTED;
    }

    public static BluetoothDevice findBondedVivo(Context ctx) {
        BluetoothManager bm = ctx.getSystemService(BluetoothManager.class);
        if (bm == null) return null;
        BluetoothAdapter adapter = bm.getAdapter();
        if (adapter == null) return null;
        Set<BluetoothDevice> bonded = adapter.getBondedDevices();
        if (bonded == null) return null;
        for (BluetoothDevice d : bonded) {
            String name = d.getName();
            if (name == null) continue;
            String low = name.toLowerCase().replace(" ", "");
            if (low.contains("vivotws") || low.contains("iqootws")) {
                return d;
            }
        }
        return null;
    }

    public static synchronized VivoProtocol.Snapshot runSession(Context ctx, boolean fullRefresh, SessionTask task) throws Exception {
        if (!hasPermission(ctx)) {
            throw new SecurityException("未授予蓝牙权限");
        }
        BluetoothDevice dev = findBondedVivo(ctx);
        if (dev == null) {
            throw new IllegalStateException("未找到已配对的 vivo TWS 耳机");
        }

        SnapshotHolder holder = new SnapshotHolder();
        holder.snap = loadCache(ctx);

        BluetoothSocket sock = null;
        try {
            try {
                sock = dev.createRfcommSocketToServiceRecord(VivoProtocol.GAIA_UUID);
                sock.connect();
            } catch (Exception e) {
                if (sock != null) try { sock.close(); } catch (Exception ignored) {}
                sock = dev.createInsecureRfcommSocketToServiceRecord(VivoProtocol.GAIA_UUID);
                sock.connect();
            }

            InputStream in = sock.getInputStream();
            OutputStream out = sock.getOutputStream();
            VivoProtocol.FrameDecoder dec = new VivoProtocol.FrameDecoder();

            // Handshake
            if (!exchange(in, out, dec, VivoProtocol.handshake(), holder.snap, VivoProtocol.RSP_HANDSHAKE, 700)) {
                throw new IllegalStateException("耳机未响应握手 (请确认耳机已连接手机)");
            }

            if (task != null) {
                task.run(sock, in, out, dec, holder.snap);
            }

            // Always fetch battery & noise; fullRefresh fetches EQ/game/spatial/wear/devices too
            exchange(in, out, dec, VivoProtocol.queryBattery(), holder.snap, VivoProtocol.RSP_BATTERY, 450);
            exchange(in, out, dec, VivoProtocol.queryNoise(), holder.snap, VivoProtocol.RSP_NOISE, 450);
            if (fullRefresh) {
                exchange(in, out, dec, VivoProtocol.queryEq(), holder.snap, VivoProtocol.RSP_EQ, 350);
                exchange(in, out, dec, VivoProtocol.queryGame(), holder.snap, VivoProtocol.RSP_GAME, 350);
                exchange(in, out, dec, VivoProtocol.querySpatial(), holder.snap, VivoProtocol.RSP_SPATIAL, 350);
                exchange(in, out, dec, VivoProtocol.queryWear(), holder.snap, VivoProtocol.RSP_WEAR, 350);
                exchange(in, out, dec, VivoProtocol.queryDual(), holder.snap, VivoProtocol.RSP_DUAL, 500);
            } else {
                exchange(in, out, dec, VivoProtocol.queryDual(), holder.snap, VivoProtocol.RSP_DUAL, 400);
            }

            holder.snap.updatedAt = System.currentTimeMillis();
            saveCache(ctx, holder.snap);
            return holder.snap;
        } finally {
            if (sock != null) {
                try { sock.close(); } catch (Exception ignored) {}
            }
        }
    }

    public static boolean exchange(
        InputStream in, OutputStream out, VivoProtocol.FrameDecoder dec,
        byte[] pkt, VivoProtocol.Snapshot snap, int expectedCmd, long waitMs
    ) throws Exception {
        out.write(pkt);
        out.flush();
        long deadline = System.currentTimeMillis() + waitMs;
        byte[] buf = new byte[1024];
        boolean matched = false;
        while (System.currentTimeMillis() < deadline) {
            if (in.available() > 0) {
                int n = in.read(buf);
                if (n > 0) {
                    List<VivoProtocol.Frame> frames = dec.feed(buf, n);
                    for (VivoProtocol.Frame f : frames) {
                        if (f.vendor == VivoProtocol.VIVO_VENDOR && f.command == VivoProtocol.REQ_PEER_TIME) {
                            out.write(VivoProtocol.hostTime());
                            out.flush();
                        }
                        VivoProtocol.applyFrame(f, snap);
                        if (f.command == expectedCmd || (expectedCmd == VivoProtocol.RSP_NOISE && f.command == VivoProtocol.ACK_NOISE)) {
                            matched = true;
                        }
                    }
                    if (matched) break;
                }
            } else {
                Thread.sleep(15);
            }
        }
        return matched;
    }

    private static final class SnapshotHolder {
        VivoProtocol.Snapshot snap;
    }

    public static void saveCache(Context ctx, VivoProtocol.Snapshot s) {
        StringBuilder devStr = new StringBuilder();
        for (VivoProtocol.ConnectedDevice d : s.devices) {
            if (devStr.length() > 0) devStr.append("\n");
            devStr.append(d.mac).append("|").append(d.status).append("|").append(d.name.replace("\n", " "));
        }
        ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit()
            .putInt("l", s.leftBat)
            .putInt("r", s.rightBat)
            .putInt("c", s.caseBat)
            .putInt("mode", s.noiseMode)
            .putInt("lvl", s.ancLevel)
            .putInt("sub", s.transSub)
            .putInt("eq", s.eqPreset)
            .putBoolean("game", s.gameMode)
            .putBoolean("spatial", s.spatialAudio)
            .putBoolean("wear", s.wearDetection)
            .putString("devs", devStr.toString())
            .putLong("ts", s.updatedAt)
            .apply();
    }

    public static VivoProtocol.Snapshot loadCache(Context ctx) {
        SharedPreferences sp = ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
        VivoProtocol.Snapshot s = new VivoProtocol.Snapshot();
        s.leftBat = sp.getInt("l", -1);
        s.rightBat = sp.getInt("r", -1);
        s.caseBat = sp.getInt("c", -1);
        s.noiseMode = sp.getInt("mode", VivoProtocol.NOISE_OFF);
        s.ancLevel = sp.getInt("lvl", 4);
        s.transSub = sp.getInt("sub", 0);
        s.eqPreset = sp.getInt("eq", 0);
        s.gameMode = sp.getBoolean("game", false);
        s.spatialAudio = sp.getBoolean("spatial", false);
        s.wearDetection = sp.getBoolean("wear", true);
        s.updatedAt = sp.getLong("ts", 0);
        String devs = sp.getString("devs", "");
        if (!devs.isEmpty()) {
            for (String line : devs.split("\n")) {
                String[] parts = line.split("\\|", 3);
                if (parts.length == 3) {
                    try {
                        s.devices.add(new VivoProtocol.ConnectedDevice(parts[0], Integer.parseInt(parts[1]), parts[2]));
                    } catch (NumberFormatException ignored) {}
                }
            }
        }
        return s;
    }
}
