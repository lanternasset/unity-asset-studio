package com.unityimg.tool;

import android.app.Activity;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Context;
import android.content.ContentValues;
import android.content.ActivityNotFoundException;
import android.content.Intent;
import android.database.Cursor;
import android.provider.MediaStore;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Environment;
import android.os.VibrationEffect;
import android.os.Vibrator;
import android.os.VibratorManager;
import android.provider.DocumentsContract;
import android.view.KeyEvent;
import android.webkit.JavascriptInterface;
import android.webkit.MimeTypeMap;
import android.webkit.WebChromeClient;
import android.webkit.WebSettings;
import android.webkit.WebView;

import java.io.BufferedReader;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.net.HttpURLConnection;
import java.net.InetAddress;
import java.net.ServerSocket;
import java.net.URL;
import android.webkit.WebViewClient;
import android.widget.Toast;

import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.util.ArrayList;

/**
 * 素材导出 / 替换 / RPG 解密 / 转视频 —— 界面壳
 *
 * 界面内置在 assets/www/index.html, 启动即渲染, 不等待后端。
 * 解析内核运行在手机 Termux 的 Python 后端 (127.0.0.1:8080);
 * 后端是否在线由前端轮询 /api/status 判断, 离线时界面照常显示并给出提示。
 *
 * 文件选择: AppBridge.pickImages() 多选图片 / pickAudio() 单选音频,
 * 经系统文件管理器 (ACTION_OPEN_DOCUMENT) 选取, 解析为公共存储绝对路径后
 * 回传网页; 后端 Python 直接读该绝对路径, 不在壳内拷贝落盘。
 */
public class MainActivity extends Activity {

    private static final String INDEX_URL = "file:///android_asset/www/index.html";

    private static final String TERMUX_PKG = "com.termux";
    private static final String PY3 = "/data/data/com.termux/files/usr/bin/python3";
    private static final String SCRIPT = "/data/data/com.termux/files/home/unity_img_tool.py";
    private static final String BASH = "/data/data/com.termux/files/usr/bin/bash";
    private static final String TERMUX_HOME = "/data/data/com.termux/files/home";
    private static final String RUN_CMD_SERVICE = "com.termux.app.RunCommandService";
    // 已在跑的探测: 命中 8080-8085 任一 /api/status 就直接退, 避免双开
    private static final String PROBE_CMD =
        PY3 + " -c 'import urllib.request,sys\n"
        + "for p in range(8080,8086):\n"
        + "    try:\n"
        + "        urllib.request.urlopen(\"http://127.0.0.1:%d/api/status\"%p,timeout=0.5);sys.exit(0)\n"
        + "    except Exception:pass\n"
        + "sys.exit(1)'";

    // 后台起后端并写日志; 端口由壳决定并传进去, 前端按同一端口连
    private int apiPort = 8080;

    private String bgCmd() {
        return "cd $HOME; command -v termux-wake-lock >/dev/null 2>&1 && termux-wake-lock; "
            + PROBE_CMD + " && exit 0; "
            + "export UAL_PORT=" + apiPort + "; "
            + "nohup " + PY3 + " -u ./unity_img_tool.py >> ./unity_backend.log 2>&1 &";
    }

    /** 8080-8085 里挑第一个能 bind 的端口; 全占则退回 8080。 */
    private int pickApiPort() {
        // 内置版与 Termux 版端口段隔离：Termux 用 8080-8085，内置版用 18080-18085，
        // 否则前端会探到 Termux 里残留的旧后端（版本号对不上、跑完不显示结果）
        for (int p = 18080; p <= 18085; p++) {
            ServerSocket ss = null;
            try {
                ss = new ServerSocket(p, 1, InetAddress.getByName("127.0.0.1"));
                return p;
            } catch (Throwable ignored) {
            } finally {
                if (ss != null) { try { ss.close(); } catch (Throwable ignored) {} }
            }
        }
        return 18080;
    }

    private static final int REQ_IMG = 1001;
    private static final int REQ_AUDIO = 1002;
    private static final int REQ_APK = 1003;
    private static final int REQ_DIR = 1004;     // 选目录: 解开的 xapk 就长这样
    private static final int REQ_DIR_EXPORT = 1005;   // 选目录: 素材库导出的目标目录
    private String pendingDirCb = "__expDest";
    private static final int REQ_TERMUX_PERM = 2001;
    private static final String TERMUX_PERM = "com.termux.permission.RUN_COMMAND";

    private WebView web;
    private android.widget.FrameLayout root;
    private android.widget.LinearLayout overlay;
    private android.widget.TextView overlayText;
    private android.widget.ProgressBar overlayBar;
    private long lastBack = 0L;
    /** onCreate 到首页 onPageFinished 的毫秒数，量一次就固定；自检里读 UAL_BOOT_MS 用。 */
    private volatile long bootMs = 0L;
    private long tCreate = 0L;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        tCreate = System.currentTimeMillis();

        web = new WebView(this);
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setDatabaseEnabled(true);
        s.setAllowFileAccess(true);
        s.setAllowContentAccess(true);
        s.setMediaPlaybackRequiresUserGesture(false);
        s.setCacheMode(WebSettings.LOAD_NO_CACHE);
        s.setMixedContentMode(WebSettings.MIXED_CONTENT_ALWAYS_ALLOW);
        s.setLoadWithOverviewMode(true);
        s.setUseWideViewPort(true);
        s.setSupportZoom(false);
        s.setBuiltInZoomControls(false);
        s.setDisplayZoomControls(false);
        web.setBackgroundColor(0xFF121417);
        web.setWebChromeClient(new WebChromeClient());
        web.setWebViewClient(new WebViewClient() {
            @Override public void onPageFinished(WebView v, String url) {
                if (bootMs == 0L && tCreate > 0L) {
                    bootMs = System.currentTimeMillis() - tCreate;
                }
                injectHints(v);
            }
        });
        apiPort = pickApiPort();
        web.addJavascriptInterface(new AppBridge(), "AppBridge");
        root = new android.widget.FrameLayout(this);
        root.addView(web, new android.widget.FrameLayout.LayoutParams(-1, -1));
        overlay = buildOverlay();
        root.addView(overlay, new android.widget.FrameLayout.LayoutParams(-1, -1));
        setContentView(root);

