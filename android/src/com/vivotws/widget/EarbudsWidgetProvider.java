package com.vivotws.widget;

import android.app.PendingIntent;
import android.appwidget.AppWidgetManager;
import android.appwidget.AppWidgetProvider;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.service.quicksettings.TileService;
import android.widget.RemoteViews;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

public class EarbudsWidgetProvider extends AppWidgetProvider {
    public static final String ACTION_CMD = "com.vivotws.widget.ACTION_CMD";
    public static final String EXTRA_CMD = "cmd";

    private static final ExecutorService EXEC = Executors.newSingleThreadExecutor();

    @Override
    public void onUpdate(Context context, AppWidgetManager mgr, int[] appWidgetIds) {
        updateAllWidgets(context, null);
        if (VivoRfcommClient.hasPermission(context)) {
            PendingResult pr = goAsync();
            EXEC.execute(() -> {
                try {
                    VivoRfcommClient.runSession(context, false, null);
                    updateAllWidgets(context, null);
                    TileService.requestListeningState(context, new ComponentName(context, AncTileService.class));
                } catch (Exception e) {
                    updateAllWidgets(context, "未连接");
                } finally {
                    pr.finish();
                }
            });
        }
    }

    @Override
    public void onReceive(Context context, Intent intent) {
        super.onReceive(context, intent);
        if (!ACTION_CMD.equals(intent.getAction())) return;
        String cmd = intent.getStringExtra(EXTRA_CMD);
        if (cmd == null) return;

        if (!VivoRfcommClient.hasPermission(context)) {
            Intent i = new Intent(context, MainActivity.class);
            i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            context.startActivity(i);
            return;
        }

        PendingResult pr = goAsync();
        EXEC.execute(() -> {
            try {
                VivoProtocol.Snapshot cached = VivoRfcommClient.loadCache(context);
                VivoRfcommClient.runSession(context, false, (sock, in, out, dec, snap) -> {
                    int lvl = snap.ancLevel > 0 ? snap.ancLevel : cached.ancLevel;
                    int sub = snap.transSub;
                    if ("anc_on".equals(cmd)) {
                        VivoRfcommClient.exchange(in, out, dec, VivoProtocol.setNoise(0, lvl, sub), snap, VivoProtocol.RSP_NOISE, 450);
                    } else if ("anc_off".equals(cmd)) {
                        VivoRfcommClient.exchange(in, out, dec, VivoProtocol.setNoise(1, lvl, sub), snap, VivoProtocol.RSP_NOISE, 450);
                    } else if ("anc_trans".equals(cmd)) {
                        VivoRfcommClient.exchange(in, out, dec, VivoProtocol.setNoise(2, lvl, sub), snap, VivoProtocol.RSP_NOISE, 450);
                    } else if ("cycle_depth".equals(cmd)) {
                        int nextLvl = (lvl % 4) + 1;
                        VivoRfcommClient.exchange(in, out, dec, VivoProtocol.setNoise(0, nextLvl, sub), snap, VivoProtocol.RSP_NOISE, 450);
                    }
                });
                updateAllWidgets(context, null);
                TileService.requestListeningState(context, new ComponentName(context, AncTileService.class));
            } catch (Exception e) {
                updateAllWidgets(context, "未连接");
            } finally {
                pr.finish();
            }
        });
    }

    public static void updateAllWidgets(Context context, String overrideSummary) {
        AppWidgetManager mgr = AppWidgetManager.getInstance(context);
        int[] ids = mgr.getAppWidgetIds(new ComponentName(context, EarbudsWidgetProvider.class));
        if (ids == null || ids.length == 0) return;

        VivoProtocol.Snapshot s = VivoRfcommClient.loadCache(context);
        String l = s.leftBat >= 0 ? s.leftBat + "%" : "--%";
        String r = s.rightBat >= 0 ? s.rightBat + "%" : "--%";
        String c = s.caseBat >= 0 ? s.caseBat + "%" : "--%";

        String summary = overrideSummary;
        if (summary == null) {
            if (!VivoRfcommClient.hasPermission(context)) {
                summary = "点此授权蓝牙";
            } else {
                StringBuilder sb = new StringBuilder();
                for (VivoProtocol.ConnectedDevice d : s.devices) {
                    if (d.status != 0) {
                        if (sb.length() > 0) sb.append(" · ");
                        sb.append(d.name);
                    }
                }
                summary = sb.length() > 0 ? sb.toString() : (s.updatedAt > 0 ? "已连接" : "点刷新读取");
            }
        }

        RemoteViews rv = new RemoteViews(context.getPackageName(), R.layout.widget_earbuds);
        rv.setTextViewText(R.id.tv_battery, "左 " + l + "  ·  右 " + r + "  ·  盒 " + c);
        rv.setTextViewText(R.id.tv_device_summary, summary);
        rv.setTextViewText(R.id.tv_anc_depth, s.noiseMode == 0 ? VivoProtocol.depthLabel(s.ancLevel) : VivoProtocol.noiseLabel(s.noiseMode));

        rv.setInt(R.id.btn_anc_on, "setBackgroundResource", s.noiseMode == 0 ? R.drawable.bg_btn_active : R.drawable.bg_btn_normal);
        rv.setInt(R.id.btn_anc_off, "setBackgroundResource", s.noiseMode == 1 ? R.drawable.bg_btn_active : R.drawable.bg_btn_normal);
        rv.setInt(R.id.btn_anc_trans, "setBackgroundResource", s.noiseMode == 2 ? R.drawable.bg_btn_active : R.drawable.bg_btn_normal);

        rv.setOnClickPendingIntent(R.id.btn_refresh, cmdIntent(context, "refresh", 1));
        rv.setOnClickPendingIntent(R.id.btn_anc_on, cmdIntent(context, "anc_on", 2));
        rv.setOnClickPendingIntent(R.id.btn_anc_off, cmdIntent(context, "anc_off", 3));
        rv.setOnClickPendingIntent(R.id.btn_anc_trans, cmdIntent(context, "anc_trans", 4));
        rv.setOnClickPendingIntent(R.id.btn_cycle_depth, cmdIntent(context, "cycle_depth", 5));

        Intent appIntent = new Intent(context, MainActivity.class);
        PendingIntent appPi = PendingIntent.getActivity(context, 10, appIntent, PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
        rv.setOnClickPendingIntent(R.id.btn_open_app, appPi);

        for (int id : ids) {
            mgr.updateAppWidget(id, rv);
        }
    }

    private static PendingIntent cmdIntent(Context ctx, String cmd, int reqCode) {
        Intent i = new Intent(ctx, EarbudsWidgetProvider.class);
        i.setAction(ACTION_CMD);
        i.putExtra(EXTRA_CMD, cmd);
        return PendingIntent.getBroadcast(ctx, reqCode, i, PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
    }
}
