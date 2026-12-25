package com.vivotws.widget;

import android.Manifest;
import android.app.Activity;
import android.appwidget.AppWidgetManager;
import android.content.ComponentName;
import android.graphics.Color;
import android.graphics.drawable.GradientDrawable;
import android.os.Bundle;
import android.service.quicksettings.TileService;
import android.view.Gravity;
import android.view.ViewGroup;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.Switch;
import android.widget.TextView;
import android.widget.Toast;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

public class MainActivity extends Activity {
    private static final int REQ_BT = 101;
    private final ExecutorService exec = Executors.newSingleThreadExecutor();

    private TextView tvStatus, tvBattery, tvDevices;
    private Button btnAncOn, btnAncOff, btnAncTrans;
    private final Button[] depthBtns = new Button[4];
    private final Button[] eqBtns = new Button[5];
    private Switch swGame, swSpatial, swWear;
    private boolean updatingUi = false;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        buildUi();
        renderSnapshot(VivoRfcommClient.loadCache(this));

        if (!VivoRfcommClient.hasPermission(this)) {
            requestPermissions(new String[]{Manifest.permission.BLUETOOTH_CONNECT}, REQ_BT);
        } else {
            refreshAll();
        }
    }

    @Override
    public void onRequestPermissionsResult(int requestCode, String[] permissions, int[] grantResults) {
        if (requestCode == REQ_BT && VivoRfcommClient.hasPermission(this)) {
            refreshAll();
        }
    }

    private void buildUi() {
        ScrollView scroll = new ScrollView(this);
        scroll.setBackgroundColor(Color.parseColor("#0F131C"));

        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        int pad = dp(16);
        root.setPadding(pad, dp(42), pad, dp(28));
        scroll.addView(root);

        // Header
        LinearLayout hdr = row();
        TextView title = label("vivo TWS Air3 Pro", 20, true, "#FFFFFF");
        title.setLayoutParams(new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1));
        hdr.addView(title);
        Button btnRefresh = pillBtn("刷新", false, v -> refreshAll());
        hdr.addView(btnRefresh);
        root.addView(hdr);

        tvStatus = label("准备就绪", 12, false, "#94A3B8");
        tvStatus.setPadding(0, dp(4), 0, dp(14));
        root.addView(tvStatus);

        // Pin widget CTA
        Button btnPin = pillBtn("添加桌面小组件到主屏幕", true, v -> {
            AppWidgetManager awm = AppWidgetManager.getInstance(this);
            if (awm.isRequestPinAppWidgetSupported()) {
                awm.requestPinAppWidget(new ComponentName(this, EarbudsWidgetProvider.class), null, null);
            } else {
                Toast.makeText(this, "请在桌面长按空白处 -> 小组件 -> vivo TWS", Toast.LENGTH_LONG).show();
            }
        });
        root.addView(btnPin);

        // Battery card
        LinearLayout batCard = card(root);
        batCard.addView(label("电量", 12, true, "#94A3B8"));
        tvBattery = label("左 --%   ·   右 --%   ·   盒 --%", 17, true, "#FFFFFF");
        tvBattery.setPadding(0, dp(6), 0, 0);
        batCard.addView(tvBattery);

        // Noise card
        LinearLayout ancCard = card(root);
        ancCard.addView(label("噪声控制", 12, true, "#94A3B8"));
        LinearLayout ancRow = row();
        ancRow.setPadding(0, dp(8), 0, 0);
        btnAncOn = flexBtn(ancRow, "降噪", v -> setNoise(0, -1));
        btnAncOff = flexBtn(ancRow, "关闭", v -> setNoise(1, -1));
        btnAncTrans = flexBtn(ancRow, "通透", v -> setNoise(2, -1));
        ancCard.addView(ancRow);

        LinearLayout depthRow = row();
        depthRow.setPadding(0, dp(8), 0, 0);
        String[] dNames = {"轻度", "均衡", "深度", "智能动态"};
        for (int i = 0; i < 4; i++) {
            final int lvl = i + 1;
            depthBtns[i] = flexBtn(depthRow, dNames[i], v -> setNoise(0, lvl));
        }
        ancCard.addView(depthRow);

        // EQ & toggles card
        LinearLayout eqCard = card(root);
        eqCard.addView(label("音效与特性", 12, true, "#94A3B8"));
        LinearLayout eqRow = row();
        eqRow.setPadding(0, dp(8), 0, dp(8));
        int[] eqCodes = {0, 1, 2, 3, 5};
        String[] eqNames = {"标准", "人声", "低音", "高音", "听书"};
        for (int i = 0; i < 5; i++) {
            final int code = eqCodes[i];
            eqBtns[i] = flexBtn(eqRow, eqNames[i], v -> runCmd(true, (sock, in, out, dec, s) ->
                VivoRfcommClient.exchange(in, out, dec, VivoProtocol.setEq(code), s, VivoProtocol.RSP_EQ, 400)));
        }
        eqCard.addView(eqRow);

        swGame = switchRow(eqCard, "游戏低延迟", on -> runCmd(true, (sock, in, out, dec, s) ->
            VivoRfcommClient.exchange(in, out, dec, VivoProtocol.setGame(on), s, VivoProtocol.RSP_GAME, 400)));
        swSpatial = switchRow(eqCard, "空间音频", on -> runCmd(true, (sock, in, out, dec, s) ->
            VivoRfcommClient.exchange(in, out, dec, VivoProtocol.setSpatial(on), s, VivoProtocol.RSP_SPATIAL, 400)));
        swWear = switchRow(eqCard, "佩戴检测", on -> runCmd(true, (sock, in, out, dec, s) ->
            VivoRfcommClient.exchange(in, out, dec, VivoProtocol.setWear(on), s, VivoProtocol.RSP_WEAR, 400)));

        // Read-only devices card
        LinearLayout devCard = card(root);
        devCard.addView(label("连接设备（只读）", 12, true, "#94A3B8"));
        tvDevices = label("等待读取...", 13, false, "#E2E8F0");
        tvDevices.setPadding(0, dp(6), 0, 0);
        devCard.addView(tvDevices);

        setContentView(scroll);
    }

    private void refreshAll() {
        runCmd(true, null);
    }

    private void setNoise(int mode, int level) {
        runCmd(false, (sock, in, out, dec, s) -> {
            int lvl = level > 0 ? level : (s.ancLevel > 0 ? s.ancLevel : 4);
            VivoRfcommClient.exchange(in, out, dec, VivoProtocol.setNoise(mode, lvl, s.transSub), s, VivoProtocol.RSP_NOISE, 450);
        });
    }

    private void runCmd(boolean full, VivoRfcommClient.SessionTask task) {
        tvStatus.setText("通信中...");
        exec.execute(() -> {
            try {
                VivoProtocol.Snapshot s = VivoRfcommClient.runSession(this, full, task);
                runOnUiThread(() -> {
                    tvStatus.setText("已连接 · " + VivoProtocol.noiseLabel(s.noiseMode));
                    renderSnapshot(s);
                    EarbudsWidgetProvider.updateAllWidgets(this, null);
                    TileService.requestListeningState(this, new ComponentName(this, AncTileService.class));
                });
            } catch (Exception e) {
                runOnUiThread(() -> tvStatus.setText("未连接: " + e.getMessage()));
            }
        });
    }

    private void renderSnapshot(VivoProtocol.Snapshot s) {
        updatingUi = true;
        String l = s.leftBat >= 0 ? s.leftBat + "%" : "--%";
        String r = s.rightBat >= 0 ? s.rightBat + "%" : "--%";
        String c = s.caseBat >= 0 ? s.caseBat + "%" : "--%";
        tvBattery.setText("左 " + l + "   ·   右 " + r + "   ·   盒 " + c);

        styleBtn(btnAncOn, s.noiseMode == 0);
        styleBtn(btnAncOff, s.noiseMode == 1);
        styleBtn(btnAncTrans, s.noiseMode == 2);
        for (int i = 0; i < 4; i++) styleBtn(depthBtns[i], s.noiseMode == 0 && s.ancLevel == (i + 1));

        int[] eqCodes = {0, 1, 2, 3, 5};
        for (int i = 0; i < 5; i++) styleBtn(eqBtns[i], s.eqPreset == eqCodes[i]);

        swGame.setChecked(s.gameMode);
        swSpatial.setChecked(s.spatialAudio);
        swWear.setChecked(s.wearDetection);

        if (s.devices.isEmpty()) {
            tvDevices.setText("暂无设备记录");
        } else {
            StringBuilder sb = new StringBuilder();
            for (VivoProtocol.ConnectedDevice d : s.devices) {
                String st = d.status == 2 ? "正在播放" : (d.status == 1 ? "已连接" : "未连接");
                sb.append("• ").append(d.name).append("  [").append(st).append("]\n");
            }
            tvDevices.setText(sb.toString().trim());
        }
        updatingUi = false;
    }

    private int dp(int v) { return Math.round(v * getResources().getDisplayMetrics().density); }

    private LinearLayout row() {
        LinearLayout l = new LinearLayout(this);
        l.setOrientation(LinearLayout.HORIZONTAL);
        l.setGravity(Gravity.CENTER_VERTICAL);
        return l;
    }

    private LinearLayout card(LinearLayout parent) {
        LinearLayout c = new LinearLayout(this);
        c.setOrientation(LinearLayout.VERTICAL);
        GradientDrawable bg = new GradientDrawable();
        bg.setColor(Color.parseColor("#1A202E"));
        bg.setCornerRadius(dp(18));
        c.setBackground(bg);
        int p = dp(14);
        c.setPadding(p, p, p, p);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        lp.topMargin = dp(12);
        c.setLayoutParams(lp);
        parent.addView(c);
        return c;
    }

    private TextView label(String text, int sp, boolean bold, String color) {
        TextView tv = new TextView(this);
        tv.setText(text);
        tv.setTextSize(sp);
        tv.setTextColor(Color.parseColor(color));
        if (bold) tv.getPaint().setFakeBoldText(true);
        return tv;
    }

    private Button pillBtn(String text, boolean active, android.view.View.OnClickListener l) {
        Button b = new Button(this);
        b.setText(text);
        b.setAllCaps(false);
        b.setTextSize(12);
        b.setOnClickListener(l);
        styleBtn(b, active);
        return b;
    }

    private Button flexBtn(LinearLayout parent, String text, android.view.View.OnClickListener l) {
        Button b = pillBtn(text, false, l);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(0, dp(36), 1);
        lp.setMargins(dp(3), 0, dp(3), 0);
        b.setLayoutParams(lp);
        b.setPadding(0, 0, 0, 0);
        parent.addView(b);
        return b;
    }

    private Switch switchRow(LinearLayout parent, String text, java.util.function.Consumer<Boolean> onToggle) {
        LinearLayout r = row();
        r.setPadding(0, dp(6), 0, dp(2));
        TextView tv = label(text, 14, false, "#FFFFFF");
        tv.setLayoutParams(new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1));
        Switch sw = new Switch(this);
        sw.setOnCheckedChangeListener((btn, checked) -> {
            if (!updatingUi) onToggle.accept(checked);
        });
        r.addView(tv);
        r.addView(sw);
        parent.addView(r);
        return sw;
    }

    private void styleBtn(Button b, boolean active) {
        GradientDrawable bg = new GradientDrawable();
        bg.setColor(Color.parseColor(active ? "#3B66F5" : "#273044"));
        bg.setCornerRadius(dp(12));
        b.setBackground(bg);
        b.setTextColor(Color.WHITE);
    }
}
