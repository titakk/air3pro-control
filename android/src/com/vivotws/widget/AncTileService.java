package com.vivotws.widget;

import android.service.quicksettings.Tile;
import android.service.quicksettings.TileService;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

public class AncTileService extends TileService {
    private static final ExecutorService EXEC = Executors.newSingleThreadExecutor();

    @Override
    public void onStartListening() {
        renderTile();
        if (VivoRfcommClient.hasPermission(this)) {
            VivoProtocol.Snapshot s = VivoRfcommClient.loadCache(this);
            if (System.currentTimeMillis() - s.updatedAt > 15000) {
                EXEC.execute(() -> {
                    try {
                        VivoRfcommClient.runSession(this, false, null);
                        renderTile();
                        EarbudsWidgetProvider.updateAllWidgets(this, null);
                    } catch (Exception ignored) {}
                });
            }
        }
    }

    @Override
    public void onClick() {
        if (!VivoRfcommClient.hasPermission(this)) {
            startActivityAndCollapse(new android.content.Intent(this, MainActivity.class).addFlags(android.content.Intent.FLAG_ACTIVITY_NEW_TASK));
            return;
        }
        EXEC.execute(() -> {
            try {
                VivoProtocol.Snapshot cur = VivoRfcommClient.loadCache(this);
                int nextMode;
                if (cur.noiseMode == VivoProtocol.NOISE_ANC) nextMode = VivoProtocol.NOISE_TRANS;
                else if (cur.noiseMode == VivoProtocol.NOISE_TRANS) nextMode = VivoProtocol.NOISE_OFF;
                else nextMode = VivoProtocol.NOISE_ANC;

                VivoRfcommClient.runSession(this, false, (sock, in, out, dec, snap) -> {
                    int lvl = snap.ancLevel > 0 ? snap.ancLevel : 4;
                    VivoRfcommClient.exchange(in, out, dec, VivoProtocol.setNoise(nextMode, lvl, snap.transSub), snap, VivoProtocol.RSP_NOISE, 450);
                });
                renderTile();
                EarbudsWidgetProvider.updateAllWidgets(this, null);
            } catch (Exception e) {
                Tile t = getQsTile();
                if (t != null) {
                    t.setState(Tile.STATE_UNAVAILABLE);
                    t.setSubtitle("未连接");
                    t.updateTile();
                }
            }
        });
    }

    private void renderTile() {
        Tile t = getQsTile();
        if (t == null) return;
        VivoProtocol.Snapshot s = VivoRfcommClient.loadCache(this);
        String l = s.leftBat >= 0 ? s.leftBat + "%" : "--";
        String r = s.rightBat >= 0 ? s.rightBat + "%" : "--";
        t.setLabel("Air3 Pro · " + VivoProtocol.noiseLabel(s.noiseMode));
        t.setSubtitle("左" + l + " 右" + r);
        t.setState(s.noiseMode == VivoProtocol.NOISE_OFF ? Tile.STATE_INACTIVE : Tile.STATE_ACTIVE);
        t.updateTile();
    }
}