        web.loadUrl(INDEX_URL);
        startEmbedded();
    }

    // ================= 内置运行时（不依赖 Termux）=================

    /** 运行时版本戳：升级内置 Python/依赖时改这里，App 会自动重解压。 */
    // 戳由 build.sh 依 runtime.zip 内容生成: 包内运行时一变, 戳必变, 强制重解压。
    // 写死字符串的时代出过事故 —— 换了后端却不换戳, 用户装新包跑旧代码。
    private static final String RT_STAMP = BuildStamp.RT;

    private volatile boolean rtReady = false;
    private volatile boolean backendStarting = false;

    private File rtDir() { return new File(getFilesDir(), "pyroot"); }

    /**
     * 输出根：固定写 App 专属外部目录 Android/data/<pkg>/files/out。
     * 那里 MediaProvider 从不索引 —— 解一张图相册就多一张的问题是这么断的。
     * 要拿到相册/电脑走素材库的「导出」，那条路径是用户显式点出来的。
     * 有「所有文件访问」也照样写这里：相册干净比少点一次导出重要。
     */
    private String outRoot() {
        File ext = getExternalFilesDir(null);
        if (ext != null) return new File(ext, "out").getAbsolutePath();
        return new File(getFilesDir(), "out").getAbsolutePath();
    }

    private boolean hasAllFiles() {
        if (Build.VERSION.SDK_INT < 30) return true;
        try { return Environment.isExternalStorageManager(); } catch (Throwable t) { return false; }
    }

    /** 后端端口是否已经能接受连接（用来替掉盲等）。 */
    private boolean portReady(int port) {
        java.net.Socket sk = null;
        try {
            sk = new java.net.Socket();
            sk.connect(new java.net.InetSocketAddress("127.0.0.1", port), 250);
            return true;
        } catch (Throwable t) {
            return false;
        } finally {
            try { if (sk != null) sk.close(); } catch (Throwable ignore) {}
        }
    }

    /** 首次启动解压 assets/runtime.zip 到 files/pyroot，然后在 JNI 里起 CPython。 */
    private void startEmbedded() {
        if (backendStarting) return;
        backendStarting = true;
        new Thread(new Runnable() { public void run() {
            try {
                final File dir = rtDir();
                File stamp = new File(dir, ".stamp");
                if (!stamp.exists() || !RT_STAMP.equals(readSmall(stamp))) {
                    runOnUiThread(new Runnable() { public void run() {
                        toast(L("首次启动：正在展开内置运行时，约 10~30 秒",
                          "First launch: unpacking the built-in runtime, about 10-30s"));
                    }});
                    deleteTree(dir);
                    if (!dir.mkdirs() && !dir.isDirectory()) throw new RuntimeException("无法创建 " + dir);
                    showOverlay("首次启动：解压内置运行时", 0);
                    unzipAsset("runtime.zip", dir);
                    writeSmall(stamp, RT_STAMP);
                }
                rtReady = true;
                showOverlay("正在启动 Python 解释器", 0);
                startPythonProcess(dir);
                // 原来这里盲等 1500ms: 快机器上白等, 慢机器上还没好就撤了遮罩。
                // 改成等端口真的接受连接, 上限 20s。
                boolean up = false;
                long deadline = System.currentTimeMillis() + 20000L;
                while (System.currentTimeMillis() < deadline) {
                    if (portReady(apiPort)) { up = true; break; }
                    Thread.sleep(60);
                }
                final boolean backendUp = up;
                runOnUiThread(new Runnable() { public void run() {
                    hideOverlay();
                    if (!backendUp) toast(L("后端 20 秒未就绪: 看「启动日志」，或杀掉重开",
                        "Backend not ready in 20s: check Start Log, or kill and reopen"));
                }});
            } catch (final Throwable e) {
                runOnUiThread(new Runnable() { public void run() { hideOverlay(); toast(L("运行时异常: ", "Runtime error: ") + e); } });
            }
        }}).start();
    }

    // ---------- 原生加载遮罩：解压期间盖住 WebView，避免用户乱点/无反馈 ----------
    private android.widget.LinearLayout buildOverlay() {
        android.widget.LinearLayout box = new android.widget.LinearLayout(this);
        box.setOrientation(android.widget.LinearLayout.VERTICAL);
        box.setGravity(android.view.Gravity.CENTER);
        box.setBackgroundColor(0xF2121417);
        box.setPadding(64, 64, 64, 64);

        overlayText = new android.widget.TextView(this);
        overlayText.setText("正在准备内置运行时…");
        overlayText.setTextColor(0xFFE6E8EA);
        overlayText.setTextSize(15);
        overlayText.setGravity(android.view.Gravity.CENTER);

        overlayBar = new android.widget.ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal);
        overlayBar.setMax(100);
        overlayBar.setProgress(0);
        android.widget.LinearLayout.LayoutParams lp =
                new android.widget.LinearLayout.LayoutParams(android.view.ViewGroup.LayoutParams.MATCH_PARENT, 8);
        lp.topMargin = 28;

        box.addView(overlayText);
        box.addView(overlayBar, lp);
        return box;
    }

    private void showOverlay(final String txt, final int pct) {
        runOnUiThread(new Runnable() { public void run() {
            if (overlay == null) return;
            if (overlay.getVisibility() != android.view.View.VISIBLE) overlay.setVisibility(android.view.View.VISIBLE);
            if (txt != null) overlayText.setText(txt);
            if (pct > 0) overlayBar.setProgress(pct);
        }});
    }

    private void hideOverlay() {
        runOnUiThread(new Runnable() { public void run() {
            if (overlay != null) overlay.setVisibility(android.view.View.GONE);
        }});
    }

    /**
     * 直接 exec APK 自带的 CPython：lib/arm64-v8a/libpy314.so（Termux 的 python3.14 改名）。
     * 依据 system/sepolicy/private/app.te:443 —— appdomain 对 apk_data_file 有 x_file_perms
     * （含 execute_no_trans），W^X 限制的是可写的 app_data_file，只读安装目录不受影响。
     * 相比在 App 进程里 dlopen + Py_Initialize，这条路和在 Termux 里跑完全一致，崩了也只死子进程。
     */
    private void startPythonProcess(File dir) throws Exception {
        String libDir = getApplicationInfo().nativeLibraryDir;
        File py = new File(libDir, "libpy314.so");
        File script = new File(dir, "unity_img_tool.py");
        File log = new File(getFilesDir(), "backend.log");

        ProcessBuilder pb = new ProcessBuilder(py.getAbsolutePath(), "-u", script.getAbsolutePath());
        pb.directory(getFilesDir());
        pb.redirectErrorStream(true);
        pb.redirectOutput(ProcessBuilder.Redirect.appendTo(log));

        java.util.Map<String, String> env = pb.environment();
        env.put("PYTHONHOME", dir.getAbsolutePath());
        env.put("PYTHONPATH", dir + "/lib/python3.14:" + dir + "/lib/python3.14/lib-dynload:"
                + dir + "/lib/python3.14/site-packages");
        env.put("LD_LIBRARY_PATH", libDir);
        env.put("UAL_LIBDIR", libDir);
        env.put("UAL_VER", verName());
        env.put("UAL_ROOT", outRoot());
        env.put("UAL_PUBLIC", Environment.getExternalStorageDirectory().getAbsolutePath());
        env.put("UAL_PORT", String.valueOf(apiPort));
        env.put("UAL_BUILD", buildTag());
        env.put("UAL_DEVICE", android.os.Build.MANUFACTURER + " " + android.os.Build.MODEL);
        env.put("UAL_ANDROID", android.os.Build.VERSION.RELEASE
                + " / SDK " + android.os.Build.VERSION.SDK_INT);
        env.put("HOME", getFilesDir().getAbsolutePath());
        env.put("TMPDIR", getFilesDir().getAbsolutePath());
        env.put("LANG", "C.UTF-8");
        env.put("LC_ALL", "C.UTF-8");
        env.put("PYTHONNOUSERSITE", "1");

        Process p = pb.start();
        writeSmall(new File(getFilesDir(), "pybridge.log"),
                "exec: " + py.getAbsolutePath() + "\nport=" + apiPort + "\nroot=" + outRoot()
                        + "\nlibdir=" + libDir + "\npid=" + (p == null ? -1 : 0) + "\n");
    }

    /** 后端显示的版本号直接取本 APK 的 versionName，省得两处各写一份再对不上。 */
    /** 报告里用的构建标识: 运行时戳 + 版本 + versionCode, 对不上包就能一眼看出来。 */
    private String buildTag() {
        try {
            android.content.pm.PackageInfo pi = getPackageManager()
                    .getPackageInfo(getPackageName(), 0);
            return RT_STAMP + " / " + pi.versionName + " / vc" + pi.versionCode;
        } catch (Throwable t) {
            return RT_STAMP;
        }
    }

    private String verName() {
        try {
            return getPackageManager().getPackageInfo(getPackageName(), 0).versionName;
        } catch (Throwable t) {
            return "1.0.1";
        }
    }

    /** 跑 selfcheck.py: 逐行推给前端(实时进度) + 攒成整段给结束回调。
     *  自检现在是 43 项完整功能测试, 真机 20~40s, 所以超时改成"空闲 90 秒"而不是固定值:
     *  还在出行的进程不该被杀, 卡死不出行的才该杀。硬上限 5 分钟兜底。 */
    private String selfCheck(final WebView target) {
        final StringBuilder out = new StringBuilder();
        Process p = null;
        final long[] lastLine = {System.currentTimeMillis()};
        try {
            String libDir = getApplicationInfo().nativeLibraryDir;
            File dir = rtDir();
            File py = new File(libDir, "libpy314.so");
            File sc = new File(dir, "selfcheck.py");
            if (!sc.exists()) return "缺少 selfcheck.py: " + sc.getAbsolutePath();

            ProcessBuilder pb = new ProcessBuilder(py.getAbsolutePath(), "-u", sc.getAbsolutePath());
            pb.directory(getFilesDir());
            pb.redirectErrorStream(true);
            java.util.Map<String, String> env = pb.environment();
            env.put("PYTHONHOME", dir.getAbsolutePath());
            env.put("PYTHONPATH", dir + "/lib/python3.14:" + dir + "/lib/python3.14/lib-dynload:"
                    + dir + "/lib/python3.14/site-packages");
            env.put("LD_LIBRARY_PATH", libDir);
            env.put("UAL_LIBDIR", libDir);
            env.put("UAL_VER", verName());
            env.put("UAL_ROOT", outRoot());
        env.put("UAL_PUBLIC", Environment.getExternalStorageDirectory().getAbsolutePath());
            env.put("UAL_BUILD", buildTag());
            env.put("UAL_DEVICE", android.os.Build.MANUFACTURER + " " + android.os.Build.MODEL);
            env.put("UAL_ANDROID", android.os.Build.VERSION.RELEASE
                    + " / SDK " + android.os.Build.VERSION.SDK_INT);
            if (bootMs > 0L) env.put("UAL_BOOT_MS", String.valueOf(bootMs));
            env.put("HOME", getFilesDir().getAbsolutePath());
            env.put("TMPDIR", getFilesDir().getAbsolutePath());
            env.put("LANG", "C.UTF-8");
            env.put("LC_ALL", "C.UTF-8");

            p = pb.start();
            final Process fp = p;
            Thread killer = new Thread(new Runnable() {
                public void run() {
                    long hard = System.currentTimeMillis() + 300000L;
                    while (true) {
                        try { Thread.sleep(2000); } catch (InterruptedException e) { return; }
                        if (!fp.isAlive()) return;
                        long now = System.currentTimeMillis();
                        if (now > hard || now - lastLine[0] > 90000L) {
                            try { fp.destroy(); } catch (Throwable ignored) {}
                            return;
                        }
                    }
                }
            });
            killer.setDaemon(true);
            killer.start();

            java.io.BufferedReader br = new java.io.BufferedReader(
                    new java.io.InputStreamReader(p.getInputStream(), "UTF-8"));
            String line;
            while ((line = br.readLine()) != null) {
                lastLine[0] = System.currentTimeMillis();
                String t = line.trim();
                if (!t.isEmpty() && t.charAt(0) != '['
                        && !t.startsWith("汇总") && !t.startsWith("结论")
                        && !t.startsWith("===") && !t.startsWith("自检异常")) {
                    continue;   // 丢掉 Android linker 的 WARNING 刷屏
                }
                if (t.isEmpty()) continue;
                out.append(t).append('\n');
                if (target != null) {
                    final String js = "window.__selfCheckLine&&window.__selfCheckLine("
                            + org.json.JSONObject.quote(t) + ");";
                    runOnUiThread(new Runnable() {
                        public void run() {
                            try { target.evaluateJavascript(js, null); } catch (Throwable ignored) {}
                        }
                    });
                }
                if (out.length() > 120000) { out.append("...(截断)\n"); break; }
            }
            br.close();
            p.waitFor();
        } catch (Throwable t) {
            out.append("自检异常: ").append(t.toString());
        } finally {
            if (p != null) { try { p.destroy(); } catch (Throwable ignored) {} }
        }
        return out.toString();
    }

    private String readAsset(String name) {
        java.io.InputStream is = null;
        try {
            is = getAssets().open(name);
            java.io.ByteArrayOutputStream bos = new java.io.ByteArrayOutputStream();
            byte[] buf = new byte[8192];
            int n;
            while ((n = is.read(buf)) > 0) bos.write(buf, 0, n);
            return bos.toString("UTF-8");
        } catch (Throwable t) {
            return "";
        } finally {
            if (is != null) { try { is.close(); } catch (Throwable ignored) {} }
        }
    }

    private String readSmall(File f) {
        FileInputStream in = null;
        try {
            in = new FileInputStream(f);
            byte[] b = new byte[(int) Math.min(f.length(), 4096)];
            int n = in.read(b);
            return new String(b, 0, Math.max(n, 0), "UTF-8").trim();
        } catch (Throwable t) {
            return "";
        } finally { try { if (in != null) in.close(); } catch (Throwable ignored) {} }
    }

    private void writeSmall(File f, String v) {
        FileOutputStream o = null;
        try {
            o = new FileOutputStream(f);
            o.write(v.getBytes("UTF-8"));
        } catch (Throwable ignored) {
        } finally { try { if (o != null) o.close(); } catch (Throwable ignored) {} }
    }

    private void unzipAsset(String name, File dest) throws java.io.IOException {
        java.util.zip.ZipInputStream zin = new java.util.zip.ZipInputStream(new java.io.BufferedInputStream(getAssets().open(name), 1 << 16));
        java.util.zip.ZipEntry e;
        byte[] buf = new byte[1 << 16];
        String base = dest.getAbsolutePath() + "/";
        int total = countEntries(name);
        int done = 0;
        try {
            while ((e = zin.getNextEntry()) != null) {
                String path = base + e.getName();
                if (!path.startsWith(base)) continue;   // zip slip 防护
                File out = new File(path);
                if (e.isDirectory()) { out.mkdirs(); continue; }
                File parent = out.getParentFile();
                if (parent != null) parent.mkdirs();
                FileOutputStream fo = new FileOutputStream(out);
                try {
                    int n;
                    while ((n = zin.read(buf)) > 0) fo.write(buf, 0, n);
                } finally { fo.close(); }
                zin.closeEntry();
                done++;
                if (done % 40 == 0) showOverlay("首次启动：解压内置运行时 " + done + "/" + total, Math.min(99, done * 100 / Math.max(total, 1)));
            }
        } finally { zin.close(); }
    }

    /** 先数一遍条目数，用于进度百分比（zip 中央目录，几乎零成本）。 */
    private int countEntries(String asset) {
        int n = 0;
        try {
            java.util.zip.ZipInputStream zin =
                    new java.util.zip.ZipInputStream(new java.io.BufferedInputStream(getAssets().open(asset)));
            try {
                while (zin.getNextEntry() != null) n++;
            } finally { zin.close(); }
        } catch (Throwable ignored) {}
        return Math.max(n, 1);
    }

    private void deleteTree(File f) {
        if (f == null || !f.exists()) return;
        File[] cs = f.listFiles();
        if (cs != null) for (File c : cs) deleteTree(c);
        f.delete();
    }

    /** 页面加载后注入两个提示：存储授权按钮、运行时展开进度。 */
    private void injectHints(WebView v) {
        StringBuilder js = new StringBuilder("(function(){");
        if (!hasAllFiles()) {
            js.append("if(!document.getElementById('ualGrant')){")
              .append("var b=document.createElement('div');b.id='ualGrant';")
              .append("b.textContent='授权写入公共存储';")
              .append("b.style.cssText='position:fixed;right:12px;bottom:110px;z-index:9999;padding:10px 14px;")
              .append("border-radius:20px;background:#2f6df6;color:#fff;font:13px sans-serif;")
              .append("box-shadow:0 4px 14px rgba(0,0,0,.35);opacity:.95';")
              .append("b.onclick=function(){ try{AppBridge.openAllFilesSettings();}catch(e){} };")
              .append("document.body.appendChild(b);}");
        } else {
            js.append("var o=document.getElementById('ualGrant'); if(o) o.remove();");
        }
        js.append("if(!document.getElementById('ualLogBtn')){")
          .append("var g=document.createElement('div');g.id='ualLogBtn';g.textContent='启动日志';")
          .append("g.style.cssText='position:fixed;right:12px;bottom:58px;z-index:9999;padding:8px 12px;")
          .append("border-radius:20px;background:rgba(120,120,130,.35);color:#e6e8ea;font:12px sans-serif;")
          .append("border:1px solid rgba(255,255,255,.18)';")
          .append("g.onclick=function(){try{var t=AppBridge.showLog();")
          .append("if(window.ualShowText){window.ualShowText('启动日志',t);}else{alert(t);}}")
          .append("catch(e){if(window.ualShowText){window.ualShowText('启动日志',''+e);}")
          .append("else{alert('取不到日志: '+e);}}};")
          .append("document.body.appendChild(g);}");
        js.append("if(!document.getElementById('ualChkBtn')){")
          .append("var c=document.createElement('div');c.id='ualChkBtn';c.textContent='自检';")
          .append("c.style.cssText='position:fixed;right:12px;bottom:6px;z-index:9999;padding:8px 12px;")
          .append("border-radius:20px;background:rgba(120,120,130,.35);color:#e6e8ea;font:12px sans-serif;")
          .append("border:1px solid rgba(255,255,255,.18)';")
          .append("c.onclick=function(){try{c.textContent='自检中…';")
          .append("window.__selfCheckStart&&window.__selfCheckStart();AppBridge.selfCheckAsync();}")
          .append("catch(e){c.textContent='自检';alert(''+e);}};")
          .append("document.body.appendChild(c);}");
        js.append("})();");
        v.evaluateJavascript(js.toString(), null);
        // 自检结果面板：独立 js，渲染成可滚动卡片（PASS 绿 / FAIL 红 / SKIP 黄）
        try { v.evaluateJavascript(readAsset("www/selfcheck_panel.js"), null); } catch (Throwable ignored) {}
    }

    /** 兼容旧前端按钮名，等价于启动内置后端。 */
    private String tryStartBackend() {
        startEmbedded();
        return "embedded";
    }

    /** Termux 的外部命令权限是自定义危险权限, 不主动请求就拿不到。 */    private void ensureTermuxPerm() {
        if (Build.VERSION.SDK_INT < 23) return;
        try {
            if (checkSelfPermission(TERMUX_PERM) != android.content.pm.PackageManager.PERMISSION_GRANTED) {
                requestPermissions(new String[]{TERMUX_PERM}, REQ_TERMUX_PERM);
            }
        } catch (Exception ignored) {}
    }

    @Override
    public void onRequestPermissionsResult(int code, String[] perms, int[] res) {
        super.onRequestPermissionsResult(code, perms, res);
        if (code == REQ_TERMUX_PERM && res.length > 0
                && res[0] == android.content.pm.PackageManager.PERMISSION_GRANTED) {
            toast(L("已获得 Termux 命令权限，点「启动后端」试试",
                  "Termux permission granted - tap Start Backend"));
        }
    }

    private boolean termuxInstalled() {
        try {
            getPackageManager().getPackageInfo(TERMUX_PKG, 0);
            return true;
        } catch (Exception e) {
            return false;
        }
    }

    private void openTermux() {
        try {
            Intent i = new Intent(Intent.ACTION_MAIN);
            i.setPackage(TERMUX_PKG);
            i.addCategory(Intent.CATEGORY_LAUNCHER);
            i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            startActivity(i);
        } catch (Exception e) {
            Toast.makeText(this, L("未找到 Termux, 请先安装 Termux", "Termux not found. Please install Termux first."), Toast.LENGTH_LONG).show();
        }
    }

    /** 把本 App 的 task 提回前台(Termux 是 singleTask, 本页也是 singleTask)。 */
    private void backToSelf() {
        try {
            Intent self = new Intent(this, MainActivity.class);
            self.addFlags(Intent.FLAG_ACTIVITY_REORDER_TO_FRONT
                    | Intent.FLAG_ACTIVITY_NEW_TASK
                    | Intent.FLAG_ACTIVITY_SINGLE_TOP);
            startActivity(self);
        } catch (Exception ignored) {}
    }

    private void startPick(boolean multi) {
        Intent i = new Intent(Intent.ACTION_OPEN_DOCUMENT);
        i.addCategory(Intent.CATEGORY_OPENABLE);
        i.setType(multi ? "image/*" : "audio/*");
        if (multi) i.putExtra(Intent.EXTRA_ALLOW_MULTIPLE, true);
        try {
            startActivityForResult(i, multi ? REQ_IMG : REQ_AUDIO);
        } catch (Exception e) {
            Toast.makeText(this, L("无可用文件管理器", "No file manager available"), Toast.LENGTH_LONG).show();
        }
    }

    /** 选 APK: 用通配 mime 放开类型, 各家文件管理器对 apk 的判定不一致。 */
    private void startPickApk() {
        Intent i = new Intent(Intent.ACTION_OPEN_DOCUMENT);
        i.addCategory(Intent.CATEGORY_OPENABLE);
        i.setType("*/*");
        i.putExtra(Intent.EXTRA_MIME_TYPES, new String[]{
                "application/vnd.android.package-archive",
                "application/zip", "application/octet-stream", "*/*"});
        try {
            startActivityForResult(i, REQ_APK);
        } catch (Exception e) {
            Toast.makeText(this, L("无可用文件管理器", "No file manager available"), Toast.LENGTH_LONG).show();
        }
    }

    /** 选目录: 解压后的 xapk 是一堆 config.*.apk 平铺, 用文件选择器选不到"目录",
     *  必须走 SAF 的 OPEN_DOCUMENT_TREE, 再把 tree id 还原成真实路径给后端。 */
    private void startPickDir() {
        Intent i = new Intent(Intent.ACTION_OPEN_DOCUMENT_TREE);
        i.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION
                | Intent.FLAG_GRANT_PERSISTABLE_URI_PERMISSION);
        try {
            startActivityForResult(i, REQ_DIR);
        } catch (Exception e) {
            toast(L("无可用文件管理器", "No file manager available"));
        }
    }

    /** SAF tree id -> 公共存储绝对路径。primary:Download/x 是主流形态,
     *  外置卡是 1A2B-3C4D:xxx, home: 落在 Documents 下。解析不出来返回 null。 */
    private String treeToPath(Uri uri) {
        try {
            String docId = DocumentsContract.getTreeDocumentId(uri);
            if (docId == null) return null;
            int i = docId.indexOf(':');
            if (i < 0) return null;
            String vol = docId.substring(0, i);
            String rel = docId.substring(i + 1);
            String root;
            if ("primary".equalsIgnoreCase(vol)) {
                root = Environment.getExternalStorageDirectory().getAbsolutePath();
            } else if ("home".equalsIgnoreCase(vol)) {
                root = Environment.getExternalStorageDirectory().getAbsolutePath() + "/Documents";
            } else {
                root = "/storage/" + vol;
            }
            String full = (rel == null || rel.isEmpty()) ? root : root + "/" + rel;
            return new File(full).isDirectory() ? full : null;
        } catch (Exception e) {
            return null;
        }
    }

    @Override
    protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        super.onActivityResult(requestCode, resultCode, data);
        if (resultCode != RESULT_OK || data == null) return;

        if (requestCode == REQ_IMG) {
            ArrayList<String> paths = new ArrayList<>();
            ClipData cd = data.getClipData();
            if (cd != null) {
                for (int i = 0; i < cd.getItemCount(); i++) {
                    String p = resolvePath(cd.getItemAt(i).getUri());
                    if (p != null) paths.add(p);
                }
            } else if (data.getData() != null) {
                String p = resolvePath(data.getData());
                if (p != null) paths.add(p);
            }
            callback("onPickedImages", pathsToJson(paths));
        } else if (requestCode == REQ_AUDIO) {
            if (data.getData() != null) {
                String p = resolvePath(data.getData());
                callback("onPickedAudio", p == null ? "null" : jsonStr(p));
            }
        } else if (requestCode == REQ_DIR_EXPORT) {
            String p = (data != null && data.getData() != null) ? treeToPath(data.getData()) : null;
            if (p == null) {
                toast(L("取不到该目录的真实路径，请手动填写",
                        "Cannot resolve this folder - type the path manually"));
            } else {
                callback(pendingDirCb, jsonStr(p));
            }
        } else if (requestCode == REQ_DIR) {
            if (data != null && data.getData() != null) {
                String p = treeToPath(data.getData());
                if (p == null) {
                    toast(L("取不到该目录的真实路径，请手动填写（如 /storage/emulated/0/Download/xxx.xapk）",
                    "Cannot resolve this folder - type the path manually"));
                } else {
                    callback("onPickedApk", jsonStr(p));
                }
            }
        } else if (requestCode == REQ_APK) {
            if (data.getData() != null) {
                String p = resolvePath(data.getData());
                if (p == null) {
                    toast(L("取不到该 APK 的真实路径，请手动填写或改用「扫描手机里的 APK」",
                    "Cannot resolve the real path of this APK - type it or use Scan APK"));
                } else {
                    callback("onPickedApk", jsonStr(p));
                }
            }
        }
    }

    /** 把选择器返回的 content/file URI 解析为后端可读的公共存储绝对路径。 */
    private String resolvePath(Uri uri) {
        if (uri == null) return null;
        try {
            if ("file".equals(uri.getScheme())) return uri.getPath();
            if ("content".equals(uri.getScheme())) {
                if (DocumentsContract.isDocumentUri(this, uri)) {
                    String docId = DocumentsContract.getDocumentId(uri);
                    if (docId != null && docId.startsWith("primary:")) {
                        return Environment.getExternalStorageDirectory().getAbsolutePath()
                                + "/" + docId.substring("primary:".length());
                    }
                }
                Cursor c = getContentResolver().query(uri, new String[]{"_data"}, null, null, null);
                if (c != null) {
                    try {
                        if (c.moveToFirst()) {
                            int idx = c.getColumnIndex("_data");
                            if (idx >= 0) {
                                String p = c.getString(idx);
                                if (p != null && new File(p).exists()) return p;
                            }
                        }
                    } finally { c.close(); }
                }
            }
        } catch (Exception ignored) {
        }
        return null;
    }

    /** 壳自己的提示文案也要跟界面语言走, 否则英文界面弹中文 Toast。 */
    private String L(String zh, String en) {
        try {
            String v = getSharedPreferences("ual", MODE_PRIVATE).getString("lang", "");
            if (v != null && v.length() > 0) return "en".equals(v) ? en : zh;
            String sys = getResources().getConfiguration().getLocales().get(0).getLanguage();
            return "zh".equals(sys) ? zh : en;
        } catch (Exception e) {
            return zh;
        }
    }

    private void toast(final String msg) {
        runOnUiThread(new Runnable() {
            @Override public void run() {
                Toast.makeText(MainActivity.this, msg, Toast.LENGTH_LONG).show();
            }
        });
    }

    /** 汉字转无声调拼音与首字母; Android 10+ 用 ICU 音译, 低版本留空。 */
    private static final String ACC = "\u0101\u00e1\u01ce\u00e0\u0113\u00e9\u011b\u00e8\u012b\u00ed\u01d0\u00ec\u014d\u00f3\u01d2\u00f2\u016b\u00fa\u01d4\u00f9\u01d6\u01d8\u01da\u01dc\u00fc\u0144\u0148\u01f9";
    private static final String BAS = "aaaaeeeeiiiioooouuuuuuuuunnn";

    private void toPy(String label, String[] out) {
        out[0] = "";
        out[1] = "";
        if (Build.VERSION.SDK_INT < 29) return;
        try {
            android.icu.text.Transliterator t =
                    android.icu.text.Transliterator.getInstance("Han-Latin");
            String r = t.transliterate(label).toLowerCase();
            StringBuilder norm = new StringBuilder();
            for (int i = 0; i < r.length(); i++) {
                char c = r.charAt(i);
                int k = ACC.indexOf(c);
                norm.append(k >= 0 ? BAS.charAt(k) : c);
            }
            StringBuilder py = new StringBuilder(), ini = new StringBuilder(), cur = new StringBuilder();
            for (int i = 0; i < norm.length(); i++) {
                char c = norm.charAt(i);
                if (c >= 'a' && c <= 'z') {
                    cur.append(c);
                } else if (cur.length() > 0) {
                    py.append(cur); ini.append(cur.charAt(0)); cur.setLength(0);
                }
            }
            if (cur.length() > 0) { py.append(cur); ini.append(cur.charAt(0)); }
            out[0] = py.toString();
            out[1] = ini.toString();
        } catch (Throwable ignored) {}
    }

    /** 已安装第三方应用: 应用名/包名/APK 路径/分包/拼音/首字母。 */
    private void listApps() {
        new Thread(new Runnable() {
            @Override public void run() {
                StringBuilder sb = new StringBuilder("[");
                try {
                    final android.content.pm.PackageManager pm = getPackageManager();
                    java.util.List<android.content.pm.ApplicationInfo> keep = new ArrayList<>();
                    for (android.content.pm.ApplicationInfo ai : pm.getInstalledApplications(0)) {
                        if ((ai.flags & android.content.pm.ApplicationInfo.FLAG_SYSTEM) != 0) continue;
                        if (ai.sourceDir == null || !ai.sourceDir.startsWith("/data/app")) continue;
                        keep.add(ai);
                    }
                    java.util.Collections.sort(keep, new java.util.Comparator<android.content.pm.ApplicationInfo>() {
                        @Override public int compare(android.content.pm.ApplicationInfo a,
                                                     android.content.pm.ApplicationInfo b) {
                            return a.loadLabel(pm).toString().compareToIgnoreCase(b.loadLabel(pm).toString());
                        }
                    });
                    boolean first = true;
                    for (android.content.pm.ApplicationInfo ai : keep) {
                        String label = ai.loadLabel(pm).toString();
                        String[] pyi = new String[2];
                        toPy(label, pyi);
                        long size = 0;
                        try { size = new File(ai.sourceDir).length(); } catch (Exception ignored) {}
                        StringBuilder splits = new StringBuilder("[");
                        int splitN = 0;
                        try {
                            String[] ss = ai.splitSourceDirs;
                            if (ss != null) {
                                for (String sp : ss) {
                                    if (sp == null) continue;
                                    if (splitN > 0) splits.append(",");
                                    splits.append(jsonStr(sp));
                                    splitN++;
                                    try { size += new File(sp).length(); } catch (Exception ignored) {}
                                }
                            }
                        } catch (Throwable ignored) {}
                        splits.append("]");
                        if (!first) sb.append(",");
                        first = false;
                        sb.append("{\"n\":").append(jsonStr(label))
                          .append(",\"p\":").append(jsonStr(ai.packageName))
                          .append(",\"a\":").append(jsonStr(ai.sourceDir))
                          .append(",\"sp\":").append(splits)
                          .append(",\"sz\":").append(size)
                          .append(",\"py\":").append(jsonStr(pyi[0]))
                          .append(",\"ini\":").append(jsonStr(pyi[1]))
                          .append("}");
                    }
                } catch (Throwable e) {
                    sb.setLength(0);
                    sb.append("[]");
                }
                sb.append("]");
                callback("onApps", sb.toString());
            }
        }).start();
    }

    private String mimeOf(String path) {
        String ext = MimeTypeMap.getFileExtensionFromUrl(path);
        String mime = MimeTypeMap.getSingleton().getMimeTypeFromExtension(ext.toLowerCase());
        return mime != null ? mime : "*/*";
    }

    /** 把公共存储里的文件经 ShareProvider 暴露给系统分享面板。 */
    private void shareFile(String path) {
        try {
            File f = new File(path);
            if (!f.exists()) { toast(L("文件不存在", "File not found")); return; }
            Uri uri = new Uri.Builder()
                    .scheme("content")
                    .authority(ShareProvider.AUTHORITY)
                    .path("file")
                    .appendQueryParameter("path", f.getAbsolutePath())
                    .build();
            Intent i = new Intent(Intent.ACTION_SEND);
            i.setType(mimeOf(path));
            i.putExtra(Intent.EXTRA_STREAM, uri);
            i.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
            startActivity(Intent.createChooser(i, "分享素材"));
        } catch (Exception e) {
            toast(L("分享失败: ", "Share failed: ") + e.getMessage());
        }
    }

    /** 把文件写入系统公共相册 / 音乐 / 视频目录（MediaStore）。 */
    private void saveToGallery(String path) {
        try {
            File src = new File(path);
            if (!src.exists()) { toast(L("文件不存在", "File not found")); return; }
            String mime = mimeOf(path);
            Uri base;
            String dir;
            if (mime.startsWith("image/")) {
                base = MediaStore.Images.Media.EXTERNAL_CONTENT_URI;
                dir = Environment.DIRECTORY_PICTURES;
            } else if (mime.startsWith("video/")) {
                base = MediaStore.Video.Media.EXTERNAL_CONTENT_URI;
                dir = Environment.DIRECTORY_MOVIES;
            } else {
                base = MediaStore.Audio.Media.EXTERNAL_CONTENT_URI;
                dir = Environment.DIRECTORY_MUSIC;
            }
            ContentValues v = new ContentValues();
            v.put(MediaStore.MediaColumns.DISPLAY_NAME, src.getName());
            v.put(MediaStore.MediaColumns.MIME_TYPE, mime);
            if (Build.VERSION.SDK_INT >= 29) {
                v.put(MediaStore.MediaColumns.RELATIVE_PATH, dir);
            }
            Uri out = getContentResolver().insert(base, v);
            if (out == null) { toast(L("保存失败: 无法创建条目", "Save failed: cannot create entry")); return; }
            InputStream in = new FileInputStream(src);
            OutputStream o = getContentResolver().openOutputStream(out);
            byte[] buf = new byte[65536];
            int n;
            try {
                while ((n = in.read(buf)) > 0) o.write(buf, 0, n);
            } finally {
                in.close();
                o.close();
            }
            toast(L("已保存到相册", "Saved to gallery"));
        } catch (Exception e) {
            toast(L("保存失败: ", "Save failed: ") + e.getMessage());
        }
    }

    private void callback(String fn, String argJs) {
        web.post(new Runnable() {
            @Override public void run() {
                web.evaluateJavascript(fn + "(" + argJs + ")", null);
            }
        });
    }

    private String pathsToJson(ArrayList<String> list) {
        StringBuilder sb = new StringBuilder("[");
        for (int i = 0; i < list.size(); i++) {
            if (i > 0) sb.append(",");
            sb.append(jsonStr(list.get(i)));
        }
        return sb.append("]").toString();
    }

    private String jsonStr(String s) {
        StringBuilder sb = new StringBuilder("\"");
        for (char ch : s.toCharArray()) {
            switch (ch) {
                case '"': sb.append("\\\""); break;
                case '\\': sb.append("\\\\"); break;
                case '\n': sb.append("\\n"); break;
                case '\r': sb.append("\\r"); break;
                case '\t': sb.append("\\t"); break;
                default:
                    if (ch < 0x20) sb.append(String.format("\\u%04x", (int) ch));
                    else sb.append(ch);
            }
        }
        return sb.append("\"").toString();
    }

    /** 暴露给前端 JS 的桥。 */
    private class AppBridge {
        /** 选一个导出目标目录, 选完回调 window[cb](绝对路径)。cb 缺省走 __expDest。 */
        @JavascriptInterface
        public void pickDirFor(final String cb) {
            runOnUiThread(new Runnable() {
                @Override public void run() {
                    pendingDirCb = (cb == null || cb.trim().isEmpty()) ? "__expDest" : cb.trim();
                    Intent i = new Intent(Intent.ACTION_OPEN_DOCUMENT_TREE);
                    i.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION
                            | Intent.FLAG_GRANT_WRITE_URI_PERMISSION
                            | Intent.FLAG_GRANT_PERSISTABLE_URI_PERMISSION);
                    try {
                        startActivityForResult(i, REQ_DIR_EXPORT);
                    } catch (Exception e) {
                        toast(L("无可用文件管理器", "No file manager available"));
                    }
                }
            });
        }

        /** 让媒体库立刻索引这个文件/目录。导出到相册后不扫一下, 有的 ROM 要等重启才出现。 */
        @JavascriptInterface
        public void scanMedia(final String path) {
            try {
                if (path == null || path.trim().isEmpty()) return;
                android.media.MediaScannerConnection.scanFile(
                        MainActivity.this, new String[]{path.trim()}, null, null);
            } catch (Throwable ignored) {}
        }
        /** 内置运行时自检：跑 selfcheck.py，结果回抛 window.__selfCheckDone(text)。 */
        @JavascriptInterface
        public void selfCheckAsync() {
            new Thread(new Runnable() {
                public void run() {
                    final String out = selfCheck(web);
                    try { writeSmall(new File(getFilesDir(), "selfcheck.txt"), out); } catch (Throwable ignored) {}
                    runOnUiThread(new Runnable() {
                        public void run() {
                            try {
                                web.evaluateJavascript("window.__selfCheckDone&&window.__selfCheckDone("
                                        + org.json.JSONObject.quote(out) + ")", null);
                            } catch (Throwable ignored) {}
                        }
                    });
                }
            }).start();
        }
        /** 自检报告的落地路径（selfcheck.py 自己会写，这里只是告诉前端去哪找）。 */
        @JavascriptInterface
        public String selfCheckReportPath() {
            try {
                File dl = new File(Environment.getExternalStorageDirectory(), "Download");
                File f = new File(dl, "UnityAssetStudio-selfcheck.txt");
                if (f.exists()) return f.getAbsolutePath();
            } catch (Throwable ignored) {}
            return new File(getFilesDir(), "selfcheck.txt").getAbsolutePath();
        }
        /** 触觉反馈。kind: "light"(默认) / "medium" / "heavy" / "double" */
        @JavascriptInterface
        public void haptic(String kind) {            try {
                Vibrator v = null;
                if (Build.VERSION.SDK_INT >= 31) {
                    VibratorManager vm = (VibratorManager) getSystemService(Context.VIBRATOR_MANAGER_SERVICE);
                    if (vm != null) v = vm.getDefaultVibrator();
                }
                if (v == null) v = (Vibrator) getSystemService(Context.VIBRATOR_SERVICE);
                if (v == null || !v.hasVibrator()) return;

                String k = kind == null ? "light" : kind;
                if (Build.VERSION.SDK_INT >= 30) {
                    if ("heavy".equals(k) || "double".equals(k)) {
                        v.vibrate(VibrationEffect.createPredefined(VibrationEffect.EFFECT_HEAVY_CLICK));
                    } else if ("medium".equals(k)) {
                        v.vibrate(VibrationEffect.createPredefined(VibrationEffect.EFFECT_CLICK));
                    } else {
                        v.vibrate(VibrationEffect.createPredefined(VibrationEffect.EFFECT_TICK));
                    }
                } else if (Build.VERSION.SDK_INT >= 26) {
                    int ms = "heavy".equals(k) ? 32 : ("medium".equals(k) ? 18 : 10);
                    v.vibrate(VibrationEffect.createOneShot(ms, VibrationEffect.DEFAULT_AMPLITUDE));
                } else {
                    v.vibrate("heavy".equals(k) ? 32 : ("medium".equals(k) ? 18 : 10));
                }
            } catch (Throwable ignored) {
            }
        }

        @JavascriptInterface
        public void copyText(final String txt) {
            runOnUiThread(new Runnable() {
                @Override public void run() {
                    try {
                        ClipboardManager cm = (ClipboardManager) getSystemService(Context.CLIPBOARD_SERVICE);
                        cm.setPrimaryClip(ClipData.newPlainText("cmd", txt));
                        Toast.makeText(MainActivity.this, L("已复制到剪贴板", "Copied to clipboard"), Toast.LENGTH_SHORT).show();
                    } catch (Exception e) {
                        Toast.makeText(MainActivity.this, L("复制失败，请手动输入", "Copy failed. Please type it manually."), Toast.LENGTH_SHORT).show();
                    }
                }
            });
        }

        @JavascriptInterface
        public String startBackend() {
            final String[] ret = {"pending"};
            runOnUiThread(new Runnable() {
                @Override public void run() { ret[0] = tryStartBackend(); }
            });
            try { Thread.sleep(350); } catch (InterruptedException ignored) {}
            return ret[0];
        }

        @JavascriptInterface
        public int apiPort() {
            return apiPort;
        }

        @JavascriptInterface
        public String backendEnv() {
            return "embedded";
        }

        @JavascriptInterface
        public String versionName() {
            return verName();
        }

        // 语言选择落 SharedPreferences：file:// 下 localStorage 有时写不进，
        // 页面初始化优先读这里，保证切了 EN 之后 refresh 还在
        @JavascriptInterface
        public String lang() {
            try { return getSharedPreferences("ual", MODE_PRIVATE).getString("lang", ""); }
            catch (Throwable t) { return ""; }
        }

        @JavascriptInterface
        public void setLang(String v) {
            try {
                getSharedPreferences("ual", MODE_PRIVATE).edit()
                    .putString("lang", "en".equals(v) ? "en" : "zh").apply();
            } catch (Throwable ignored) {}
        }

        @JavascriptInterface
        public String showLog() {
            StringBuilder sb = new StringBuilder();
            for (String n : new String[]{"pybridge.log", "backend.log"}) {
                File f = new File(getFilesDir(), n);
                if (!f.exists()) continue;
                sb.append("==== ").append(n).append(" (").append(f.length()).append(" B) ====\n");
                try {
                    java.io.RandomAccessFile raf = new java.io.RandomAccessFile(f, "r");
                    long len = raf.length();
                    long from = Math.max(0, len - 2600);
                    raf.seek(from);
                    byte[] b = new byte[(int) (len - from)];
                    raf.readFully(b);
                    raf.close();
                    sb.append(new String(b, "UTF-8")).append("\n\n");
                } catch (Throwable t) {
                    sb.append("读取失败: ").append(t).append("\n");
                }
            }
            if (sb.length() == 0) return "还没有日志（后端没跑到写日志那一步）";
            return sb.toString();
        }

        @JavascriptInterface
        public boolean hasAllFiles() {
            return MainActivity.this.hasAllFiles();
        }

        @JavascriptInterface
        public void openAllFilesSettings() {
            runOnUiThread(new Runnable() { public void run() {
                if (Build.VERSION.SDK_INT < 30) { toast(L("Android 11 以下默认已可写公共存储",
                    "Below Android 11, public storage is writable by default")); return; }
                try {
                    startActivity(new Intent(
                            android.provider.Settings.ACTION_MANAGE_APP_ALL_FILES_ACCESS_PERMISSION,
                            Uri.parse("package:" + getPackageName())));
                } catch (Throwable t) {
                    try {
                        startActivity(new Intent(android.provider.Settings.ACTION_MANAGE_ALL_FILES_ACCESS_PERMISSION));
                    } catch (Throwable ignored) {}
                }
            }});
        }

        /**
         * 一键唤醒: 把 Termux 拉到前台(让系统恢复它的进程) -> 等它就绪 -> 发启动命令 -> 切回本 App。
         * 立刻返回 "fired", 由前端轮询 /api/status 判断是否真的起来了。
         */
        @JavascriptInterface
        public String wakeAndStart() {
            if (!termuxInstalled()) return "no-termux";
            new Thread(new Runnable() {
                @Override public void run() {
                    try {
                        runOnUiThread(new Runnable() {
                            @Override public void run() { openTermux(); }
                        });
                        Thread.sleep(1600);          // 等 Termux 回到前台、RunCommandService 就绪
                        runOnUiThread(new Runnable() {
                            @Override public void run() {
                                try { tryStartBackend(); } catch (Throwable ignored) {}
                            }
                        });
                        Thread.sleep(900);           // 让命令真正被 Termux 收下
                        runOnUiThread(new Runnable() {
                            @Override public void run() { backToSelf(); }
                        });
                    } catch (InterruptedException ignored) {
                    }
                }
            }).start();
            return "fired";
        }

        @JavascriptInterface
        public void openTermux() {
            runOnUiThread(new Runnable() {
                @Override public void run() { openTermux(); }
            });
        }

        @JavascriptInterface
        public void pickImages() {
            runOnUiThread(new Runnable() {
                @Override public void run() { startPick(true); }
            });
        }

        @JavascriptInterface
        public void pickAudio() {
            runOnUiThread(new Runnable() {
                @Override public void run() { startPick(false); }
            });
        }

        @JavascriptInterface
        public void listApps() {
            runOnUiThread(new Runnable() {
                @Override public void run() { MainActivity.this.listApps(); }
            });
        }

        @JavascriptInterface
        public void pickApk() {
            runOnUiThread(new Runnable() {
                @Override public void run() { startPickApk(); }
            });
        }

        @JavascriptInterface
        public void pickDir() {
            runOnUiThread(new Runnable() {
                @Override public void run() { startPickDir(); }
            });
        }

        @JavascriptInterface
        public void shareFile(final String path) {
            runOnUiThread(new Runnable() {
                @Override public void run() { shareFile(path); }
            });
        }

        @JavascriptInterface
        public void saveToGallery(final String path) {
            runOnUiThread(new Runnable() {
                @Override public void run() { saveToGallery(path); }
            });
        }
    }

    @Override
    public boolean onKeyDown(int keyCode, KeyEvent event) {
        if (keyCode == KeyEvent.KEYCODE_BACK) {
            if (web != null && web.canGoBack()) {
                web.goBack();
                return true;
            }
            long now = System.currentTimeMillis();
            if (now - lastBack < 2000) { finish(); return true; }
            lastBack = now;
            Toast.makeText(this, L("再按一次退出", "Press back again to exit"), Toast.LENGTH_SHORT).show();
            return true;
        }
        return super.onKeyDown(keyCode, event);
    }

    @Override
    protected void onPause() { super.onPause(); if (web != null) web.onPause(); }

    @Override
    protected void onResume() { super.onResume(); if (web != null) web.onResume(); }

    @Override
    protected void onDestroy() {
        if (web != null) {
            web.removeAllViews();
            web.destroy();
            web = null;
        }
        super.onDestroy();
    }
}
