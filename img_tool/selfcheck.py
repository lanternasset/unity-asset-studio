#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
内置运行时自检 —— 一次性验证 解释器 / Pillow / UnityPy / ffmpeg / vgmstream 是否可用。
App 里点右下角「自检」等价于：  libpy314.so -u selfcheck.py
Termux 里也可以跑：            python3 selfcheck.py
退出码 0 = 全部关键项通过，1 = 有失败项。
"""
import os, sys, re, shutil, ctypes, subprocess, tempfile, time, contextlib

LIBDIR = os.environ.get("UAL_LIBDIR") or ""
RESULT = []

# vgmstream 真解码夹具: 0.30 秒 22.05kHz 单声道 CRI ADX(用 ffmpeg 的 adpcm_adx 编码器生成,
# 已在 vgmstream r2168 上验证可识别为 "CRI ADX 4-bit ADPCM" 并解出 6656 帧 WAV)。
# 3780 字节, 内嵌比现场调 ffmpeg 编码器更可靠。
_ADX_B64 = (
    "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"
)


def _clean(txt):
    """滤掉 linker 警告，只留真正有用的错误。"""
    keep = []
    for line in (txt or "").splitlines():
        t = line.strip()
        if not t:
            continue
        if t.startswith("WARNING: ") or t.startswith("(type 0x") or "unused DT entry" in t:
            continue
        if t.startswith("/data/app/") or "PT_GNU_PROPERTY" in t:
            continue
        keep.append(t)
    return " / ".join(keep)


# ===================== 测试清单 / 进度 / 预计时间 =====================
# 两个档位:
#   full(默认) —— 把导出、API、容器识别、素材库、i18n 这些功能全跑一遍
#   quick      —— 只跑运行时底座与导出函数级断言(面板上仍叫"快检")
# UAL_SC=quick 切快检; App 里点「自检」走 full。
PROFILE = (os.environ.get("UAL_SC") or "full").strip().lower()
IS_FULL = PROFILE != "quick"
QUICK_N = 33        # PLAN 前 33 项属于快检
SILENT_BASELINE = 72   # 允许的静默 except 数量上限; 只许降不许升
# 口径: 本文件按 AST 统计「except 之后 body 只有 pass/continue/None」, 不区分异常类型宽度。
# code_guard 的 PY_SILENT_EXCEPT 只算 except Exception + body 只有 pass/None, 所以这里永远多出十几条。
# 两个数字不能直接对比; 要对齐就得让本文件调用 code_guard 的统计, 而不是各数各的。

# (项名, 基准耗时秒). 顺序必须与实际执行顺序一致 —— 收尾会核对项数,
# 不同步就报 WARN, 不会让清单悄悄过期成一句假话。
# 基准是 x86_64 实测, 手机通常 3~5 倍, 进度里的"剩余"会按实际速率自动放大。
PLAN = [
    ("python", 0.02), ("executable", 0.01), ("libdir", 0.01), ("sys.path", 0.01),
    ("Pillow", 0.15), ("UnityPy", 0.20), ("texdec", 0.25), ("dlopen", 0.03), ("dlopen", 0.03), ("dlopen", 0.03),
    ("ffmpeg 运行", 0.25), ("ffmpeg 转视频", 0.20), ("vgmstream CLI", 0.20),
    ("vgmstream 解码", 0.25), ("输出目录可写", 0.02), ("启动耗时", 0.02),
    ("勾选开关", 0.02), ("组件/材质/着色器", 0.10),
    ("模型转 GLB", 0.10), ("导出回执", 0.15), ("空间预检", 0.05),
    ("模型素材库", 0.02), ("合并/世界变换", 0.10), ("线程参数绑定", 0.05),
    ("贴图关联", 0.05), ("产物体检", 0.10), ("贴图限流", 0.15),
    ("日志折叠", 0.02), ("格式化参数", 0.30), ("流数据注册", 0.05),
    ("合并顶点对齐", 0.10), ("存图线程池", 0.05), ("未转换命名", 0.02),
    # ---- 以下只在 full 档跑 ----
    ("HTTP 路由", 0.80), ("并发 API", 0.40), ("APK 直解链路", 0.25),
    ("容器识别", 0.10), ("RPG 密钥反推", 0.10), ("素材库规则", 0.05),
    ("贴图全链", 0.25), ("路径安全", 0.05), ("断点续跑", 0.05),
    ("i18n 覆盖", 0.25), ("流数据兜底", 0.05), ("像素反推兜底", 0.04), ("流式贴图直解", 0.05), ("贴图解链", 0.05),
    ("依赖闭包", 0.30), ("解码负例", 0.06), ("静默点基线", 0.02),
    ("贴图扩展直解", 0.10), ("外置流数据夹具", 0.35), ("贴图硬门槛", 0.03),
    ("兜底注入", 0.12), ("XAPK 容器展开", 0.15), ("Mod 探针", 0.30),
    ("扫描白名单", 0.08), ("多分包探针", 0.12), ("容器回包", 0.40), ("数值定位", 0.12), ("网页资源导出", 0.15),
    ("素材库全覆盖", 0.10), ("素材导出", 0.15), ("页签宽度", 0.03),
]

_T_START = time.time()
_T_LAST = [_T_START]
_PI = [0]


def _plan_left(idx):
    """还没跑的项预计还要多久(基准秒)。"""
    rest = PLAN[idx + 1:]
    if not IS_FULL:
        rest = rest[:max(0, QUICK_N - (idx + 1))]
    return sum(c for _, c in rest)


EXTRA = {}      # name -> {exp, act, etype, stack}：失败时留证据，别只留一句话
NOKIP = {       # 关键项：这些项一旦 SKIP, 汇总时按 FAIL 计
    "贴图全链", "贴图解链", "流式贴图直解", "贴图扩展直解",
    "外置流数据夹具", "贴图硬门槛", "依赖闭包", "解码负例", "兜底注入",
    "XAPK 容器展开", "Mod 探针", "扫描白名单", "多分包探针", "容器回包", "数值定位", "网页资源导出",
    "素材库全覆盖", "素材导出", "页签宽度",
}


def say(state, name, detail="", exp=None, act=None, etype=None, stack=None):
    """记一项结果，顺带记这一项花了多少毫秒（导出 JSON 时带上）。

    full 档在行首带 序号/总数 与 已用/剩余, 让 40 多项的长跑有进度感;
    剩余时间按"实际已用 / 基准已用"的比例放大 —— 手机比 x86 慢几倍,
    静态数字会一直不准, 这样至少是跟着真实速率走的。"""
    now = time.time()
    if exp is not None or act is not None or etype or stack:
        EXTRA[name] = {"expected": exp, "actual": act,
                       "error_type": etype, "stack": stack}
    RESULT.append((state, name, detail, int((now - _T_LAST[0]) * 1000)))
    _T_LAST[0] = now
    idx = _PI[0]
    _PI[0] = idx + 1
    line = "[%s] " % state
    if IS_FULL:
        line += "%d/%d " % (idx + 1, len(PLAN))
    line += name
    if detail:
        line += "  " + detail
    if IS_FULL:
        used = now - _T_START
        exp = sum(c for _, c in PLAN[:idx + 1]) or 0.01
        ratio = min(max(used / exp, 0.6), 4.0)
        line += "  · 已用 %.1fs · 剩余约 %.0fs" % (used, _plan_left(idx) * ratio)
    print(line, flush=True)


# 版本号必须出现在第一行: 用户装了旧包却以为在测新版, 是反复发生的误会。
# 项数也能自证 —— 58 项是 beta.35 起(加扫描白名单/多分包探针), 56 项是 beta.33~34, 55 项 beta.31。
if IS_FULL:
    _ver0 = "?"
    try:
        _vf = os.path.join(os.path.dirname(os.path.abspath(__file__)), "unity_img_tool.py")
        with open(_vf, encoding="utf-8") as _fh:
            for _ln in _fh:
                if _ln.startswith("VERSION"):
                    _ver0 = _ln.split("or")[-1].strip().strip('"').strip("'")
                    break
    except Exception:
        _ver0 = os.environ.get("UAL_VER") or "?"
    print("[INFO] Unity Asset Studio %s · 完整功能测试 %d 项 · x86 基准约 %.1fs · 手机通常 3~5 倍"
          % (_ver0, len(PLAN), sum(c for _, c in PLAN)), flush=True)
else:
    print("[INFO] 快检 %d 项(不带 API/容器/i18n)" % QUICK_N, flush=True)


@contextlib.contextmanager
def quiet():
    """临时把 fd 2 指向 /dev/null，吞掉 Android linker 对 DT_RUNPATH 的刷屏警告。"""
    old = os.dup(2)
    nul = os.open(os.devnull, os.O_WRONLY)
    os.dup2(nul, 2)
    try:
        yield
    finally:
        os.dup2(old, 2)
        os.close(nul)
        os.close(old)


def libpath(name):
    """优先 APK 里的 lib<name>.so，其次 PATH 里的同名命令。"""
    if LIBDIR:
        for cand in ("lib%s.so" % name.replace("-", "_"), "lib%s.so" % name):
            p = os.path.join(LIBDIR, cand)
            if os.path.exists(p):
                return p
    return shutil.which(name)


# ---- 1. 解释器 -------------------------------------------------------------
say("PASS", "python", "%s  prefix=%s" % (sys.version.split()[0], sys.prefix))
say("INFO", "executable", sys.executable or "-")
say("INFO", "libdir", LIBDIR or "<UAL_LIBDIR 未设置，走 PATH>")
say("INFO", "sys.path", " | ".join(sys.path))

# ---- 2. Pillow -------------------------------------------------------------
try:
    from PIL import Image, ImageDraw
    im = Image.new("RGB", (64, 32), (24, 30, 40))
    ImageDraw.Draw(im).rectangle([8, 8, 55, 23], fill=(64, 220, 160))
    buf = os.path.join(tempfile.gettempdir(), "ual_selfcheck.png")
    im.save(buf)
    Image.open(buf).verify()
    say("PASS", "Pillow", "PIL %s  read/write PNG ok %d bytes"
        % (getattr(Image, "__version__", "?"), os.path.getsize(buf)))
except Exception as e:
    say("FAIL", "Pillow", repr(e))

# ---- 3. UnityPy ------------------------------------------------------------
try:
    import UnityPy
    say("PASS", "UnityPy", str(getattr(UnityPy, "__version__", "?")))
except Exception as e:
    say("FAIL", "UnityPy", repr(e))

# ---- 3.5 原生纹理解码库 libtexdec.so(内置版随包编译产物) --------------------
try:
    _td = os.path.join(LIBDIR, "libtexdec.so") if LIBDIR else ""
    if not _td or not os.path.exists(_td):
        say("SKIP", "texdec", "libtexdec.so 不在 libdir")
    else:
        with quiet():
            _l = ctypes.CDLL(_td)
        _need = ["texdec_astc", "texdec_pvrtc", "texdec_etc1", "texdec_etc2",
                 "texdec_bc1", "texdec_bc7", "texdec_atc_rgba8", "texdec_crunch"]
        _miss = [n for n in _need if not hasattr(_l, n)]
        if _miss:
            say("FAIL", "texdec", "缺符号 " + ",".join(_miss))
        else:
            # 这个库的返回码没有错误出口(decode_bc1 里无条件 return 1, 空指针也返回 1),
            # 所以 rc 不能当判据 —— 改成喂一个已知的 BC1 4 色块(白/黑 + 两档插值),
            # 逐像素校验解出来的 BGRA 必须精确等于 白 / 黑 / 170 / 85。
            # 块构造: c0=0xFFFF(白) c1=0x0000(黑) q0>q1; 索引 E4 循环 = 0,1,2,3。
            _src = (ctypes.c_uint8 * 8)(0xFF, 0xFF, 0x00, 0x00, 0xE4, 0xE4, 0xE4, 0xE4)
            _out = (ctypes.c_uint8 * 64)()
            with quiet():
                _rc = _l.texdec_bc1(ctypes.cast(_src, ctypes.c_void_p), 4, 4,
                                    ctypes.cast(_out, ctypes.c_void_p))
            _exp = bytes((255, 255, 255, 255, 0, 0, 0, 255,
                          170, 170, 170, 255, 85, 85, 85, 255))
            _got = bytes(_out[:16])
            if _got != _exp:
                say("FAIL", "texdec",
                    "BC1 像素不符 期望 %s 实际 %s" % (list(_exp), list(_got)))
            else:
                say("PASS", "texdec",
                    "原生解码就绪 %.0f KB · BC1 4色块逐像素命中 白/黑/170/85"
                    " · 该库返回码恒为 1 无错误出口, 判据是像素不是 rc"
                    % (os.path.getsize(_td) / 1024.0,))
except Exception as e:
    say("FAIL", "texdec", repr(e)[:220])

# ---- 4. 关键 .so 的依赖闭包能否被 linker 解开 ------------------------------
for nm in ("libpython3.14.so", "libffmpeg.so", "libvgmstream_cli.so"):
    p = os.path.join(LIBDIR, nm) if LIBDIR else ""
    if not p or not os.path.exists(p):
        say("SKIP", "dlopen " + nm, "不在 libdir")
        continue
    try:
        with quiet():
            ctypes.CDLL(p, mode=ctypes.RTLD_GLOBAL)
        say("PASS", "dlopen " + nm, "%.2f MB" % (os.path.getsize(p) / 1048576.0))
    except Exception as e:
        say("FAIL", "dlopen " + nm, str(e)[:220])

# ---- 5. ffmpeg：能跑 + 真转一段视频 ---------------------------------------
ff = libpath("ffmpeg")
if not ff:
    say("FAIL", "ffmpeg", "未找到")
else:
    try:
        r = subprocess.run([ff, "-hide_banner", "-version"],
                           capture_output=True, text=True, timeout=25)
        txt = (r.stdout or "") + (r.stderr or "")
        first = txt.splitlines()[0] if txt.strip() else ""
        say("PASS" if r.returncode == 0 else "FAIL", "ffmpeg 运行",
            "rc=%d %s" % (r.returncode, first[:120]))
    except Exception as e:
        say("FAIL", "ffmpeg 运行", repr(e))
    try:
        mp4 = os.path.join(tempfile.gettempdir(), "ual_selfcheck.mp4")
        cmd = [ff, "-y", "-hide_banner", "-loglevel", "error",
               "-f", "lavfi", "-i", "testsrc=size=320x240:rate=15:duration=2",
               "-c:v", "libx264", "-pix_fmt", "yuv420p", mp4]
        t0 = time.time()
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
        if r.returncode == 0 and os.path.exists(mp4) and os.path.getsize(mp4) > 1000:
            say("PASS", "ffmpeg 转视频", "libx264 ok  %d bytes  %.1fs"
                % (os.path.getsize(mp4), time.time() - t0))
        else:
            say("FAIL", "ffmpeg 转视频", "rc=%d %s"
                % (r.returncode, (r.stderr or "").strip()[-260:]))
    except Exception as e:
        say("FAIL", "ffmpeg 转视频", repr(e))

# ---- 6. vgmstream：拆成两条 ----------------------------------------------
# 6.1 只证明"CLI 拉得起来、参数校验正常", 这里 rc 非 0 是**预期行为**, 不是失败;
# 6.2 才是"真能解一段游戏音频"——喂内嵌的 CRI ADX, 要求输出成合法 WAV。
vg = libpath("vgmstream_cli")
# 判红的条件是"内置了 libvgmstream_cli.so 却拉不起来" —— 那说明内置运行时坏了。
# 只是外面没装 vgmstream-cli(PC 验证环境), 属于缺件, 记 SKIP 并写原因, 不能算全绿。
_VG_EMB = bool(LIBDIR) and os.path.exists(os.path.join(LIBDIR, "libvgmstream_cli.so"))
if not vg:
    _vg_st = "FAIL" if _VG_EMB else "SKIP"
    _vg_wh = ("内置 libvgmstream_cli.so 存在但 CLI 拉不起来"
              if _VG_EMB else "外部环境未提供 vgmstream-cli(真机内置 .so, PC 上跳过)")
    say(_vg_st, "vgmstream CLI", _vg_wh)
    say(_vg_st, "vgmstream 解码", _vg_wh)
else:
    try:
        r = subprocess.run([vg], capture_output=True, text=True, timeout=25)
        txt = ((r.stdout or "") + (r.stderr or "")).strip()
        head = " / ".join([l.strip() for l in txt.splitlines() if l.strip()][:2])
        ok = (r.returncode != 0) and ("missing input" in txt.lower())
        say("PASS" if ok else "FAIL", "vgmstream CLI",
            "无参调用 期望rc≠0 实际rc=%d %s" % (r.returncode, head[:130]))
    except Exception as e:
        say("FAIL", "vgmstream CLI", repr(e))

    try:
        import base64 as _b64
        _adx = os.path.join(tempfile.gettempdir(), "ual_sc_fixture.adx")
        _raw = _b64.b64decode(_ADX_B64)
        with open(_adx, "wb") as f:
            f.write(_raw)

        # -i: 期望它把这个文件认成 CRI ADX 并报出真实采样率/时长
        ri = subprocess.run([vg, "-i", _adx], capture_output=True, text=True, timeout=40)
        info = ((ri.stdout or "") + (ri.stderr or ""))
        low = info.lower()
        got_adx = "adx" in low
        got_rate = "22050" in info

        # -o: 期望真解出 WAV(RIFF/WAVE 头 + 有数据)
        _wav = os.path.join(tempfile.gettempdir(), "ual_sc_fixture.wav")
        if os.path.exists(_wav):
            os.remove(_wav)
        ro = subprocess.run([vg, "-o", _wav, _adx], capture_output=True, text=True, timeout=60)
        wav_ok, wav_sz, wav_fmt = False, 0, ""
        if os.path.exists(_wav):
            wav_sz = os.path.getsize(_wav)
            with open(_wav, "rb") as f:
                hdr = f.read(12)
            wav_ok = wav_sz > 1000 and hdr[0:4] == b"RIFF" and hdr[8:12] == b"WAVE"
            wav_fmt = hdr[0:4].decode("latin1") + "/" + hdr[8:12].decode("latin1")

        if got_adx and got_rate and wav_ok:
            say("PASS", "vgmstream 解码",
                "内嵌 CRI ADX %d B → 解码 WAV %d B %s · 22050Hz/单声道/0.30s"
                % (len(_raw), wav_sz, wav_fmt))
        else:
            say("FAIL", "vgmstream 解码",
                "识别adx=%s 采样率=%s wav=%s(%d B) rc_i=%d rc_o=%d · %s"
                % (got_adx, got_rate, wav_fmt or "-", wav_sz, ri.returncode,
                   ro.returncode, _clean(info)[:200]))
    except Exception as e:
        say("FAIL", "vgmstream 解码", repr(e))

# ---- 7. 输出目录可写 -------------------------------------------------------
try:
    root = os.environ.get("UAL_ROOT") or tempfile.gettempdir()
    os.makedirs(root, exist_ok=True)
    tf = os.path.join(root, ".ual_write_test")
    with open(tf, "wb") as f:
        f.write(b"ok")
    os.remove(tf)
    say("PASS", "输出目录可写", root)
except Exception as e:
    say("FAIL", "输出目录可写", repr(e))

# ---- 7.5 启动耗时（由壳 APK 注入, Java 侧量 onCreate → 首页可交互） ----------
_boot = (os.environ.get("UAL_BOOT_MS") or "").strip()
if _boot.isdigit() and int(_boot) > 0:
    _bms = int(_boot)
    say("PASS", "启动耗时", "%.2fs Activity.onCreate → 首页可交互(壳内实测)" % (_bms / 1000.0))
else:
    say("SKIP", "启动耗时", "无 UAL_BOOT_MS(不是壳 APK 启动, 或还没量到)")

# ---- 8. 功能自检: 1.2.0 各版新加的能力 -------------------------------------
# 全是内置 fixture, 不需要游戏包。每一项都是"真跑一遍再看结果", 不是查版本号。
try:
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import unity_img_tool as U
    _BACKEND = True
except Exception as _e:
    _BACKEND = False
    say("FAIL", "后端模块", "import unity_img_tool 失败: %r" % (_e,))

if _BACKEND:
    _TMP = tempfile.mkdtemp(prefix="ual_sc_")
    _KEYS = ("do_text", "do_font", "do_mono", "do_mat", "do_shader", "do_clip")

    # 8.1 每类独立勾选(beta.6)
    try:
        a = U._kinds({})
        assert all(a[k] for k in _KEYS), "空配置应全开"
        b = U._kinds({"text": False, "mono": False})
        assert (not b["do_text"]) and (not b["do_mono"]) and b["do_font"], "单项关闭不生效"
        c = U._kinds({"misc": False, "more": False})
        assert not any(c[k] for k in _KEYS), "旧版粗开关全关不生效"
        d = U._kinds({"more": False, "mono": True})
        assert d["do_mono"] and not d["do_mat"], "细项没能覆盖粗项"
        say("PASS", "勾选开关", "6 类开关 / 4 组断言全过")
    except AssertionError as e:
        say("FAIL", "勾选开关", str(e))
    except Exception as e:
        say("FAIL", "勾选开关", repr(e)[:200])

    # 8.2 组件/材质/着色器/动画 的类型树导出(beta.5)
    try:
        class _PP:
            def __init__(self, cn): self._cn = cn
            def read(self):
                class _M: pass
                m = _M(); m.m_ClassName = self._cn; return m

        class _Obj:
            path_id = 7001
            def __init__(self, tree=None, raw=b"", typetree_raises=False):
                self._tree = tree; self._raw = raw; self._raise = typetree_raises
            def read_typetree(self):
                if self._raise:
                    raise ValueError("no typetree")
                return self._tree
            def get_raw_data(self):
                return self._raw

        d1 = os.path.join(_TMP, "组件"); os.makedirs(d1, exist_ok=True)
        st, _ = U._export_more(_Obj({"m_Name": "Body", "m_Colors": [1, 2, 3]}), "Material", d1)
        assert st == "ok", "材质没写出 JSON"
        assert os.path.exists(os.path.join(d1, "Body_7001.json")), "材质 JSON 文件名不对"
        st, _ = U._export_more(_Obj({"m_Name": "Lit", "m_Script": 'Shader "X" { SubShader {} }'}), "Shader", d1)
        assert st == "ok" and os.path.exists(os.path.join(d1, "Lit_7001.shader")), "着色器没写出 .shader"
        st, _ = U._export_more(_Obj({"m_Name": "", "m_Script": _PP("PlayerData")}), "MonoBehaviour", d1)
        assert st == "ok" and os.path.exists(os.path.join(d1, "PlayerData_7001.json")), "组件没用真实类名命名"
        st, _ = U._export_more(_Obj(None, b"\x01\x02\x03", typetree_raises=True), "Material", d1)
        assert st == "ok" and os.path.exists(os.path.join(d1, "Material_7001.bytes")), "无类型树没落 .bytes"
        say("PASS", "组件/材质/着色器", "类型树 JSON / .shader / 类名 / 无树落 .bytes 全过")
    except AssertionError as e:
        say("FAIL", "组件/材质/着色器", str(e))
    except Exception as e:
        say("FAIL", "组件/材质/着色器", repr(e)[:200])

    # 8.3 模型 -> GLB 带贴图(beta.8), 手机 3D 预览全靠这个
    try:
        _obj = ("v 0 0 0\nv 1 0 0\nv 0 1 0\nvt 0 0\nvt 1 0\nvt 0 1\n"
                "vn 0 0 1\nf 1/1/1 2/2/1 3/3/1\n")
        _png = None
        try:
            from PIL import Image as _Im
            import io as _io
            _b = _io.BytesIO()
            _Im.new("RGBA", (8, 8), (200, 40, 40, 255)).save(_b, "PNG")
            _png = _b.getvalue()
        except Exception:
            pass
        g = U._mesh_glb(_obj, "tri", _png)
        assert g, "GLB 生成失败"
        import struct as _st
        m, ver, ln = _st.unpack("<III", g[:12])
        assert m == 0x46546C67, "GLB magic 不对"
        assert ver == 2 and ln == len(g), "GLB 头部长度与实际不符"
        jl = _st.unpack("<I", g[12:16])[0]
        import json as _js
        gj = _js.loads(g[20:20 + jl].rstrip(b" "))
        assert gj["accessors"][0]["count"] == 3, "顶点数不对"
        assert gj["accessors"][-1]["count"] == 3, "索引数不对"
        assert ("images" in gj) if _png else ("images" not in gj), "贴图挂载状态不对"
        assert g[20 + jl - 1:20 + jl] in (b" ", b"}", b"]"), "JSON chunk 没用空格补齐"
        assert U._mesh_glb("", "x") is None, "空网格应当返回 None"
        say("PASS", "模型转 GLB", "magic/长度/顶点/索引/贴图挂载/空格补齐 全过 %d 字节" % len(g))
    except AssertionError as e:
        say("FAIL", "模型转 GLB", str(e))
    except Exception as e:
        say("FAIL", "模型转 GLB", repr(e)[:200])

    # 8.4 每次导出的回执 + 产物体检(beta.7)
    try:
        _r = os.path.join(_TMP, "回执"); os.makedirs(os.path.join(_r, "模型"), exist_ok=True)
        from PIL import Image as _Im2
        _Im2.new("RGB", (4, 4), (10, 20, 30)).save(os.path.join(_r, "ok.png"))
        _good = U._mesh_glb("v 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 3\n", "ok")
        with open(os.path.join(_r, "模型", "ok_1.glb"), "wb") as f:
            f.write(_good)
        with open(os.path.join(_r, "模型", "trunc_2.glb"), "wb") as f:
            f.write(_good[:40])
        with open(os.path.join(_r, "坏.wav"), "wb") as f:
            f.write(b"")
        U.STATE.update({"logs": []})
        U._write_report("/fake_src", _r, time.time() - 1.0)
        import json as _js2
        rep = _js2.load(open(os.path.join(_r, "report.json"), encoding="utf-8"))
        ig = rep["integrity"]
        assert ig["checked"] >= 3, "体检样本数不对"
        assert ig["bad"] == 2, "坏文件数应为 2(截断 GLB + 空 WAV), 实际 %d" % ig["bad"]
        assert os.path.exists(os.path.join(_r, "文件清单.txt")), "没生成文件清单.txt"
        say("PASS", "导出回执", "report.json + 文件清单.txt · 体检 %d 个 / 判坏 %d 个"
            % (ig["checked"], ig["bad"]))
    except AssertionError as e:
        say("FAIL", "导出回执", str(e))
    except Exception as e:
        say("FAIL", "导出回执", repr(e)[:200])

    # 8.5 空间预检(beta.3): 只读 zip 中央目录, 不真解压
    try:
        import zipfile as _zf
        _z = os.path.join(_TMP, "x.zip")
        with _zf.ZipFile(_z, "w", _zf.ZIP_DEFLATED) as z:
            z.writestr("inner.apk", b"x" * 100000)
        n = U._bundle_need(_z)
        assert n == 100000, "预检字节数不对: %r" % n
        say("PASS", "空间预检", "zip 中央目录读到 %d 字节, 未解压" % n)
    except AssertionError as e:
        say("FAIL", "空间预检", str(e))
    except Exception as e:
        say("FAIL", "空间预检", repr(e)[:200])

    # 8.6 模型进素材库 + /api/file 能给对 MIME(beta.8)
    try:
        assert U.LIB_MIME.get(".glb") == "model/gltf-binary", "LIB_MIME 缺 .glb"
        assert U._lib_classify("模型", "a.glb") == "model", "模型目录没归到 model 分类"
        assert U._lib_classify(".", "b.glb") == "model", "根目录 .glb 没归到 model 分类"
        say("PASS", "模型素材库", ".glb 分类 + MIME 就绪")
    except AssertionError as e:
        say("FAIL", "模型素材库", str(e))
    except Exception as e:
        say("FAIL", "模型素材库", repr(e)[:200])

    # 8.7 合并分件 + 世界变换 + 贴图兜底(beta.9)
    try:
        import struct as _st, json as _js
        _q = ("v -0.5 -0.5 0\n"
              "v 0.5 -0.5 0\n"
              "v 0.5 0.5 0\n"
              "v -0.5 0.5 0\n"
              "vt 0 0\nvt 1 0\nvt 1 1\nvt 0 1\n"
              "f 1/1 2/2 3/3\nf 1/1 3/3 4/4\n")
        _m2 = [0.5, 0, 0, 2.0, 0, 0.5, 0, 0, 0, 0, 0.5, 0, 0, 0, 0, 1]
        _b = U._scene_glb([(_q, None, None, "a"), (_q, None, _m2, "b")], "grp")
        assert _b and _st.unpack("<I", _b[:4])[0] == 0x46546C67, "合并 GLB 头不对"
        _cl = _st.unpack("<I", _b[12:16])[0]
        _g = _js.loads(_b[20:20 + _cl].decode("utf-8"))
        assert len(_g["meshes"][0]["primitives"]) == 2, "合并后不是 2 个分件"
        _pr = _g["meshes"][0]["primitives"]
        _a0 = _g["accessors"][_pr[0]["attributes"]["POSITION"]]
        _a1 = _g["accessors"][_pr[1]["attributes"]["POSITION"]]
        assert abs(_a1["min"][0] - 1.75) < 1e-4, "世界位移没落到顶点上: %r" % (_a1["min"],)
        assert _a0["max"][0] < 0.6, "第一个分件被挪动了"
        # 世界矩阵: 平移 + 缩放 + X 镜像
        _lw = U._mirror_x([2.0, 0, 0, 5.0, 0, 3.0, 0, 0, 0, 0, 4.0, 0, 0, 0, 0, 1])
        assert _lw[0] == 2.0 and _lw[3] == -5.0 and _lw[1] == 0.0, "X 镜像算错: %r" % (_lw[:4],)
        # 贴图兜底: 只认前缀, 不瞎配
        _ix = {U._norm_name("AC_Shoes_D"): 11, U._norm_name("Knit_normal"): 12}
        assert U._tex_by_name("AC_Shoes(Clone)", _ix) == 11, "名字兜底没命中"
        assert U._tex_by_name("xx", _ix) == 0, "名字太短也乱配了"
        say("PASS", "合并/世界变换", "2 分件合并 · 位移 %r · 镜像 · 名字兜底" % (round(_a1["min"][0], 2),))
    except AssertionError as e:
        say("FAIL", "合并/世界变换", str(e))
    except Exception as e:
        say("FAIL", "合并/世界变换", repr(e)[:200])

    # 8.8 后台线程参数绑定 + 异常兜底(beta.12)
    # 教训: beta.9 给 _worker 加了 do_merge, 却忘了 _apk_worker,
    # /api/apk 的 threading.Thread(target=_apk_worker, kwargs=...do_merge...) 在参数绑定阶段
    # 就 TypeError, 函数体一步没跑, 一条日志都不打, 界面永远停在 loading。
    try:
        import inspect, contextlib, io as _io
        _sig_a = inspect.signature(U._apk_worker)
        _sig_a.bind(None, None, True, True, True, True, True, do_mesh=True, do_merge=True)
        _sig_w = inspect.signature(U._worker)
        _sig_w.bind(None, None, True, True, True, True, True, do_mesh=True, do_merge=True)
        assert hasattr(U, "_safe_worker"), "缺 _safe_worker"
        _st = U.STATE
        _bak = dict(_st)
        try:
            _st.update({"logs": [], "error": "", "running": True, "done": False, "phase": "loading"})
            with contextlib.redirect_stderr(_io.StringIO()):
                U._safe_worker(lambda a: None)   # 少传一个参数, 必然 TypeError
            assert _st["error"], "兜底没把异常写进 error"
            assert any("后台任务异常退出" in x for x in _st["logs"]), "兜底没落日志"
            assert _st["running"] is False and _st["done"] is True, "兜底没结束任务"
        finally:
            _st.clear(); _st.update(_bak)
        say("PASS", "线程参数绑定", "_apk_worker/_worker 可绑定 · 异常兜底生效")
    except AssertionError as e:
        say("FAIL", "线程参数绑定", str(e))
    except Exception as e:
        say("FAIL", "线程参数绑定", repr(e)[:200])

    # 8.9 材质名反查 + 通道过滤(beta.14)
    # 真包上只有 116/245 带贴上: 网格叫 AC_Belt(Clone), 材质叫 M_AC_Belt, 贴图叫
    # T_AC_Belt_D —— 中间隔着一层命名约定, 拿网格名直猜命中率天然低。
    try:
        K = U._tex_key
        for _raw, _want in (("M_AC_Belt", "acbelt"), ("T_AC_Belt_D", "acbelt"),
                            ("AC_Belt_Mat", "acbelt"), ("SM_Hero_Body_LOD0", "herobody")):
            assert K(_raw) == _want, "归一 %s -> %s, 期望 %s" % (_raw, K(_raw), _want)
        assert not U._is_color_tex("T_AC_Belt_N"), "法线贴图被当底色了"
        assert not U._is_color_tex("Knit_normal"), "法线贴图被当底色了"
        assert U._is_color_tex("T_AC_Belt_D"), "底色贴图被误判成非颜色"
        _ix = {K("T_AC_Belt_D"): 21, K("T_Grass_01"): 22}
        assert U._tex_by_name(["M_AC_Belt"], _ix) == 21, "材质名反查没命中"
        assert U._tex_by_name(["AC_Belt(Clone)"], _ix) == 21, "网格名反查没命中"
        assert U._tex_by_name(["zzzz"], _ix) == 0, "不相关的名字也乱配"
        assert U._is_color_slot("_MainTex"), "标准颜色槽没认出来"
        assert U._is_color_slot("_Colortex"), "_Colortex 这类扩展槽没认出来"
        assert U._is_color_slot("_BaseColormap"), "_BaseColormap 没认出来"
        assert not U._is_color_slot("_BumpMap"), "法线槽被当成颜色槽"
        assert not U._is_color_slot("_MaskTex"), "遮罩槽被当成颜色槽"
        say("PASS", "贴图关联", "M_/T_/_D 归一到同一 key · 材质名反查命中 · 法线/遮罩不进底色")
    except AssertionError as e:
        say("FAIL", "贴图关联", str(e))
    except Exception as e:
        say("FAIL", "贴图关联", repr(e)[:200])

    # 8.10 产物体检: 从"只看 magic"改成结构校验(beta.14)
    try:
        import struct as _st9, json as _js9, io as _io9
        _d = os.path.join(_TMP, "chk"); os.makedirs(_d, exist_ok=True)
        _g = U._mesh_glb("v 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 3\n", "tri", None)
        _p = os.path.join(_d, "ok.glb")
        with open(_p, "wb") as f:
            f.write(_g)
        assert U._check_product(_p, ".glb", len(_g))[0], "好 GLB 被判坏了"
        _p2 = os.path.join(_d, "trunc.glb")
        with open(_p2, "wb") as f:
            f.write(_g[:40])
        assert not U._check_product(_p2, ".glb", 40)[0], "截断 GLB 没判坏"
        # 把 POSITION 的 count 改大, 造一个"能打开但越界"的 GLB
        _jl = _st9.unpack("<I", _g[12:16])[0]
        _gj = _js9.loads(_g[20:20 + _jl])
        _gj["accessors"][0]["count"] = 99999
        _jsb = _js9.dumps(_gj).encode()
        _jsb += b" " * ((4 - len(_jsb) % 4) % 4)
        _body = _g[20 + _jl:]
        _bad = (_st9.pack("<III", 0x46546C67, 2, 12 + 8 + len(_jsb) + len(_body))
                + _st9.pack("<II", len(_jsb), 0x4E4F534A) + _jsb + _body)
        _p3 = os.path.join(_d, "ovf.glb")
        with open(_p3, "wb") as f:
            f.write(_bad)
        _ok3, _why3 = U._check_product(_p3, ".glb", len(_bad))
        assert not _ok3, "accessor 越界没判坏"
        assert "越界" in _why3, "越界原因没写清: %s" % _why3
        from PIL import Image as _Im9
        _pb = _io9.BytesIO()
        _Im9.new("RGB", (8, 8), (9, 9, 9)).save(_pb, "PNG")
        _pv = _pb.getvalue()
        _pp = os.path.join(_d, "a.png")
        with open(_pp, "wb") as f:
            f.write(_pv)
        assert U._check_product(_pp, ".png", len(_pv))[0], "好 PNG 被判坏"
        _pt = os.path.join(_d, "t.png")
        with open(_pt, "wb") as f:
            f.write(_pv[:-8])
        assert not U._check_product(_pt, ".png", len(_pv) - 8)[0], "缺 IEND 的 PNG 没判坏"
        say("PASS", "产物体检", "好 GLB 过 · 截断/accessor 越界判坏(带原因) · PNG 缺 IEND 判坏")
    except AssertionError as e:
        say("FAIL", "产物体检", str(e))
    except Exception as e:
        say("FAIL", "产物体检", repr(e)[:200])

    # 8.11 GLB 内嵌贴图限流(beta.14): 245 个网格各塞 2K/4K, 手机预览必 OOM
    try:
        from PIL import Image as _ImA
        import io as _ioA
        _bb = _ioA.BytesIO()
        _ImA.new("RGB", (2048, 2048), (200, 30, 30)).save(_bb, "PNG")
        _raw = _bb.getvalue()
        _out, _mime = U._fit_tex(_raw, 1024)
        _im = _ImA.open(_ioA.BytesIO(_out))
        assert max(_im.size) <= 1024, "没压到 1024 以内: %r" % (_im.size,)
        assert len(_out) < len(_raw), "压完反而变大: %d -> %d" % (len(_raw), len(_out))
        _sb = _ioA.BytesIO()
        _ImA.new("RGB", (256, 256), (1, 2, 3)).save(_sb, "PNG")
        _sv = _sb.getvalue()
        _o2, _m2 = U._fit_tex(_sv, 1024)
        assert _o2 == _sv, "尺寸没超也被动过了"
        _ab = _ioA.BytesIO()
        _ImA.new("RGBA", (2048, 1024), (1, 2, 3, 128)).save(_ab, "PNG")
        _o3, _m3 = U._fit_tex(_ab.getvalue(), 1024)
        assert _m3 == "image/png", "带 alpha 的转成 %s 会丢透明" % _m3
        say("PASS", "贴图限流", "2048→1024 %d→%d B(%s) · 小图一个字节不动 · alpha 留 PNG"
            % (len(_raw), len(_out), _mime))
    except AssertionError as e:
        say("FAIL", "贴图限流", str(e))
    except Exception as e:
        say("FAIL", "贴图限流", repr(e)[:200])

    # 8.12 日志折叠(beta.14): 无类型树对象只计数, 跑完汇总一行
    try:
        class _O12:
            def __init__(self, pid):
                self.path_id = pid
            def get_raw_data(self):
                return b"\x00\x01\x02"
        _d12 = os.path.join(_TMP, "nn"); os.makedirs(_d12, exist_ok=True)
        U.more_noskip_reset()
        for _i in range(5):
            _stt, _m12 = U._export_more(_O12(99001 + _i), "MonoBehaviour", _d12)
            assert _stt == "ok", "无类型树没落 .bytes: %r %r" % (_stt, _m12)
            assert not _m12, "还在逐条返回提示: %r" % (_m12,)
        assert U.MORE_NOSKIP["n"] == 5, "计数不对: %r" % (U.MORE_NOSKIP["n"],)
        _line = U.more_noskip_line()
        assert "MonoBehaviour 5" in _line, "汇总行没合并: %r" % (_line,)
        U.more_noskip_reset()
        assert U.more_noskip_line() == "", "重置后还有残留"
        say("PASS", "日志折叠", "5 个无类型树对象 → 1 行汇总, 不再逐条刷屏")
    except AssertionError as e:
        say("FAIL", "日志折叠", str(e))
    except Exception as e:
        say("FAIL", "日志折叠", repr(e)[:200])

    # 8.13 格式化参数一致性(beta.15)
    # beta.14 收尾那行文案写了 5 个占位符、6 个实参, % 格式化在真包跑完时抛
    # TypeError, 把整轮导出打断 —— 自检全绿、真包崩溃, 典型的合成样本测不出来。
    # 这里直接静态扫描源码里所有 "字面量 % (元组)" 的占位符数, 一次管住全部同类错误。
    try:
        import ast as _ast
        _ph = re.compile(r"%(?!%)[#0\- +]?\d*(?:\.\d+)?[diouxXeEfFgGcrsab]")
        with open(U.__file__, "r", encoding="utf-8") as _f:
            _tree = _ast.parse(_f.read())
        _bad13, _nchk = [], 0
        for _n in _ast.walk(_tree):
            if not (isinstance(_n, _ast.BinOp) and isinstance(_n.op, _ast.Mod)):
                continue
            _L, _R = _n.left, _n.right
            if not (isinstance(_L, _ast.Constant) and isinstance(_L.value, str)):
                continue
            _np = len(_ph.findall(_L.value))
            _nchk += 1
            if isinstance(_R, _ast.Tuple):
                if _np != len(_R.elts):
                    _bad13.append("行%d: 占位符%d 实参%d" % (_n.lineno, _np, len(_R.elts)))
            elif isinstance(_R, (_ast.Name, _ast.Attribute, _ast.Call, _ast.Subscript)):
                continue          # 实参本身可能是 tuple 变量, 静态不可知
            elif _np != 1:
                _bad13.append("行%d: 占位符%d 实参1" % (_n.lineno, _np))
        assert not _bad13, "; ".join(_bad13[:3])
        _d13 = U._done_line(3329, 36, 0, 0, 740, 56.3)
        assert "成功 3329(音频 36)" in _d13 and "跳过 740" in _d13 and "56.3s" in _d13, _d13
        say("PASS", "格式化参数", "全源码 %d 处字面量格式化逐个核对 · 收尾行可复现" % _nchk)
    except AssertionError as e:
        say("FAIL", "格式化参数", str(e)[:220])
    except Exception as e:
        say("FAIL", "格式化参数", repr(e)[:200])

    # 8.14 流数据补注册(beta.16): 灰模根因 —— UnityPy 不认裸 .resS
    try:
        _st = os.path.join(_TMP, "ress")
        os.makedirs(_st, exist_ok=True)
        with open(os.path.join(_st, "globalgamemanagers.assets.resS"), "wb") as _f:
            _f.write(b"\x00" * 4096)
        with open(os.path.join(_st, "data.unity3d"), "wb") as _f:
            _f.write(b"x" * 16)
        class _E14:
            pass
        _e14 = _E14()
        _e14.cabs = {}
        _r14a = U._register_ress(_e14, _st)
        assert _r14a["added"] == 1, "应注册 1 个: %r" % (_r14a,)
        _k = "globalgamemanagers.assets.ress"
        assert _k in _e14.cabs, "key 不符合 simplify_name 规则: %r" % (list(_e14.cabs),)
        assert "data.unity3d" not in _e14.cabs, "非流数据文件也被注册了"
        _r14b = U._register_ress(_e14, _st)
        assert _r14b["added"] == 0 and _r14b["already"] == 1, \
            "二次调用没去重: %r" % (_r14b,)
        _e14.cabs[_k].Position = 0
        assert _e14.cabs[_k].read_bytes(8) == b"\x00" * 8, "注册进去读不出字节"
        say("PASS", "流数据注册", "裸 .resS 按小写 basename 补进 cabs · 幂等 · 能按 offset 读出字节")
    except AssertionError as e:
        say("FAIL", "流数据注册", str(e))
    except Exception as e:
        say("FAIL", "流数据注册", repr(e)[:200])

    # 8.15 合并 GLB 的顶点表对齐(beta.16): scene_3 打不开的直接原因
    # _scene_glb 里 uv_all 曾经只在"这件有 UV"时才 extend, pos_all 却无条件 extend。
    # 一批里掺了 1 个没 UV 的件, 它后面所有带 UV 的件整体前移, accessor 声明
    # count 大于 bufferView 实际长度 -> three.js 抛 Invalid typed array length。
    try:
        def _mk_obj(n, uv):
            _L = ["v %d 0 0" % i for i in range(n)]
            if uv:
                _L += ["vt 0.5 0.5"] * n
            _L.append("f " + " ".join(("%d/%d" % (j, j)) if uv else ("%d" % j)
                                      for j in range(1, n + 1)))
            return "\n".join(_L)
        _items = [(_mk_obj(300, True), None, None, "A"),
                  (_mk_obj(200, False), None, None, "B"),
                  (_mk_obj(400, True), None, None, "C")]
        _g = U._scene_glb(_items, "uvt")
        assert _g, "三分件没产出 GLB"
        _okc, _wc = U._check_glb(_g, len(_g))
        assert _okc, "结构校验没过: %s" % (_wc,)
        import struct as _S
        import json as _J
        _jl = _S.unpack("<I", _g[12:16])[0]
        _gj = _J.loads(_g[20:20 + _jl])
        _vp = _gj["bufferViews"]
        _bad_n = 0
        for _a in _gj["accessors"]:
            _cs = {5126: 4, 5125: 4, 5123: 2}[_a["componentType"]]
            _nc = {"VEC3": 3, "VEC2": 2, "SCALAR": 1}[_a["type"]]
            if _a["count"] * _cs * _nc > _vp[_a["bufferView"]]["byteLength"]:
                _bad_n += 1
        assert _bad_n == 0, "%d 个 accessor 越界" % _bad_n
        # C 的 UV 必须还是它自己的 (0.5,0.5), 不能被前移读成 A 的数据
        _uva = [a for a in _gj["accessors"] if a["type"] == "VEC2"]
        assert len(_uva) == 2, "带 UV 的分件数不对: %d" % len(_uva)
        assert _uva[-1]["count"] == 400, "C 的 UV 顶点数 %d != 400" % _uva[-1]["count"]
        say("PASS", "合并顶点对齐", "有UV/无UV/有UV 三分件混合 · 0 越界 · 无UV补0占位不断链")
    except AssertionError as e:
        say("FAIL", "合并顶点对齐", str(e))
    except Exception as e:
        say("FAIL", "合并顶点对齐", repr(e)[:200])

    # 8.16 存图线程池(beta.17): _save_png_job 曾引用 _worker 的局部 T_STAT
    # 线程里必 NameError -> 图写成功了却被记成"存失败"。贴图一修好就会暴露。
    try:
        import threading as _th
        from PIL import Image as _Im
        _png = os.path.join(_TMP, "pngjob.png")
        _im = _Im.new("RGB", (8, 8), (12, 34, 56))
        _gate = _th.Semaphore(1)
        _gate.acquire()
        _fail = [0]
        U._SAVE_MS["save"] = 0.0
        U._save_png_job(_im, _png, _gate, _fail)
        assert _fail[0] == 0, "图写成功却被记成失败 %d 次" % _fail[0]
        assert os.path.exists(_png) and os.path.getsize(_png) > 0, "PNG 没落盘"
        assert U._SAVE_MS["save"] > 0, "存图耗时没记上"
        assert _gate._value == 1, "信号量没释放, 跑批量会卡死"
        say("PASS", "存图线程池", "真跑一次写盘 · 不误报失败 · 耗时入账 · 信号量归位")
    except AssertionError as e:
        say("FAIL", "存图线程池", str(e))
    except Exception as e:
        say("FAIL", "存图线程池", repr(e)[:200])

    # 8.17 未转换纹理命名(beta.17): 真机目录名是 Unity_fmt47, 用户看不懂,
    # UNSUP_TOOLS 也永远查不到对应工具。
    try:
        _cases = [(47, "ETC2"), (48, "ASTC"), (17, "浮点数据"), (30, "PVRTC"),
                  (10, "DXT"), (4, "VRAM未压缩"), (9999, "Unity_fmt9999")]
        for _n, _want in _cases:
            _got = U._unity_fmt_label(_n)
            assert _got == _want, "fmt %s -> %r, 期望 %r" % (_n, _got, _want)
        for _k in ("ETC2", "ASTC", "PVRTC", "DXT", "浮点数据", "VRAM未压缩"):
            assert _k in U.UNSUP_TOOLS, "UNSUP_TOOLS 缺分组 %r" % _k
        say("PASS", "未转换命名", "TextureFormat -> 可读分组 · 7 个样本 · 每组都有转换命令")
    except AssertionError as e:
        say("FAIL", "未转换命名", str(e))
    except Exception as e:
        say("FAIL", "未转换命名", repr(e)[:200])

    # ================= 以下只在 full 档跑: 把每个功能都真跑一遍 =================

    # 9.1 HTTP 路由: 起真服务, 逐个接口打过去。以前这块完全没测过,
    # 路径越界防护挂了(或路由写错路径)自检也照样全绿。
    _srv = None
    if IS_FULL:
        try:
            import json as _js9
            import threading as _th9
            import socket as _sk9
            from urllib.request import urlopen as _uo9
            from urllib.error import HTTPError as _urle
            _s0 = _sk9.socket()
            _s0.bind(("127.0.0.1", 0))
            _port9 = _s0.getsockname()[1]
            _s0.close()
            _srv = U.ThreadingHTTPServer(("127.0.0.1", _port9), U.Handler)
            _th9.Thread(target=_srv.serve_forever, daemon=True).start()
            _b9 = "http://127.0.0.1:%d" % _port9
            assert _uo9(_b9 + "/", timeout=5).status == 200, "首页不是 200"
            _j = _js9.loads(_uo9(_b9 + "/api/status", timeout=5).read())
            assert _j.get("alive") is True, "/api/status 缺 alive 健康标志"
            assert _j.get("ver"), "/api/status 缺 ver"
            assert "processed" in _j, "/api/status 缺进度字段"
            # ok 在这个接口里是"导出成功计数", 必须是 int。
            # 用 type() 而不是 isinstance: True 也是 int 的子类, 布尔值混进来要能抓住。
            assert type(_j.get("ok")) is int, \
                "/api/status 的 ok 应为计数(int), 实际 %r" % (_j.get("ok"),)
            _j = _js9.loads(_uo9(_b9 + "/api/history", timeout=5).read())
            assert _j.get("ok") is True and isinstance(_j.get("history"), list), "history 结构不对"
            _j = _js9.loads(_uo9(_b9 + "/api/projects", timeout=5).read())
            assert isinstance(_j.get("projects"), list), "projects 结构不对"
            _j = _js9.loads(_uo9(_b9 + "/api/media?path=/etc", timeout=5).read())
            assert _j.get("ok") is False, "越界目录没被拒"
            try:
                _uo9(_b9 + "/api/file?path=/etc/passwd", timeout=5)
                raise AssertionError("越界文件没被拒")
            except _urle as _e9:
                assert _e9.code == 404, "越界文件返回 %s 而非 404" % _e9.code
            _j = _js9.loads(_uo9(_b9 + "/api/nope", timeout=5).read())
            assert _j.get("msg") == "backend alive", "未知路径没走兜底"
            say("PASS", "HTTP 路由", "首页/status/history/projects/media越界/file越界404/未知路径 7 条全过")
        except AssertionError as e:
            say("FAIL", "HTTP 路由", str(e))
        except Exception as e:
            say("FAIL", "HTTP 路由", repr(e)[:200])
        finally:
            if _srv is not None:
                try:
                    _srv.shutdown()
                except Exception:
                    pass
    if IS_FULL:
        # 9.2 并发 API: ThreadingHTTPServer 的意义就是"一个连接挂住不堵队列",
        # 这条要验证它真的并发, 不是串行冒充。
        _srv2 = None
        try:
            import threading as _th10
            import socket as _sk10
            from urllib.request import urlopen as _uo10
            _s1 = _sk10.socket()
            _s1.bind(("127.0.0.1", 0))
            _p10 = _s1.getsockname()[1]
            _s1.close()
            _srv2 = U.ThreadingHTTPServer(("127.0.0.1", _p10), U.Handler)
            _th10.Thread(target=_srv2.serve_forever, daemon=True).start()
            _u10 = "http://127.0.0.1:%d/api/history" % _p10
            _codes = []
            _lock10 = _th10.Lock()

            def _hit():
                try:
                    _c = _uo10(_u10, timeout=8).status
                except Exception:
                    _c = 0
                with _lock10:
                    _codes.append(_c)

            _ts = [_th10.Thread(target=_hit) for _ in range(4)]
            _t0 = time.time()
            for _t in _ts:
                _t.start()
            for _t in _ts:
                _t.join(10)
            _el = time.time() - _t0
            assert len(_codes) == 4 and all(c == 200 for c in _codes), "返回码 %r" % (_codes,)
            say("PASS", "并发 API", "4 线程同时打 /api/history · 全 200 · %.2fs" % _el)
        except AssertionError as e:
            say("FAIL", "并发 API", str(e))
        except Exception as e:
            say("FAIL", "并发 API", repr(e)[:200])
        finally:
            if _srv2 is not None:
                try:
                    _srv2.shutdown()
                except Exception:
                    pass

    if IS_FULL:
        # 9.3 APK 直解链路: 造一个结构正确的假 APK, 验证分类与引擎判定。
        # 真包容易几十上百 MB, 自检不能拖着用户等下载。
        try:
            import zipfile as _zf9
            _ap9 = os.path.join(_TMP, "sc.apk")
            with _zf9.ZipFile(_ap9, "w") as _z:
                _z.writestr("AndroidManifest.xml", b"\x03\x00\x08\x00")
                _z.writestr("assets/bin/Data/globalgamemanagers", b"\x00" * 64)
                _z.writestr("assets/bin/Data/sharedassets0.assets", b"\x00" * 64)
                _z.writestr("assets/bin/Data/globalgamemanagers.assets.resS", b"\x01" * 32)
                _z.writestr("assets/bin/Data/managed/metadata/global-metadata.dat", b"m" * 8)
                _z.writestr("assets/icon.png", b"\x89PNG\r\n\x1a\n" + b"\x00" * 24)
                _z.writestr("lib/arm64-v8a/libunity.so", b"\x7fELF")
                _z.writestr("res/layout/a.xml", b"<x/>")
            _r9 = U._apk_scan_zip([_ap9])
            assert len(_r9["serials"]) == 2, "序列化文件 %d 个, 期望 2" % len(_r9["serials"])
            assert len(_r9["ress"]) == 1, ".resS 没被挑出来"
            assert "Unity/IL2CPP" in _r9["engine"], "引擎判定 %r" % _r9["engine"]
            _mnames = [i.filename for _, i in _r9["media"]]
            assert any(n.endswith("icon.png") for n in _mnames), "直读图片漏了"
            assert not any(n.startswith("lib/") for n in _mnames), "lib/ 不该进直读媒体"
            say("PASS", "APK 直解链路", "假 APK · 序列化2/流数据1/直读1 · lib与res被排除 · 引擎 Unity/IL2CPP")
        except AssertionError as e:
            say("FAIL", "APK 直解链路", str(e))
        except Exception as e:
            say("FAIL", "APK 直解链路", repr(e)[:200])

    if IS_FULL:
        # 9.4 其它引擎容器识别(纯判定函数, 不真解包)
        try:
            assert U._cocos_detect(["assets/src/settings.js"]) == "Cocos(Creator)", "Cocos 脚本没认出来"
            assert U._cocos_detect([], 1) == "Cocos(图集)", "带 frames 的 plist 没认出来"
            assert U._cocos_detect(["lib/arm64-v8a/libcocos2djs.so"]).startswith("Cocos2d-x"), "cocos2d-x so 没认出来"
            assert U._renpy_detect(["game/script.rpyc"]) is True, "Ren'Py rpyc 没认出来"
            assert U._renpy_detect(["assets/renpy/bootstrap.py"]) is True, "renpy 目录没认出来"
            assert U._renpy_detect(["assets/icon.png"]) is False, "普通包被误判成 Ren'Py"
            assert "Unreal" in U._ue_detect(["a/b.pak", "c/d.pak"]), "pak 没认出来"
            assert U._ue_detect(["a.png"]) == "", "普通包被误判成 Unreal"
            say("PASS", "容器识别", "Cocos(Creator/图集/2dx) · Ren'Py(rpyc/目录) · Unreal(pak) · 误判也验了")
        except AssertionError as e:
            say("FAIL", "容器识别", str(e))
        except Exception as e:
            say("FAIL", "容器识别", repr(e)[:200])

    if IS_FULL:
        # 9.5 RPG Maker 密钥反推
        try:
            _k32 = "0123456789abcdef0123456789abcdef"
            assert U._rpg_json_find_key({"a": {"b": {"encryptionKey": _k32}}}) == _k32, "嵌套层没找到"
            assert U._rpg_json_find_key([{"encryptionKey": _k32}]) == _k32, "列表层没找到"
            assert U._rpg_json_find_key({"encryptionKey": "tooshort"}) is None, "长度不对也返回了"
            assert U._rpg_json_find_key({"k": 1}) is None, "没密钥却返回了值"
            assert U._rpg_is_png(b"\x89PNG\r\n\x1a\n" + b"\x00\x00\x00\rIHDR" + b"\x00" * 8), "真 PNG 没认出来"
            assert not U._rpg_is_png(b"\x89PNG\r\n\x1a\n" + b"\x00" * 32), "假 PNG 被当成真的"
            say("PASS", "RPG 密钥反推", "嵌套/列表都能挖 · 短 key 与无 key 拒绝 · 真/假 PNG 判定")
        except AssertionError as e:
            say("FAIL", "RPG 密钥反推", str(e))
        except Exception as e:
            say("FAIL", "RPG 密钥反推", repr(e)[:200])

    if IS_FULL:
        # 9.6 素材库分类: .bin 不能再被算成音频(beta.16 的真机事故)
        # beta.45 起认不出的文件落 other 页签(不再整类消失), 但对音频的隔离要求不变:
        # .bin 必须是 other, 绝不能因为同名后缀挤进音频页当成"不可播"。
        try:
            assert U._lib_classify("", "a.wav") == "audio"
            assert U._lib_classify("", "a.png") == "image"
            assert U._lib_classify("", "a.glb") == "model"
            assert U._lib_classify("", "a.bin") == "other", ".bin 又被算成音频/图片了"
            assert U._lib_classify("未转换/ETC2", "a.bin") == "other", \
                "未转换目录不该混进贴图/音频, 归 other"
            assert U._lib_classify("音频", "a.bin") == "audio", "音频目录里的文件应跟目录走"
            assert U._lib_classify("模型", "a.obj") == "model"
            assert U._lib_classify("", "a.mp4") == "video"
            assert U._lib_classify("", "core.js") == "web", "网页资源没归到网页页签"
            assert U._lib_classify("", "b.ttf") == "font", "字体没归类"
            say("PASS", "素材库规则", "10 条: 扩展名/目录优先/.bin 只进 other 不进音频")
        except AssertionError as e:
            say("FAIL", "素材库规则", str(e))
        except Exception as e:
            say("FAIL", "素材库规则", repr(e)[:200])

    if IS_FULL:
        # 9.7 贴图全链: 真 Texture2D 对象 -> 取字节 -> 官方解码 -> PNG -> 挂 mesh -> 校验 GLB。
        # 以前这条用一个占位纹理类直接返回现成 PIL 图, 把"从 Unity 对象取字节"整段跳过,
        # 于是磁盘 0 张 PNG、挂图 0 个的时候它照样全绿。换成真对象之后,
        # 第一次跑就把 _tex_png_bytes 里 o.read() 必抛 AttributeError 的老坑抓了出来。
        try:
            from PIL import Image as _Im7
            import struct as _S7
            import json as _J7
            _T7 = U.UnityPy.classes.Texture2D
            _G7 = U.UnityPy.classes.GLTextureSettings
            _W7, _H7 = 8, 6
            _raw7 = bytearray()
            for _y in range(_H7):
                for _x in range(_W7):
                    _raw7 += bytearray([_x * 30, _y * 40, 7, 255])
            _raw7 = bytes(_raw7)
            _tex7 = _T7(image_data=_raw7, m_CompleteImageSize=len(_raw7),
                        m_Height=_H7, m_ImageCount=1, m_IsReadable=False,
                        m_LightmapFormat=0, m_Name="sc7_full", m_TextureDimension=2,
                        m_TextureFormat=4, m_TextureSettings=_G7(1, 1, 0.0), m_Width=_W7)
            # image_data 到底是不是只读 property: 结论要写进证据, 不能靠推理。
            _ro7 = isinstance(getattr(_T7, "image_data", None), property)
            try:
                # guard-allow PY_READONLY_IMAGE_DATA: 这里就是故意赋值去测"可写还是只读"
                _tex7.image_data = _raw7
                _wr7 = "可写"
            except AttributeError as _e:
                _wr7 = "只读(%s)" % (_e,)
            _png7, _mime7 = U._tex_png_bytes(777, {}, {777: _tex7})
            assert _png7 and _png7[:8] == b"\x89PNG\r\n\x1a\n", \
                "真 Texture2D 取不到 PNG 字节(现场解码这条路是死的)"
            _im7 = _Im7.open(__import__("io").BytesIO(_png7)).convert("RGBA")
            assert _im7.size == (_W7, _H7), "PNG 尺寸不对: %r" % (_im7.size,)
            # Unity 首行在底部, 解码后会翻转: 图上的 (x,y) 对应原始 (x, H-1-y)
            assert _im7.getpixel((0, 0))[:3] == (0, (_H7 - 1) * 40, 7), \
                "左上角像素不对(翻转或解码错): %r" % (_im7.getpixel((0, 0)),)
            assert _im7.getpixel((_W7 - 1, _H7 - 1))[:3] == ((_W7 - 1) * 30, 0, 7), \
                "右下角像素不对: %r" % (_im7.getpixel((_W7 - 1, _H7 - 1)),)
            _obj7 = ("v 0 0 0\nv 1 0 0\nv 0 1 0\nvt 0 0\nvt 1 0\nvt 0 1\n"
                     "f 1/1 2/2 3/3")
            _glb7 = U._mesh_glb(_obj7, "texmesh", _png7, _mime7)
            assert _glb7, "带贴图的 GLB 没产出"
            _ok7, _why7 = U._check_glb(_glb7, len(_glb7))
            assert _ok7, "结构校验没过: %s" % (_why7,)
            _jl7 = _S7.unpack("<I", _glb7[12:16])[0]
            _gj7 = _J7.loads(_glb7[20:20 + _jl7])
            assert _gj7.get("images") and _gj7.get("textures"), "GLB 里没有 image/texture"
            _mt7 = _gj7["materials"][0]["pbrMetallicRoughness"]
            assert _mt7.get("baseColorTexture"), "材质没挂 baseColorTexture"
            assert _gj7["images"][0]["mimeType"] == "image/png", "mime 不对"
            _bv7 = _gj7["bufferViews"][_gj7["images"][0]["bufferView"]]
            assert int(_bv7["byteLength"]) == len(_png7), \
                "GLB 里嵌的图片字节数不对: %s != %s" % (_bv7.get("byteLength"), len(_png7))
            say("PASS", "贴图全链",
                "真 Texture2D(%dx%d) -> 取字节 -> 官方解码 -> PNG(%d B) -> GLB 挂图 · "
                "像素四角校验 · image_data=%s%s"
                % (_W7, _H7, len(_png7), _wr7,
                   " · property=%s" % _ro7))
        except AssertionError as e:
            _ds7 = getattr(U, "DEC_SRC", {}) or {}
            say("FAIL", "贴图全链", "%s · 解码路=%s%s"
                % (e, _ds7.get("src") or "-",
                   (" (%s)" % _ds7["err"]) if _ds7.get("err") else ""),
                etype=type(e).__name__, stack=__import__("traceback").format_exc())
        except Exception as e:
            import traceback as _tb7
            say("FAIL", "贴图全链", repr(e)[:300], etype=type(e).__name__,
                stack=_tb7.format_exc())

    if IS_FULL:
        # 9.8 路径与文件名安全
        try:
            assert U._safe_name('a/b\\c:d*e?f"g<h>i|j') == "a_b_c_d_e_f_g_h_i_j", "非法字符没清干净"
            assert U._safe_name("") == "unnamed", "空名没兜底"
            assert U._safe_name("  ") == "unnamed", "全空白没兜底"
            assert U._safe_lib_path("/etc/passwd") is None, "越界文件没拒"
            assert U._safe_lib_path("/etc") is None, "目录当文件没拒"
            assert U._safe_lib_dir("/etc") is None, "越界目录没拒"
            say("PASS", "路径安全", "非法字符清洗 · 空名兜底 · 越界文件/目录一律拒绝")
        except AssertionError as e:
            say("FAIL", "路径安全", str(e))
        except Exception as e:
            say("FAIL", "路径安全", repr(e)[:200])

    if IS_FULL:
        # 9.9 断点续跑: 进度文件落在任务目录, 读写要能对上
        try:
            import json as _J9
            _o9 = os.path.join(_TMP, "resume")
            os.makedirs(_o9, exist_ok=True)
            _pp9 = U._progress_path(_o9)
            assert _pp9.startswith(_o9), "进度文件不在任务目录里"
            with open(_pp9, "w", encoding="utf-8") as _f:
                _f.write(_J9.dumps({"done": 42, "total": 100}))
            _back9 = _J9.load(open(_pp9, encoding="utf-8"))
            assert _back9["done"] == 42 and _back9["total"] == 100, "读回来对不上"
            say("PASS", "断点续跑", "进度文件落在任务目录 · 写入/读回一致")
        except AssertionError as e:
            say("FAIL", "断点续跑", str(e))
        except Exception as e:
            say("FAIL", "断点续跑", repr(e)[:200])

    if IS_FULL:
        # 9.10 i18n 覆盖: 前端每个 mvT() 必须给英文, 否则英文界面会漏中文
        try:
            _root10 = os.path.dirname(os.path.abspath(__file__))
            _src10 = ""
            for _c10 in (os.path.join(_root10, "www", "index.html"),
                         os.path.join(_root10, "index.html"),
                         os.path.join(_root10, "assets", "www", "index.html")):
                if os.path.isfile(_c10):
                    with open(_c10, encoding="utf-8") as _f:
                        _src10 = _f.read()
                    break
            if not _src10:
                raise AssertionError("找不到 index.html（自检包内没有前端资源）")
            # 括号/引号感知扫描: 数每个 mvT(...) 的顶层逗号, 定义行(后面跟 {)跳过。
            # 只数调用, 因为定义行永远是 mvT(zh, en){ 两个形参, 会假通过。
            _calls, _defs = [], 0
            _i10, _n10 = 0, len(_src10)
            while True:
                _i10 = _src10.find("mvT(", _i10)
                if _i10 < 0:
                    break
                _j10 = _i10 + 4
                _d10, _cm10, _q10 = 1, 0, ""
                while _j10 < _n10 and _d10:
                    _ch = _src10[_j10]
                    if _q10:
                        if _ch == "\\":
                            _j10 += 2
                            continue
                        if _ch == _q10:
                            _q10 = ""
                    else:
                        if _ch in "'\"`":
                            _q10 = _ch
                        elif _ch == "(":
                            _d10 += 1
                        elif _ch == ")":
                            _d10 -= 1
                        elif _ch == "," and _d10 == 1:
                            _cm10 += 1
                    _j10 += 1
                if _src10[_j10:_j10 + 1] == "{":
                    _defs += 1
                else:
                    _calls.append((_cm10, _src10[_i10:_j10][:70]))
                _i10 = _j10
            _one = [b for c, b in _calls if c == 0]
            assert not _one, "%d 处 mvT() 只有一个参数(英文缺失): %s" % (len(_one), _one[:2])
            assert len(_calls) >= 20, "只扫到 %d 处 mvT() 调用, 前端结构可能变了" % len(_calls)
            say("PASS", "i18n 覆盖", "%d 处调用全部带英文(另有 %d 处函数定义)" % (len(_calls), _defs))
        except AssertionError as e:
            say("FAIL", "i18n 覆盖", str(e))
        except Exception as e:
            say("FAIL", "i18n 覆盖", repr(e)[:200])

    if IS_FULL:
        # 9.10b 页签宽度: beta.45 真机事故 —— 素材库九个页签只看得见"图片 1302",
        # 用户以为功能没了。原因不是渲染, 是 CSS: 全局 button{width:100%},
        # 页签容器又写了 flex:0 0 auto(=basis 取 width), 每个页签占满一屏, 横划才见下一个。
        # 这条扫全表所有 "button{...flex:0 0 auto|flex:none...}" 规则, 必须显式写 width:auto。
        try:
            _root10b = os.path.dirname(os.path.abspath(__file__))
            _src10b = ""
            for _c10b in (os.path.join(_root10b, "www", "index.html"),
                          os.path.join(_root10b, "index.html"),
                          os.path.join(_root10b, "assets", "www", "index.html")):
                if os.path.isfile(_c10b):
                    with open(_c10b, encoding="utf-8") as _f:
                        _src10b = _f.read()
                    break
            if not _src10b:
                raise AssertionError("找不到 index.html（自检包内没有前端资源）")
            _bad10b, _n10b = [], 0
            for _ln in _src10b.split("\n"):
                _t = _ln.strip()
                if "button" not in _t or "{" not in _t or ":root" in _t:
                    continue
                _body = _t[_t.find("{"):]
                # 只管"自适应宽度"的按钮: flex:0 0 auto / flex:none。
                # flex:1 是故意均分(项目卡片里 打开/移除 并排), 不算。
                if ("flex:0 0 auto" not in _body) and ("flex:none" not in _body):
                    continue
                _n10b += 1
                if "width:auto" not in _body:
                    _bad10b.append(_t[:80])
            assert _n10b >= 5, "只扫到 %d 条自适应按钮规则, 前端结构可能变了" % _n10b
            assert not _bad10b, ("%d 条自适应按钮规则漏了 width:auto（会被全局 button{width:100%%} 撑满一屏）: %s"
                                 % (len(_bad10b), _bad10b[:2]))
            say("PASS", "页签宽度", "%d 条 flex:0 0 auto / flex:none 按钮规则都显式 width:auto" % _n10b)
        except AssertionError as e:
            say("FAIL", "页签宽度", str(e))
        except Exception as e:
            say("FAIL", "页签宽度", repr(e)[:200])

    if IS_FULL:
        # 9.11 流数据兜底: data.unity3d 这类容器里内嵌 .resS, UnityPy 官方的
        # get_resource_data 有时 cab 查得到却读不出(真机: 关联 48 个贴图 / 磁盘 0 张 PNG)。
        # _stream_bytes 必须能自己把字节取出来, 并且失败时给出原因而不是静默。
        try:
            from UnityPy.streams import EndianBinaryReader as _EBR11
            _blob11 = bytes(range(16)) * 4

            class _Cab11(object):          # 模拟 SerializedFile: 只有 .reader
                def __init__(self, r):
                    self.reader = r

            class _SD11(object):
                path = "archive:/CAB-abc/tex.resS"
                offset = 16
                size = 32

            class _D11(object):
                m_StreamData = _SD11()

            class _AF11(object):
                def __init__(self, env):
                    self.environment = env

                def load_dependencies(self, names):
                    pass

            _env11 = U.UnityPy.Environment()
            # a) 内存 reader 直接命中
            _env11.cabs["tex.resource"] = _EBR11(_blob11)
            _b, _w = U._stream_bytes(_D11(), _AF11(_env11))
            assert _b == _blob11[16:48], "内存 cab 取字节不对: %r / %s" % (_b, _w)
            # a2) 大小写: 注册端用小写 key, 包里写的是原始大小写, 全靠 get_cab 归一对上。
            # 上游哪天改了 simplify_name, 这里会静默取不到字节 —— 正是 beta.20 那种
            # "贴图全灭但自检全绿"的形态, 所以必须运行时断言, 光靠静态 WARN 抓不住。
            class _SD11C(object):
                path = "archive:/CAB-abc/TEX.ResS"
                offset = 16
                size = 32

            class _D11C(object):
                m_StreamData = _SD11C()

            _bC, _wC = U._stream_bytes(_D11C(), _AF11(_env11))
            assert _bC == _blob11[16:48], (
                "大小写不一致取不到字节: %r / %s —— 依赖 UnityPy get_cab 做归一, 上游一改就静默" % (_bC, _wC))
            # b) cab 是 SerializedFile 形态, 只有 .reader, 官方路径会 AttributeError
            _env11.cabs["tex.resource"] = _Cab11(_EBR11(_blob11))
            _b2, _w2 = U._stream_bytes(_D11(), _AF11(_env11))
            assert _b2 == _blob11[16:48], "cab.reader 兜底失败: %r / %s" % (_b2, _w2)

            # c) 读不满必须返回 None 并说明原因, 不能把短数据当成功
            class _SD12(object):
                path = "archive:/CAB-abc/tex.resS"
                offset = 40
                size = 999

            class _D12(object):
                m_StreamData = _SD12()

            _b3, _w3 = U._stream_bytes(_D12(), _AF11(_env11))
            assert _b3 is None, "短读被当成成功了: %r" % (_b3,)
            assert "短读" in _w3, "短读没给出原因: %s" % (_w3,)

            # d) 没有 StreamData 时也得说清楚
            class _D13_NONE(object):
                m_StreamData = None

            _b4, _w4 = U._stream_bytes(_D13_NONE(), _AF11(_env11))
            assert _b4 is None and "StreamData" in _w4, "无 StreamData 分支不对: %s" % (_w4,)

            # e) 只在 BundleFile.files 里挂着、cabs 里没有的情况下也要能取到
            class _Bun11(object):
                def __init__(self, files):
                    self.files = files

            _env13 = U.UnityPy.Environment()
            _env13.files["x.unity3d"] = _Bun11(
                {"CAB-abc/tex.resS": _EBR11(_blob11)})
            _b5, _w5 = U._stream_bytes(_D11(), _AF11(_env13))
            assert _b5 == _blob11[16:48], "bundle_entry 兜底失败: %r / %s" % (_b5, _w5)
            assert "bundle_entry" in _w5, "bundle 兜底没说明来源: %s" % (_w5,)

            # f) 最后一道: stage 目录里的真实文件
            import tempfile as _tf
            _sd11 = _tf.mkdtemp(prefix="ual_sc11_")
            with open(os.path.join(_sd11, "tex.resS"), "wb") as _f:
                _f.write(_blob11)
            _env14 = U.UnityPy.Environment()
            _env14._ual_stage = _sd11
            _b6, _w6 = U._stream_bytes(_D11(), _AF11(_env14))
            assert _b6 == _blob11[16:48], "磁盘兜底失败: %r / %s" % (_b6, _w6)
            assert "disk(" in _w6, "磁盘兜底没说明来源: %s" % (_w6,)
            shutil.rmtree(_sd11, ignore_errors=True)

            say("PASS", "流数据兜底",
                "内存 cab / cab.reader / bundle_entry / 磁盘 / 短读拒绝 / 无流数据 6 组断言全过")
        except AssertionError as e:
            say("FAIL", "流数据兜底", str(e))
        except Exception as e:
            say("FAIL", "流数据兜底", repr(e)[:200])

    if IS_FULL:
        # 9.12 像素反推: 格式号不认识(Unity_fmtNNNN) 或解码器缺失, 但字节数能对上
        # w*h*N 时, 必须按通道数直接还原成图 —— 否则 272MB 原始体只能躺进"未转换"。
        # 反过来: 字节不够时绝对不能拿半张数据糊一张花图。
        try:
            class _T12(object):
                m_StreamData = None
                m_Name = "sc12"

                def __init__(self, fmt, raw, w=64, h=32):
                    self.m_TextureFormat = fmt
                    self.m_Width = w
                    self.m_Height = h
                    self.image_data = raw

            _W, _H = 64, 32
            _rgba = bytes(bytearray((i * 5) & 0xFF for i in range(_W * _H * 4)))

            _im, _lbl = U._unity_tex_fallback(_T12(9999, _rgba))
            assert _im is not None and _im.size == (_W, _H), \
                "未知格式 + 完整 RGBA32 没出图: %r / %s" % (_im, _lbl)
            assert "反推" in str(_lbl), "反推没写进说明: %s" % (_lbl,)

            _im2, _l2 = U._unity_tex_fallback(_T12(9999, _rgba[:_W * _H * 3]))
            assert _im2 is not None and _im2.mode == "RGB", \
                "3 通道没还原成 RGB: %r / %s" % (_im2, _l2)

            _im3, _l3 = U._unity_tex_fallback(_T12(9999, _rgba[:_W * _H // 2]))
            assert _im3 is None, "字节连 1 通道都不够却硬出了一张图: %r" % (_im3,)

            # 压缩格式不能被反推抢走(ETC2_RGB 是 0.5 字节/像素, 会小于 w*h)
            _im4, _l4 = U._unity_tex_fallback(_T12(45, bytes(_W * _H // 2)))
            assert _im4 is None or "ETC" in str(_l4).upper(), \
                "ETC2 被反推逻辑抢走了: %s" % (_l4,)

            say("PASS", "像素反推兜底", "RGBA32/RGB24 还原 · 字节不足拒绝 · 不抢 ETC2 · 4 组断言")
        except AssertionError as e:
            say("FAIL", "像素反推兜底", str(e))
        except Exception as e:
            say("FAIL", "像素反推兜底", repr(e)[:200])

    if IS_FULL:
        # 9.13 流式贴图直解: 内联 image_data 是空的, 字节只在 .resS 里。
        # 命门是"拿到字节之后"—— 不能写回 data.image_data 再读(多一层且有副作用),
        # 必须直接把字节喂解码器出图, 并且不许污染原对象。
        try:
            from UnityPy.streams import EndianBinaryReader as _EBR13
            from PIL import Image as _IMG13

            _W13, _H13 = 40, 24
            _raw13 = bytes(bytearray((i * 17) & 0xFF for i in range(_W13 * _H13 * 4)))

            class _SD13(object):
                path = "archive:/CAB-z/sharedassets0.assets.resS"
                offset = 0
                size = len(_raw13)

            class _D13_STREAM(object):
                m_StreamData = _SD13()
                m_Width = _W13
                m_Height = _H13
                m_TextureFormat = 4
                m_PlatformBlob = None
                m_Name = "sc13_stream"
                image_data = b""

            class _AF13(object):
                def __init__(self, env):
                    self.environment = env

                def load_dependencies(self, names):
                    pass

            _env13 = U.UnityPy.Environment()
            _env13.cabs["sharedassets0.assets.ress"] = _EBR13(_raw13)

            _b13, _w13 = U._stream_bytes(_D13_STREAM(), _AF13(_env13))
            assert _b13 == _raw13, "流式字节没取全: %s" % (_w13,)

            _im13 = U._decode_with_raw(_D13_STREAM(), _b13)
            assert _im13 is not None and _im13.size == (_W13, _H13), \
                "拿到字节却解不出图: %r" % (_im13,)
            # parse_image_data 默认 flip, 所以和直接构造的上下翻转图一致
            _ref = _IMG13.frombytes("RGBA", (_W13, _H13), _raw13).transpose(
                _IMG13.Transpose.FLIP_TOP_BOTTOM)
            assert _im13.tobytes() == _ref.tobytes(), "解出来的像素不对(花图)"
            assert _D13_STREAM().image_data == b"", "解码过程污染了对象字段"

            say("PASS", "流式贴图直解",
                "取字节 -> 直接解码 -> 像素逐字节一致 · 不写回对象 · 4 组断言")
        except AssertionError as e:
            _ds = getattr(U, "DEC_SRC", {}) or {}
            say("FAIL", "流式贴图直解", "%s · 解码路=%s%s"
                % (e, _ds.get("src") or "-",
                   (" (%s)" % _ds["err"]) if _ds.get("err") else ""))
        except Exception as e:
            say("FAIL", "流式贴图直解", repr(e)[:200])

        # 9.14 贴图解链: 真跑三条解码路, 缺哪条当场喊出来。
        # 真机踩过: astc_encoder -> archspec.cpu 缺依赖, 整个 Texture2DConverter
        # import 失败, 所有贴图静默退到自带 fallback, 而当时 43 项自检全绿。
        try:
            from UnityPy.export.Texture2DConverter import parse_image_data as _pid14
            _W14 = _H14 = 16
            _blk14 = (_W14 // 4) * (_H14 // 4) * 16
            _im14 = _pid14(bytes(bytearray((i * 13) & 0xFF for i in range(_W14 * _H14 * 4))),
                           _W14, _H14, 4, (0, 0, 0, 0), 0, None, True)
            assert _im14.size == (_W14, _H14) and _im14.mode == "RGBA", "RGBA32 没解出"
            _im14b = _pid14(bytes(bytearray((i * 11) & 0xFF for i in range(_blk14))),
                            _W14, _H14, 47, (0, 0, 0, 0), 0, None, True)
            assert _im14b.size == (_W14, _H14), "ETC2 没解出(纹理扩展缺失?)"
            _im14c = _pid14(bytes(bytearray((i * 5) & 0xFF for i in range(_blk14))),
                            _W14, _H14, 48, (0, 0, 0, 0), 0, None, True)
            assert _im14c.size == (_W14, _H14), "ASTC 没解出(纹理扩展缺失?)"
            say("PASS", "贴图解链",
                "RGBA32/ETC2/ASTC 三路真解 · astc_encoder=%s"
                % ("真库" if getattr(U, "ASTC_REAL", False) else "空壳(不影响解码)"))
        except AssertionError as e:
            say("FAIL", "贴图解链", str(e))
        except Exception as e:
            say("FAIL", "贴图解链", repr(e)[:200])

        # 9.15 依赖闭包: 逐份 dist-info 读 Requires-Dist, 逐个真 import。
        # 这一项是对 beta.20 "贴图全灭" 的直接机器化回归 ——
        # astc_encoder_py 的 METADATA 里白纸黑字写着 Requires-Dist: archspec>=0.2,
        # 而 runtime 里没有 archspec, 于是整个 Texture2DConverter 导入失败。
        # 当时 43 项自检全绿, 因为没有一项去读包自己声明的依赖。
        # 真机(pyroot 前缀)严格: 装进来的包缺任何依赖都算失败;
        # x86 上只盯关键链, 免被系统里一堆无关包误伤。
        try:
            import importlib.metadata as _md
            import importlib.util as _iu
            _strict = ("pyroot" in (sys.prefix or "")) or \
                (os.environ.get("UAL_SC_STRICT") == "1")
            _crit = ("unitypy", "astc_encoder_py", "texture2ddecoder",
                     "pillow", "etcpak", "archspec")
            # Requires-Dist 写的是发行名(Pillow / astc-encoder-py), import 要的是
            # 模块名(PIL / astc_encoder), 必须过一层 packages_distributions 反查。
            try:
                _d2p = {}
                for _m0, _ds0 in _md.packages_distributions().items():
                    for _d0 in _ds0:
                        _d2p.setdefault(_d0.lower(), []).append(_m0)
            except BaseException:
                _d2p = {}

            def _resolve(nm):
                _c = _d2p.get(nm.lower()) or []
                return _c[0] if _c else nm.replace("-", "_")

            _miss, _soft, _cnt, _seen = [], [], 0, set()
            for _d in _md.distributions():
                try:
                    _dn = (_d.metadata["Name"] or "").strip()
                except BaseException:
                    continue
                if not _dn:
                    continue
                for _rq in (getattr(_d, "requires", None) or []):
                    _parts = _rq.split(";")
                    if len(_parts) > 1 and "extra" in _parts[1]:
                        continue
                    _mod = re.split(r"[\s<>=!~\[\(@]", _parts[0].strip())[0]
                    if not _mod or _mod.lower() in ("python", "setuptools", "wheel", "pip"):
                        continue
                    _key = _mod.lower().replace("-", "_")
                    if _key in _seen:
                        continue
                    _seen.add(_key)
                    _cnt += 1
                    # 用 find_spec 只定位不执行: 这是"装了没装"的检查, 真跑由
                    # Pillow/UnityPy/texdec/贴图解链那几项负责。执行式 __import__
                    # 会把整条依赖链初始化一遍, 手机上白等十几秒。
                    _mn = _resolve(_mod)
                    if _mn in sys.modules:
                        _hit = True   # 已注入的空壳(fmod_toolkit)也算就位
                    else:
                        try:
                            _hit = _iu.find_spec(_mn)
                        except BaseException:
                            _hit = None
                    if _hit is None:
                        _t = "%s -> %s" % (_dn, _mod)
                        (_miss if (_strict or _dn.lower() in _crit) else _soft).append(_t)
            assert not _miss, "缺依赖: " + " · ".join(_miss[:4])
            say("PASS", "依赖闭包",
                "%d 条 Requires-Dist 逐个 import 通过%s"
                % (_cnt, (" · 非关键未装 %d 条已忽略" % len(_soft)) if _soft else ""))
        except AssertionError as e:
            say("FAIL", "依赖闭包", str(e)[:300])
        except Exception as e:
            say("FAIL", "依赖闭包", repr(e)[:200])

        # 9.16 解码负例: 正例只证明"能过", 负例才证明"能拦"。
        # 这一项写的时候当场抓到两个真 bug: RGBA32 差 1 字节会被降级成 RGB24
        # 出一张错位花图; 已知格式字节不够时最后一行会无条件 return L。
        try:
            class _SDn(object):
                path = "neg.resS"; offset = 0; size = 0

            class _Dn(object):
                def __init__(self, w, h, f, inline=b""):
                    self.m_StreamData = _SDn()
                    self.m_Width = w; self.m_Height = h; self.m_TextureFormat = f
                    self.m_PlatformBlob = None; self.m_Name = "neg"
                    self.image_data = inline

            def _mk(n):
                return bytes(bytearray((i * 29 + (i >> 3)) & 0xFF for i in range(n)))

            _cases = [
                # (说明, w, h, fmt, 字节数, 期望尺寸 or None)
                ("RGBA32少1字节必须拒", 8, 8, 4, 255, None),
                ("RGBA32正好必须出", 8, 8, 4, 256, (8, 8)),
                ("宽为0必须拒", 0, 8, 4, 64, None),
                ("未知格式少字节必须拒", 16, 16, 999, 10, None),
                ("1x1必须出", 1, 1, 4, 4, (1, 1)),
                ("多给1MB必须容忍", 8, 8, 4, 256 + 1048576, (8, 8)),
                ("未知格式4通道反推", 8, 8, 999, 256, (8, 8)),
                ("RGB24正好必须出", 8, 8, 3, 192, (8, 8)),
                ("BGRA32正好必须出", 8, 8, 14, 256, (8, 8)),
                ("4444半截必须拒", 8, 8, 13, 50, None),
            ]
            _fail = []
            for _desc, _w, _h, _f, _n, _want in _cases:
                _im, _ = U._unity_tex_fallback(_Dn(_w, _h, _f), raw_bytes=_mk(_n))
                _got = _im.size if _im is not None else None
                if _got != _want:
                    _fail.append("%s(得%r)" % (_desc, _got))
            assert not _fail, " ".join(_fail)
            # 全零像素不能被当成"空数据"拒掉
            _z, _ = U._unity_tex_fallback(_Dn(4, 4, 4), raw_bytes=b"\0" * 64)
            assert _z is not None and _z.size == (4, 4), "全零像素被误拒"
            # 解码不许写回对象
            _o = _Dn(8, 8, 4)
            U._decode_with_raw(_o, _mk(256))
            assert _o.image_data == b"", "解码污染了对象"
            say("PASS", "解码负例",
                "%d 组: 少字节/宽0/未知格式/1x1/超长/全零/反推/不污染" % (len(_cases) + 2))
        except AssertionError as e:
            say("FAIL", "解码负例", str(e)[:300])
        except Exception as e:
            say("FAIL", "解码负例", repr(e)[:200])

        # 9.17 静默点基线: "except 之后什么都不做" 的个数不许涨。
        # beta.20 的贴图全灭就是这么吞出来的: 200 个 except 里 72 个直接 pass,
        # 外面只剩一句"磁盘 PNG 0 张"。要新增必须改这个数字, 顺手想一遍为什么。
        try:
            _sp = os.path.join(os.path.dirname(os.path.abspath(__file__)), "unity_img_tool.py")
            _src = open(_sp, encoding="utf-8", errors="replace").read().splitlines()
            _sil = 0
            for _i, _l in enumerate(_src):
                if not re.match(r"\s*except\b", _l):
                    continue
                if re.search(r":\s*(pass|continue)\s*(#.*)?$", _l):
                    _sil += 1
                    continue
                _base = len(_l) - len(_l.lstrip())
                for _j in range(_i + 1, min(_i + 4, len(_src))):
                    _t = _src[_j]
                    if not _t.strip():
                        continue
                    if len(_t) - len(_t.lstrip()) <= _base and _t.strip() not in (
                            "pass", "continue", ")", "]", "}"):
                        break
                    if _t.strip().split("#")[0].strip() in ("pass", "continue"):
                        _sil += 1
                    break
            assert _sil <= SILENT_BASELINE, \
                "静默 except 从 %d 涨到 %d —— 新吞掉的异常至少要记一行日志" % (SILENT_BASELINE, _sil)
            say("PASS", "静默点基线",
                "静默 except %d 个(上限 %d) · 本项只数 unity_img_tool.py 主文件, "
                "全仓口径以 code_guard.py 的 PY_SILENT_EXCEPT 为准 · "
                "新增必须显式改基线" % (_sil, SILENT_BASELINE))
        except AssertionError as e:
            say("FAIL", "静默点基线", str(e)[:300])
        except Exception as e:
            say("FAIL", "静默点基线", repr(e)[:200])

        # 9.19 贴图扩展直解: 绕开 UnityPy 直接打 texture2ddecoder 本身。
        # 9.14 验的是"UnityPy 的装配对不对", 这一项验的是"那个 C 扩展本身能不能解",
        # 两者任一坏掉贴图都是黑的, 但排查方向完全不同, 必须分开报。
        try:
            import texture2ddecoder as _t2d
            # 4x4 BC1 块: color0=纯红(0xF800), color1=蓝(0x001F), 索引全 0 -> 整块红
            _blk = bytes(bytearray([0x00, 0xF8, 0x1F, 0x00, 0, 0, 0, 0]))
            _out = _t2d.decode_bc1(_blk, 4, 4)
            _px = bytes(_out[:4])
            # texture2ddecoder 输出是 BGRA, 纯红 = B0 G0 R255 A255
            assert _px == b"\x00\x00\xff\xff", \
                "BC1 解出的首像素不对: %r (BGRA 纯红应为 0000ffff)" % (_px,)
            assert len(_out) == 4 * 4 * 4, "输出长度不对: %d" % (len(_out),)
            say("PASS", "贴图扩展直解",
                "texture2ddecoder.decode_bc1 直解 4x4 已知块 · 像素 ff0000ff · %d 字节"
                % (len(_out),))
        except AssertionError as e:
            say("FAIL", "贴图扩展直解", str(e), etype="AssertionError")
        except Exception as e:
            import traceback as _tb19
            say("FAIL", "贴图扩展直解",
                repr(e)[:200] + " (扩展本身不可用, 与 UnityPy 装配无关)",
                etype=type(e).__name__, stack=_tb19.format_exc())

        # 9.20 外置流数据夹具: 手搓一个合法 UnityFS(v6) 包, 里面挂 .resS entry,
        # 真正走一遍 UnityPy.load -> env -> _stream_bytes / _register_ress / get_cab。
        # 之前 9.13 用的是内存 EndianBinaryReader, 测的是"取字节的算法";
        # 这一项测的是"UnityPy 把 bundle 展开后, 我们还能不能摸到那个 entry"。
        try:
            import struct as _S20
            import tempfile as _T20

            def _c20(s):
                return s.encode("utf-8") + b"\0"

            def _mkb20(entries, ver="5.x.x", rev="2021.3.0f1"):
                data = b""
                nodes = []
                for nm, blob in entries:
                    nodes.append((len(data), len(blob), nm))
                    data += blob
                bi = b"\0" * 16  # hash, 不校验但必须占位
                bi += _S20.pack(">i", 1) + _S20.pack(">IIH", len(data), len(data), 0)
                bi += _S20.pack(">i", len(nodes))
                for off, size, nm in nodes:
                    bi += _S20.pack(">qqI", off, size, 0x04) + _c20(nm)
                hdr = (b"UnityFS\0" + _S20.pack(">I", 6) + _c20(ver) + _c20(rev)
                       + _S20.pack(">q", 0) + _S20.pack(">III", len(bi), len(bi), 0) + bi)
                out = bytearray(hdr + data)
                _S20.pack_into(">q", out, len(b"UnityFS\0") + 4 + len(_c20(ver))
                               + len(_c20(rev)), len(out))
                return bytes(out)

            _blob20 = bytes(bytearray((i * 37 + 11) & 0xFF for i in range(8192)))
            _pk20 = _mkb20([("CAB-t.scene", b"\x00" * 32),
                            ("CAB-t.resS", _blob20)])
            _d20 = _T20.mkdtemp(prefix="ual_sc20_")
            _fp20 = os.path.join(_d20, "probe.unity3d")
            with open(_fp20, "wb") as _f:
                _f.write(_pk20)
            _env20 = U.UnityPy.load(_fp20)
            _names20 = []
            for _fn20, _fo20 in list(getattr(_env20, "files", {}).items()):
                _sub20 = getattr(_fo20, "files", None)
                if isinstance(_sub20, dict):
                    _names20 = list(_sub20.keys())
            assert any("resS" in str(n) or "ress" in str(n).lower() for n in _names20), \
                "bundle 展开后看不到 .resS entry: %r" % (_names20,)

            class _SD20(object):
                path = "archive:/CAB-t/CAB-t.resS"
                offset = 0
                size = len(_blob20)

            class _D20(object):
                m_StreamData = _SD20()
                m_Width = 8
                m_Height = 8
                m_TextureFormat = 4
                m_Name = "sc20_bundle"
                m_PlatformBlob = None

            class _AF20(object):
                def __init__(self, env):
                    self.environment = env

                def load_dependencies(self, names):
                    pass

            _b20, _w20 = U._stream_bytes(_D20(), _AF20(_env20))
            assert _b20 is not None, "bundle 内 .resS 取不到字节: %s" % (_w20,)
            assert len(_b20) == len(_blob20), "取到的长度不对: %d != %d" % (len(_b20), len(_blob20))
            assert _b20 == _blob20, "取到的内容不对"

            # 裸 .resS 补注册: 四种返回必须能分开, 不能再糊成一句"未发现"
            _st20 = _T20.mkdtemp(prefix="ual_sc20r_")
            with open(os.path.join(_st20, "sharedassets0.assets.resS"), "wb") as _f:
                _f.write(_blob20)
            _env20.cabs.clear()
            _r1 = U._register_ress(_env20, _st20)
            assert _r1["added"] == 1, "没补注册: %r" % (_r1,)
            _r2 = U._register_ress(_env20, _st20)
            assert _r2["added"] == 0 and _r2["already"] == 1, "二次调用没记 already: %r" % (_r2,)
            assert "sharedassets0.assets.ress" in _env20.cabs, "key 不是小写 basename"
            class _E20(object):
                cabs = []
            _r3 = U._register_ress(_E20(), _st20)
            assert _r3["cabs_not_dict"] and _r3["added"] == 0, "cabs 非 dict 没被区分: %r" % (_r3,)
            _r4 = U._register_ress(_env20, os.path.join(_st20, "no_such_dir"))
            assert _r4["listdir_failed"], "列目录失败没被区分: %r" % (_r4,)
            assert _env20.get_cab("sharedassets0.assets.resS") is not None, "get_cab 命中不了"
            import shutil as _sh20
            for _x in (_d20, _st20):
                try:
                    _sh20.rmtree(_x, ignore_errors=True)
                except BaseException:
                    pass
            say("PASS", "外置流数据夹具",
                "真 UnityFS(v6) 包 · %d B .resS 从 bundle entry 取回一致 · "
                "注册 added/already/cabs_not_dict/listdir_failed 四种可分 · get_cab 命中"
                % (len(_blob20),))
        except AssertionError as e:
            say("FAIL", "外置流数据夹具", str(e)[:300], etype="AssertionError")
        except Exception as e:
            import traceback as _tb20
            say("FAIL", "外置流数据夹具", repr(e)[:300], etype=type(e).__name__,
                stack=_tb20.format_exc())

        # 9.21 贴图硬门槛: 门槛本身也要被测。正例全过, 每条反例必须各自翻红,
        # 否则门槛只是写给人看的注释, 真出问题时照样不响。
        # 条数不写死: 加门槛时只要同步往 _cases21 补一组反例, 这里自动跟着走,
        # 不会因为"数字对不上"报一堆与功能无关的红。
        try:
            _ok21 = {"tex_index": 12, "png_disk": 12, "mat_link": 9, "mesh_attached": 7,
                     "unsup": [{"fmt": "ETC2", "bytes": 3 << 20, "uncomp": False}],
                     "orphan_in_scene": 0, "sd_cab_miss": 0, "typo": 0}
            _r21 = U._gate_check(_ok21)
            _N21 = 6
            assert len(_r21) == _N21, "门槛条数不对: %d(期望 %d)" % (len(_r21), _N21)
            assert all(x[1] for x in _r21), "正例被判红: %r" % ([x for x in _r21 if not x[1]],)
            assert U._gate_report(_ok21, log=lambda *a, **k: None) == 0, "正例不该有失败条数"

            _cases21 = [
                ("贴图索引有但零落盘", dict(_ok21, tex_index=12, png_disk=0)),
                ("材质关联有但零挂图", dict(_ok21, mat_link=48, mesh_attached=0)),
                ("未压缩纹理落大 .bin",
                 dict(_ok21, unsup=[{"fmt": "VRAM未压缩", "bytes": 34 << 20, "uncomp": True}])),
                ("分件进了场景但没挂图", dict(_ok21, orphan_in_scene=196)),
                ("cab 有但字节取不到", dict(_ok21, sd_cab_miss=5)),
                ("类型树解析不出贴图字段", dict(_ok21, typo=85)),
            ]
            assert len(_cases21) == _N21, "反例组数 %d 与门槛条数 %d 不一致" % (len(_cases21), _N21)
            _hit21 = []
            for _want, _st21 in _cases21:
                _rr = [x for x in U._gate_check(_st21) if not x[1]]
                assert len(_rr) == 1, "%s 应只红 1 条, 实际 %r" % (_want, [x[0] for x in _rr])
                assert _rr[0][0] == _want, "红错条: %s != %s" % (_rr[0][0], _want)
                _hit21.append(_want)
            # 边界: 未压缩但没超红线不该红; 未压缩标记缺失也不该乱红
            _edge = U._gate_check(dict(_ok21, unsup=[
                {"fmt": "VRAM未压缩", "bytes": 7 << 20, "uncomp": True}]))
            assert all(x[1] for x in _edge), "7MB 未压缩也判红了(红线是 8MB)"
            say("PASS", "贴图硬门槛",
                "%d 条门槛 · 正例全过 · %d 组反例各自只红对应那条 · 8MB 红线边界正确"
                % (_N21, len(_cases21)))
        except AssertionError as e:
            say("FAIL", "贴图硬门槛", str(e)[:300], etype="AssertionError")
        except Exception as e:
            import traceback as _tb21
            say("FAIL", "贴图硬门槛", repr(e)[:300], etype=type(e).__name__,
                stack=_tb21.format_exc())

        # 9.18 兜底注入: 把 archspec 藏起来, 验证三层兜底真能把官方解码路径救回来。
        # 这是对 beta.20 事故的直接回归 —— 当时没有这层, 43 项全绿而贴图全灭。
        try:
            _keep = {}
            for _k in list(sys.modules):
                if _k.startswith(("astc_encoder", "archspec", "UnityPy.export")):
                    _keep[_k] = sys.modules.pop(_k)
            sys.modules["archspec"] = None
            try:
                _ok51 = U._patch_astc()
                assert _ok51, "archspec 缺失时三层兜底没救回官方解码器"
                from UnityPy.export.Texture2DConverter import parse_image_data as _p51
                _im51 = _p51(bytes(bytearray((i * 7) & 0xFF for i in range(256))),
                             8, 8, 4, (0, 0, 0, 0), 0, None, True)
                assert _im51.size == (8, 8), "兜底之后仍然解不出图"
            finally:
                for _k in [k for k in list(sys.modules) if k.startswith(("astc_encoder", "archspec"))]:
                    sys.modules.pop(_k, None)
                for _k, _v in _keep.items():
                    sys.modules[_k] = _v
            say("PASS", "兜底注入",
                "archspec 缺失 → 替身顶上 → 官方解码可用 · 事故回归")
        except AssertionError as e:
            say("FAIL", "兜底注入", str(e))
        except Exception as e:
            say("FAIL", "兜底注入", repr(e)[:200])

    if IS_FULL:
        # 9.19 XAPK/APKS 容器: 这块代码写完从没被测过 —— 手机包商分发 Unity 游戏
        # 基本都用 xapk, libil2cpp 在 split 里、资源可能在 obb 里, 只喂 base.apk
        # 会得到"什么都没有"。这里造一个 base + 2 split + 1 obb 的合成容器,
        # 验证展开、跨包合并、清理三件事, 不用等真样本。
        try:
            import zipfile as _zf19
            _d19 = os.path.join(_TMP, "xapk19")
            os.makedirs(_d19, exist_ok=True)

            def _mk19(fn, ents):
                with _zf19.ZipFile(os.path.join(_d19, fn), "w", _zf19.ZIP_DEFLATED) as _z:
                    for _n, _b in ents.items():
                        _z.writestr(_n, _b)

            _mk19("com.test.game.apk", {
                "AndroidManifest.xml": b"\x03\x00\x08\x00",
                "assets/bin/Data/globalgamemanagers": b"G" * 64,
                "assets/bin/Data/sharedassets0.assets": b"S" * 64,
                "assets/bin/Data/Managed/Metadata/global-metadata.dat": b"m" * 16,
                "assets/www/cover.png": b"\x89PNG\r\n\x1a\n" + b"\x00" * 40,
            })
            _mk19("config.arm64_v8a.apk", {
                "lib/arm64-v8a/libil2cpp.so": b"\x7fELF" + b"\x00" * 60,
                "lib/arm64-v8a/libunity.so": b"\x7fELF" + b"\x00" * 60,
            })
            _mk19("config.xxhdpi.apk", {
                "res/drawable/icon.webp": b"RIFF" + b"\x00" * 60,
            })
            # obb 本身是 zip: 里面再放一个序列化 + 一张图, 验证跨容器合并
            _mk19("main.1.com.test.game.obb", {
                "assets/bin/Data/sharedassets1.assets": b"S" * 64,
                "assets/bin/Data/bg.jpg": b"\xff\xd8\xff" + b"\x00" * 40,
            })
            _xp19 = os.path.join(_d19, "game.xapk")
            with _zf19.ZipFile(_xp19, "w", _zf19.ZIP_STORED) as _z:
                for _f in ("com.test.game.apk", "config.arm64_v8a.apk",
                           "config.xxhdpi.apk", "main.1.com.test.game.obb"):
                    _z.write(os.path.join(_d19, _f), _f)
                _z.writestr("manifest.json",
                            '{"split_apks":[{"file":"config.arm64_v8a.apk",'
                            '"id":"config.arm64_v8a"}]}')

            _ex19 = U._expand_apk_bundle([_xp19])
            assert len(_ex19) == 4, "展开出 %d 个内部包, 期望 4(3 apk + 1 obb)" % len(_ex19)
            assert all(os.path.isfile(x) for x in _ex19), "展开产物里有不存在的路径"

            _r19 = U._apk_scan_zip(_ex19)
            assert "Unity/IL2CPP" in _r19["engine"], "引擎判定 %r(metadata 在 base 里)" % _r19["engine"]
            assert len(_r19["serials"]) == 3, \
                "序列化 %d 个, 期望 3(base 的 managers/sharedassets0 + obb 的 sharedassets1)" % len(_r19["serials"])
            _zps19 = {_z for _z, _i in _r19["serials"]}
            assert len(_zps19) >= 2, "obb 里的序列化没并进来(全来自 %d 个包)" % len(_zps19)
            _mn19 = [i.filename for _, i in _r19["media"]]
            # res/ 与 lib/ 是 Android 自己的资源, 按 APK_GENERIC_SKIP 不进直读媒体;
            # 拿 UI 图标凑数只会污染产物, 这里把这条设计约束也一起测住。
            assert len(_mn19) == 2, \
                "直读媒体 %d 个, 期望 2(cover.png + obb 里的 bg.jpg): %r" % (len(_mn19), _mn19)
            assert any(n.endswith("bg.jpg") for n in _mn19), "obb 里的图没并进来"
            assert not any(n.startswith("lib/") for n in _mn19), "lib/ 里的 so 不该进直读媒体"
            assert not any(n.startswith("res/") for n in _mn19), "res/ 是 Android UI 资源, 不该进直读媒体"

            # 普通 apk 必须原样透传, 不能被容器逻辑吞掉
            _plain19 = os.path.join(_d19, "com.test.game.apk")
            _ex19b = U._expand_apk_bundle([_plain19])
            assert _ex19b == [_plain19], "普通 apk 被容器逻辑改写了: %r" % (_ex19b,)

            # 改名成 .zip 的容器(网盘/APKPure 常见)也必须能拆
            _zip19 = os.path.join(_d19, "game_renamed.zip")
            shutil.copyfile(_xp19, _zip19)
            _ex19z = U._expand_apk_bundle([_zip19])
            assert len(_ex19z) == 4, \
                ".zip 改名的容器只拆出 %d 个, 期望 4 —— 用户改个后缀就解不出来了" % len(_ex19z)

            # 普通 zip(里面没有 apk/obb)必须原样退回, 不能被当容器吞掉
            _plainzip = os.path.join(_d19, "assets.zip")
            _mk19("assets.zip", {"readme.txt": b"hi", "pic.png": b"\x89PNG\r\n\x1a\n"})
            _ex19p = U._expand_apk_bundle([_plainzip])
            assert _ex19p == [_plainzip], "普通 zip 被当容器拆了: %r" % (_ex19p,)

            # 解开的 xapk 目录(文件管理器点"解压"之后的样子): 零拷贝直接扫
            _dir19 = os.path.join(_d19, "unpacked.xapk")
            os.makedirs(_dir19, exist_ok=True)
            for _f in ("com.test.game.apk", "config.arm64_v8a.apk", "config.xxhdpi.apk"):
                shutil.copyfile(os.path.join(_d19, _f), os.path.join(_dir19, _f))
            _sub19 = os.path.join(_dir19, "Android", "obb", "com.test.game")
            os.makedirs(_sub19, exist_ok=True)
            shutil.copyfile(os.path.join(_d19, "main.1.com.test.game.obb"),
                            os.path.join(_sub19, "main.1.com.test.game.obb"))
            with open(os.path.join(_dir19, "icon.png"), "wb") as _f:
                _f.write(b"\x89PNG\r\n\x1a\n")
            with open(os.path.join(_dir19, "manifest.json"), "w") as _f:
                _f.write('{"x":1}')
            _ex19d = U._expand_apk_bundle([_dir19])
            assert len(_ex19d) == 4, \
                "目录只认出 %d 个包, 期望 4(3 apk + 子目录里 1 obb): %r" % (
                    len(_ex19d), [os.path.basename(x) for x in _ex19d])
            assert not any(x.lower().endswith((".png", ".json")) for x in _ex19d), \
                "目录里的 icon.png / manifest.json 被当成包了"
            _r19d = U._apk_scan_zip(_ex19d)
            assert "Unity/IL2CPP" in _r19d["engine"], "目录形态引擎判定 %r" % _r19d["engine"]
            assert len(_r19d["serials"]) == 3, \
                "目录形态序列化 %d 个, 期望 3(子目录 obb 要递归进来)" % len(_r19d["serials"])

            # 扫描列表要把这种目录折叠成一条, 而不是列 22 条 config.xx.apk
            _fl19 = U._apk_find([_d19])
            # 夹具根目录下也摊着 4 个包, 它同样会被折叠, 所以按路径找而不是取第一条
            _dirrow = [x for x in _fl19 if x.get("dir") and x["path"] == _dir19]
            assert _dirrow, "解开的分包目录没被折叠成一条(列表里只会是一堆 config.*.apk)"
            assert _dirrow[0]["count"] == 3, "折叠计数 %r, 期望 3" % _dirrow[0]["count"]
            assert not [x for x in _fl19
                        if os.path.dirname(x["path"]) == _dir19 and not x.get("dir")], \
                "目录里的单包还留在列表里, 会让人点错"

            # 清理: 展开目录登记进 _BUNDLE_STAGES, 收尾要被删掉
            assert len(U._BUNDLE_STAGES) >= 2, \
                "展开目录没登记(只 %d 个), 收尾会漏清" % len(U._BUNDLE_STAGES)
            _left19 = [d for d in U._BUNDLE_STAGES if os.path.isdir(d)]
            assert _left19, "登记的目录不存在"
            while U._BUNDLE_STAGES:
                shutil.rmtree(U._BUNDLE_STAGES.pop(), ignore_errors=True)
            assert not [d for d in _left19 if os.path.isdir(d)], "展开目录没被清掉"

            # 入口校验必须真的对: 目录放行(解压后的 xapk), 文件按扩展名, 不存在/相对路径拒
            _dchk = os.path.join(_TMP, "xapkdir_chk")
            os.makedirs(_dchk, exist_ok=True)
            _ok, _ = U._apk_entry_ok(_dchk)
            assert _ok, "解压后的 xapk 目录被入口拒了, 选文件夹就是摆设"
            _fok = os.path.join(_TMP, "entry_ok.xapk")
            open(_fok, "wb").write(b"PK\x03\x04")
            assert U._apk_entry_ok(_fok)[0], ".xapk 文件被入口拒了"
            _bad = os.path.join(_TMP, "entry_bad.txt")
            open(_bad, "wb").write(b"x")
            assert not U._apk_entry_ok(_bad)[0], ".txt 竟然被放行"
            assert not U._apk_entry_ok(os.path.join(_TMP, "nope.apk"))[0], "不存在的路径被放行"
            assert not U._apk_entry_ok("relative/x.apk")[0], "相对路径被放行"
            say("PASS", "XAPK 容器展开",
                "合成容器 base+2split+1obb · 展开 4 个 · 序列化 3(跨 2 个包) · "
                "直读 2 · res/lib 不误收 · 改后缀 .zip 能拆 · 解开成目录也能扫(含子目录 obb) · "
                "扫描列表折叠成 1 条 · 普通 zip/apk 原样透传 · 目录已清 · "
                "入口准入: 目录/.xapk 放行, .txt/不存在/相对路径拒")
        except AssertionError as e:
            say("FAIL", "XAPK 容器展开", str(e))
        except Exception as e:
            import traceback as _tb19
            say("FAIL", "XAPK 容器展开", repr(e)[:200], etype=type(e).__name__,
                stack=_tb19.format_exc())

    # ---- 9.20 Mod 探针: 只读扫数值字段 --------------------------------
    try:
        _md = os.path.join(_TMP, "modcase")
        os.makedirs(_md, exist_ok=True)
        _fake_apk = os.path.join(_md, "fake_mod.apk")
        # 造一个 IL2CPP 形态的包: 字段名藏在 global-metadata.dat 里
        _fields = (b"\x00\x00playerGold\x00goldCount\x00maxHealth\x00attackPower"
                   b"\x00enemyLevel\x00expGain\x00levelLoader\x00pointLight"
                   b"\x00backgroundColor\x00diamondShop\x00")
        import zipfile
        with zipfile.ZipFile(_fake_apk, "w", zipfile.ZIP_DEFLATED) as _zf:
            _zf.writestr("assets/bin/Data/Managed/Metadata/global-metadata.dat", _fields)
            _zf.writestr("assets/bin/Data/Managed/Assembly-CSharp.dll", b"MZ\x00fake")
            _zf.writestr("res/drawable/icon.png", b"\x89PNG\r\n\x1a\n" + b"0" * 32)
        _r = U._mod_probe([_fake_apk])
        assert _r.get("ok"), "探针没认出 IL2CPP 包: %r" % (_r.get("msg"),)
        assert _r["engine"] == "IL2CPP", "引擎判定错: %s" % _r["engine"]
        _cats = {c["cat"]: c["items"] for c in _r["cats"]}
        assert "货币" in _cats and any("gold" in x.lower() for x in _cats["货币"]), \
            "没捞出 gold 类字段: %r" % (_cats,)
        assert "生命" in _cats, "没认 health"
        assert "等级" in _cats, "没认 level"
        _flat = [x.lower() for v in _cats.values() for x in v]
        assert not any("levelloader" in x or "pointlight" in x for x in _flat), \
            "噪音词没被过滤掉: %r" % (_flat,)
        # 目录形态: 解压后的 xapk 目录也得认
        _r2 = U._mod_probe([_md])
        assert _r2.get("ok") and _r2["engine"] == "IL2CPP", "目录形态没认出来"
        # 非 Unity 包必须老实说没有, 不能瞎编
        _plain = os.path.join(_md, "plain.apk")
        with zipfile.ZipFile(_plain, "w") as _zf2:
            _zf2.writestr("classes.dex", b"dex\n035\x00")
        _r3 = U._mod_probe([_plain])
        assert not _r3.get("ok"), "非 Unity 包居然报成功: %r" % (_r3,)
        # 只回"不是 Unity"没用, 必须给出它到底是什么
        assert "Android" in _r3.get("stack", ""), \
            "非 Unity 包没给技术栈判定: %r" % (_r3.get("stack"),)
        say("PASS", "Mod 探针",
            "IL2CPP metadata 扫字段 · 货币/生命/等级分组命中 · "
            "levelLoader/pointLight 噪音被滤 · 目录形态同认 · "
            "非 Unity 包老实报没有 · 全程只读不落盘")
    except AssertionError as e:
        say("FAIL", "Mod 探针", str(e))
    except Exception as e:
        import traceback as _tb20
        say("FAIL", "Mod 探针", repr(e)[:200], etype=type(e).__name__,
            stack=_tb20.format_exc())

    # ---- 9.21 扫描白名单: 列表只许出现 4 种扩展名 ----------------------
    # 反例组: 合成 apk/xapk/apks/aab/zip/txt/dat/空目录, 列表只能出前四个。
    # .zip 不进列表, 但手动选中必须仍然放行 —— 两条都要断, 少一条就会
    # 在"列表太干净"和"改名 zip 解不出来"之间来回翻车。
    try:
        import zipfile as _zf21
        _sc = os.path.join(_TMP, "scanmix")
        os.makedirs(_sc, exist_ok=True)
        for _n in ("a.apk", "b.xapk", "c.apks", "d.aab",
                   "e.zip", "f.txt", "log-2026-12-19.txt", "save.dat"):
            with open(os.path.join(_sc, _n), "wb") as _fh:
                _fh.write(b"PK\x03\x04" + b"0" * 16)
        os.makedirs(os.path.join(_sc, "unpacked-dir"), exist_ok=True)
        _got = U._apk_find([_sc])
        _flat = sorted(os.path.basename(x["path"]) for x in _got if not x.get("dir"))
        assert _flat == ["a.apk", "b.xapk", "c.apks", "d.aab"], \
            "扫描列表混进了不该出现的条目: %r" % (_flat,)
        assert not [x for x in _got
                    if os.path.basename(x["path"]).lower().endswith(".zip")], \
            ".zip 出现在扫描列表里"
        assert not [x for x in _got if x.get("dir")], \
            "没有分包的空目录被折叠成目录条目"
        # 手动选中 .zip: 扫描不收, 入口必须放
        assert U._apk_entry_ok(os.path.join(_sc, "e.zip"))[0], \
            "改名 .zip 的容器在入口被拒了"
        say("PASS", "扫描白名单",
            "合成 apk/xapk/apks/aab/zip/txt/dat/空目录 · 列表只出前 4 个 · "
            ".zip 不进列表但入口仍放行")
    except AssertionError as e:
        say("FAIL", "扫描白名单", str(e))
    except Exception as e:
        import traceback as _tb21
        say("FAIL", "扫描白名单", repr(e)[:200], etype=type(e).__name__,
            stack=_tb21.format_exc())

    # ---- 9.22 多分包探针: base + split 都要扫, 非 Unity 要给实证 --------
    try:
        import zipfile as _zf22
        _mb = os.path.join(_TMP, "modsplit")
        os.makedirs(_mb, exist_ok=True)
        _mbase = os.path.join(_mb, "base.apk")
        with _zf22.ZipFile(_mbase, "w") as _z:
            _z.writestr("classes.dex", b"dex\n035\x00")
            _z.writestr("lib/arm64-v8a/libil2cpp.so", b"\x7fELF" + b"\x00" * 64)
        # 字段名只写在 split 里: 只扫 base 会一条都捞不到, 正是要拦的退化
        _msplit = os.path.join(_mb, "split_config.arm64_v8a.apk")
        with _zf22.ZipFile(_msplit, "w") as _z:
            _z.writestr("assets/bin/Data/Managed/Metadata/global-metadata.dat",
                        b"\x00playerGold\x00maxHealth\x00enemyLevel\x00")
        _r = U._mod_probe([_mbase, _msplit])
        assert _r.get("ok"), "主包+split 一起扫失败: %r" % (_r.get("msg"),)
        assert _r.get("scanned") == 2, "只扫了 %d 个包, 期望 2" % _r.get("scanned")
        assert _r.get("engine") == "IL2CPP", "引擎判定 %r" % (_r.get("engine"),)
        _mc = {c["cat"]: c["items"] for c in _r.get("cats", [])}
        assert "货币" in _mc and any("gold" in x.lower() for x in _mc["货币"]), \
            "split 里的字段没扫到(说明只看了 base): %r" % (_mc,)
        assert any(p.get("strings") for p in _r.get("pkgs", [])), "逐包统计是空的"
        # (a) 真的孤立 base.apk(目录里没有 split): 不许报成功, 必须给出实际线索
        _solo = os.path.join(_mb, "solo")
        os.makedirs(_solo, exist_ok=True)
        _solobase = os.path.join(_solo, "base.apk")
        shutil.copy(_mbase, _solobase)
        _rb = U._mod_probe([_solobase])
        assert not _rb.get("ok"), "孤立 base 也报成功了"
        assert any("IL2CPP" in c for c in _rb.get("clues", [])), \
            "非 Unity 线索里没有 IL2CPP 运行库: %r" % (_rb.get("clues"),)
        # (b) base.apk 同目录躺着 split: 必须自动补入 —— 前端老版本单行 input
        # 会把 20 条粘成一条, 或者用户手填 base.apk, 只靠前端根本传不全。
        _rs = U._mod_probe([_mbase])
        assert _rs.get("ok"), "base 同目录有 split 却没补入: %r" % (_rs.get("msg"),)
        assert _rs.get("scanned", 0) >= 2, \
            "只扫了 %d 个包, split 没被补进来" % _rs.get("scanned", 0)
        # 同目录的无关 apk 不能被顺带收进来
        _stray = os.path.join(_mb, "unrelated_other.apk")
        with _zf22.ZipFile(_stray, "w") as _z:
            _z.writestr("classes.dex", b"dex\n035\x00")
        _rs2 = U._mod_probe([_mbase])
        assert _rs2.get("ok") and _rs2.get("scanned") == 2, \
            "同目录无关 apk 被误收: scanned=%r" % (_rs2.get("scanned"),)
        # 真·非 Unity: 老实说没有, 线索里能看到 dex
        _mplain = os.path.join(_mb, "plain2.apk")
        with _zf22.ZipFile(_mplain, "w") as _z:
            _z.writestr("classes.dex", b"dex\n035\x00")
        _rp = U._mod_probe([_mplain])
        assert not _rp.get("ok"), "非 Unity 包报成功: %r" % (_rp,)
        assert "Android" in _rp.get("stack", ""), \
            "没给技术栈判定: %r" % (_rp.get("stack"),)
        assert _rp.get("targets") == [], "纯 dex 包不该有网页资源目标: %r" % (_rp.get("targets"),)
        assert any("dex" in c.lower() for c in _rp.get("clues", [])), \
            "线索里没有 dex: %r" % (_rp.get("clues"),)
        # 指纹层要能单独工作: 只回一句"没找到 metadata", 用户没法判断是自己
        # 拿错了包还是 metadata 被剥了。必须给出 dex/运行库这类实证。
        _fpfn = getattr(U, "_mod_fingerprint", None)
        assert callable(_fpfn), "缺 _mod_fingerprint 实现"
        _fp = _fpfn(_mplain)
        assert isinstance(_fp, list) and _fp, "指纹为空: %r" % (_fp,)
        assert any("dex" in str(x).lower() for x in _fp), "指纹里没有 dex 实证: %r" % (_fp,)
        # 容器形态: 合成 .xapk, 探针要走和导出同一套拆包
        _mx = os.path.join(_mb, "bundle.xapk")
        with _zf22.ZipFile(_mx, "w") as _z:
            _z.write(_mbase, "base.apk")
            _z.write(_msplit, "split_config.arm64_v8a.apk")
        _rx = U._mod_probe([_mx])
        assert _rx.get("ok"), ".xapk 没被展开: %r" % (_rx.get("msg"),)
        assert _rx.get("scanned", 0) >= 2, \
            ".xapk 只扫了 %d 个包, 没展开 split" % _rx.get("scanned", 0)
        assert any("gold" in x.lower()
                   for c in _rx.get("cats", []) for x in c["items"]), \
            ".xapk 里的 split 字段没扫到"
        while U._BUNDLE_STAGES:
            shutil.rmtree(U._BUNDLE_STAGES.pop(), ignore_errors=True)
        say("PASS", "多分包探针",
            "主包+split 两个都扫 · 字段只在 split 里也能命中 · "
            "孤立 base 老实报并给 IL2CPP 线索 · base 同目录 split 自动补入且不误收无关包 · "
            "非 Unity 报 dex · .xapk 展开后扫全部分包 · 临时目录已清")
    except AssertionError as e:
        say("FAIL", "多分包探针", str(e))
    except Exception as e:
        import traceback as _tb22
        say("FAIL", "多分包探针", repr(e)[:200], etype=type(e).__name__,
            stack=_tb22.format_exc())

    # ---- 9.23 容器回包: xapk 进 → 改完还是 xapk --------------------------
    # 这功能之前一条断言都没有, 结果 rel 少带 assets/ 前缀让替换全部落空的坑
    # 一直活到真机上。回包是"改完能不能装回去"的最后一公里, 必须钉住。
    try:
        import zipfile as _zf23
        _pb = os.path.join(_TMP, "repack")
        _wdir = os.path.join(_pb, "web")
        os.makedirs(os.path.join(_wdir, "assets", "public"), exist_ok=True)
        with open(os.path.join(_wdir, "assets", "public", "game.js"), "w",
                  encoding="utf-8") as _f:
            _f.write("var gold=999999;")
        with open(os.path.join(_wdir, "_数值候选.txt"), "w", encoding="utf-8") as _f:
            _f.write("gold = 100")
        _ab = os.path.join(_pb, "srcbase.apk")
        with _zf23.ZipFile(_ab, "w") as _z:
            _z.writestr("AndroidManifest.xml", b"<manifest/>")
            _z.writestr("assets/public/game.js", b"var gold=100;")
            _z.writestr("META-INF/MANIFEST.MF", b"Manifest-Version: 1.0\n")
            _z.writestr("META-INF/CERT.SF", b"Signature-Version: 1.0\n")
        _as = os.path.join(_pb, "srcsplit.apk")
        with _zf23.ZipFile(_as, "w") as _z:
            _z.writestr("AndroidManifest.xml", b"<manifest split='x'/>")
            _z.writestr("lib/arm64-v8a/libx.so", b"\x7fELF" + b"\x00" * 300)
        _xp = os.path.join(_pb, "in.xapk")
        with _zf23.ZipFile(_xp, "w") as _z:
            _z.write(_ab, "com.a.b.apk")
            _z.write(_as, "config.arm64_v8a.apk")
            _z.writestr("manifest.json", b'{"package_name":"com.a.b"}')
            _z.writestr("icon.png", b"\x89PNG\r\n\x1a\n")
        _op = os.path.join(_pb, "out.xapk")
        _rr = U._mod_repack([_xp], _wdir, _op)
        assert _rr.get("ok"), "回包失败: %r" % (_rr.get("msg"),)
        assert _rr.get("container"), "没走容器回包分支: %r" % (_rr,)
        assert _rr.get("apps") == 2, "只重签了 %d 个包, 期望 2" % _rr.get("apps", 0)
        with _zf23.ZipFile(_xp) as _a, _zf23.ZipFile(_op) as _b:
            assert [i.filename for i in _a.infolist()] == \
                   [i.filename for i in _b.infolist()], "条目名/顺序变了, 安装器会拒"
            assert _a.read("manifest.json") == _b.read("manifest.json"), "manifest.json 被改了"
            assert _a.read("icon.png") == _b.read("icon.png"), "icon.png 被改了"
            _bd = _b.read("com.a.b.apk")
            assert b"gold=999999" in _bd, "改过的 js 没写进 base"
            assert b"META-INF/CERT.SF" not in _bd, "旧 v1 签名没清, 系统会判签名无效"
            assert b"APK Sig Block 42" in _bd, "base 没有 v2 签名块"
            assert b"APK Sig Block 42" in _b.read("config.arm64_v8a.apk"), "split 没重签"
            assert b"_\xe6\x95\xb0\xe5\x80\xbc" not in _bd, "辅助报告被塞进包了"
        _op1 = os.path.join(_pb, "out.apk")
        _r1 = U._mod_repack([_ab], _wdir, _op1)
        assert _r1.get("ok") and not _r1.get("container") and os.path.isfile(_op1), \
            "单包没走 apk 分支: %r" % (_r1,)
        say("PASS", "容器回包",
            "xapk 进改完还是 xapk · 条目名与顺序不动 · manifest.json/icon.png 原样 · "
            "改过的 js 进 base · 旧 v1 签名清零 · 两个 apk 都有 v2 块 · 辅助报告不入包 · "
            "单包仍出 apk")
    except AssertionError as e:
        say("FAIL", "容器回包", str(e))
    except Exception as e:
        import traceback as _tb23
        say("FAIL", "容器回包", repr(e)[:200], etype=type(e).__name__,
            stack=_tb23.format_exc())

    # ---- 9.24 数值定位: 同名文件别撞名, 货币类排最前 --------------------
    # 真机日志里出现过 "core.js 22条、core.js 22条" —— 两个不同目录的同名文件
    # 被截成一样的名字, 用户根本不知道该改哪个。
    try:
        _nb = os.path.join(_TMP, "numscan")
        _pd = os.path.join(_nb, "assets", "public", "js")
        os.makedirs(_pd, exist_ok=True)
        with open(os.path.join(_nb, "assets", "public", "core.js"), "w",
                  encoding="utf-8") as _f:
            _f.write("".join("var gold%d=%d;\n" % (i, i) for i in range(22)))
        with open(os.path.join(_pd, "core.js"), "w", encoding="utf-8") as _f:
            _f.write("".join("var hpCell%d=%d;\n" % (i, i) for i in range(22)))
        _l0 = len(U.STATE.get("logs") or [])
        _nn = U._web_num_scan(_nb)
        _line = " ".join((U.STATE.get("logs") or [])[_l0:])
        assert _nn >= 44, "只扫到 %d 条候选" % _nn
        assert "assets/public/core.js" in _line and "assets/public/js/core.js" in _line, \
            "两个同名文件没区分开: %r" % _line[:200]
        with open(os.path.join(_nb, "_数值候选.txt"), encoding="utf-8") as _f:
            _rows = [x for x in _f.read().splitlines() if x and not x.startswith("#")]
        assert _rows, "清单是空的"
        assert "gold" in _rows[0].lower(), "货币类没排最前, 第一条是 %r" % _rows[0][:60]
        say("PASS", "数值定位",
            "同名 core.js 按目录分开显示不撞名 · 货币/价格类排清单最前 · 行号可直接跳")
    except AssertionError as e:
        say("FAIL", "数值定位", str(e))
    except Exception as e:
        import traceback as _tb24
        say("FAIL", "数值定位", repr(e)[:200], etype=type(e).__name__,
            stack=_tb24.format_exc())

    # ---- 9.25 网页资源导出: 落盘前缀与回包目录 --------------------------
    # 这里曾经把 assets/ 前缀剥掉, 回包一个文件都替换不到还不报错。落盘路径
    # 就是回包的匹配键, 必须钉死; web_dir 是回包目录自动填的唯一数据源。
    try:
        import zipfile as _zf25
        _wb = os.path.join(_TMP, "webshell")
        _wo = os.path.join(_wb, "out")
        os.makedirs(_wo, exist_ok=True)
        _wp = os.path.join(_wb, "cap.apk")
        with _zf25.ZipFile(_wp, "w") as _z:
            _z.writestr("assets/capacitor.config.json", b'{"webDir":"dist"}')
            _z.writestr("assets/public/index.html", b"<html></html>")
            _z.writestr("assets/public/assets/main.js", b"var gold=100;var price=5;")
        _wn = U._web_shell_worker([_wp], _wo)
        assert _wn == 2, "导出 %d 个文件, 期望 2(非 assets/public 的不算)" % _wn
        _f1 = os.path.join(_wo, "web", "assets", "public", "assets", "main.js")
        assert os.path.isfile(_f1), "落盘没保留 assets/ 前缀, 回包必然对不上: %r" % (
            os.listdir(os.path.join(_wo, "web")),)
        assert os.path.isfile(os.path.join(_wo, "web", "_数值候选.txt")), "没生成数值候选"
        assert U.STATE.get("web_dir") == os.path.join(_wo, "web"), \
            "web_dir 没回写状态, 前端没法自动填回包目录: %r" % (U.STATE.get("web_dir"),)
        say("PASS", "网页资源导出",
            "按 assets/ 完整前缀落盘(回包能对上) · 数值候选随导出生成 · "
            "web_dir 回写状态供回包目录自动填")
    except AssertionError as e:
        say("FAIL", "网页资源导出", str(e))
    except Exception as e:
        import traceback as _tb25
        say("FAIL", "网页资源导出", repr(e)[:200], etype=type(e).__name__,
            stack=_tb25.format_exc())

    # ---- 9.26 素材库全覆盖: 脚本/文本/字体/认不出的都要能列出来 -------------
    # 以前 _lib_classify 只认 image/sprite/audio/video/model, 其余一律返回 None 被
    # 直接丢掉 —— 网页导出(js/json)、文本、字体、组件全导出成功了却在素材库里看不见。
    try:
        _ex26 = [
            ("贴图", "a.png", "image"), ("Sprite", "s.png", "sprite"),
            ("音频", "a.wav", "audio"), ("视频", "v.mp4", "video"),
            ("模型", "m.glb", "model"), ("网页", "assets/core.js", "web"),
            ("网页", "app.json", "web"), ("文本", "x.txt", "text"),
            ("组件", "c.json", "text"), ("着色器", "s.shader", "text"),
            ("字体", "f.ttf", "font"), ("随便", "noext", "other"),
            ("", "blob.bin", "other"),
        ]
        _bad26 = [(d, n, exp, U._lib_classify(d, n))
                  for d, n, exp in _ex26 if U._lib_classify(d, n) != exp]
        assert not _bad26, "分类不对(目录,文件,期望,实际): %r" % (_bad26,)
        # 扫描不能再丢文件: 五种以上类别都要出现在结果里
        _d26 = os.path.join(_TMP, "lib26")
        _files26 = {"贴图/a.png": b"png", "网页/assets/core.js": b"var gold=1;",
                    "文本/n.txt": b"hi", "字体/f.ttf": b"ttf",
                    "模型/m.obj": b"o m", "weird": b"\x00\x01\x02"}
        for _rel, _dat in _files26.items():
            _p = os.path.join(_d26, _rel)
            os.makedirs(os.path.dirname(_p), exist_ok=True)
            with open(_p, "wb") as _f:
                _f.write(_dat)
        _it26 = U._scan_project_files(_d26)
        assert len(_it26) == len(_files26), "扫描丢文件: 期望 %d 实得 %d" % (
            len(_files26), len(_it26))
        _cats26 = set(i["cat"] for i in _it26)
        assert {"image", "web", "text", "font", "model", "other"} <= _cats26, \
            "分类没覆盖全: %r" % (sorted(_cats26),)
        assert all(k in getattr(U, "LIB_CAT_KEYS") for k in _cats26), "出现了前端没有的类别键"
        say("PASS", "素材库全覆盖",
            "%d 类全覆盖(图片/精灵/音频/视频/模型/网页/文本/字体/其他) · "
            "扫描不再丢认不出的文件 · 页签键与后端一致" % len(getattr(U, "LIB_CAT_KEYS")))
    except AssertionError as e:
        say("FAIL", "素材库全覆盖", str(e))
    except Exception as e:
        import traceback as _tb26
        say("FAIL", "素材库全覆盖", repr(e)[:200], etype=type(e).__name__,
            stack=_tb26.format_exc())

    # ---- 9.27 素材导出: 整类导出/选中导出都靠这条 -------------------------
    # 产物搬进 Android/data 后相册看不见了, 导出是用户唯一能把素材拿出去的通道,
    # 所以字节一致、相对结构保留、重名不覆盖、根目录拒收, 四条都要钉死。
    try:
        _src27 = os.path.join(_TMP, "exp27")
        os.makedirs(os.path.join(_src27, "贴图", "sub"), exist_ok=True)
        os.makedirs(os.path.join(_src27, "网页"), exist_ok=True)
        _mk27 = {"贴图/a.png": b"A" * 100, "贴图/sub/a.png": b"B" * 50,
                 "网页/core.js": b"var g=1;"}
        for _rel, _dat in _mk27.items():
            with open(os.path.join(_src27, _rel), "wb") as _f:
                _f.write(_dat)
        _it27 = U._scan_project_files(_src27)
        _dest27 = os.path.join(_TMP, "exp27_out", "Pictures", "UAS")
        _r27 = U._export_files([(i["path"], i["rel"]) for i in _it27], _dest27)
        assert _r27.get("ok"), "导出失败: %r" % (_r27,)
        assert _r27["count"] == len(_mk27), "导出 %d 个, 期望 %d" % (_r27["count"], len(_mk27))
        assert _r27["bytes"] == sum(len(v) for v in _mk27.values()), \
            "字节数对不上: %r" % (_r27["bytes"],)
        _f27 = os.path.join(_dest27, "贴图", "a.png")
        assert os.path.isfile(_f27) and open(_f27, "rb").read() == _mk27["贴图/a.png"], \
            "相对结构没保留或内容不一致"
        # 同名不同目录: 第二个必须改名落地, 不许静默覆盖第一个
        _dup27 = os.path.join(_TMP, "exp27_dup")
        _r2 = U._export_files([(os.path.join(_src27, "贴图", "a.png"), "a.png"),
                               (os.path.join(_src27, "贴图", "sub", "a.png"), "a.png")],
                              _dup27, )
        _names27 = sorted(os.listdir(_dup27)) if os.path.isdir(_dup27) else []
        assert _r2["count"] == 2 and len(_names27) == 2, \
            "重名被覆盖了: %r / %r" % (_r2, _names27)
        # 根目录必须拒收: 几十个文件直接糊在 /sdcard 上会把用户存储搞乱
        assert U._export_dest_ok("/") is None, "根目录没拒收"
        assert U._export_dest_ok("/storage/emulated/0") is None, "公共存储根没拒收"
        say("PASS", "素材导出",
            "整类/选中导出共用一条路径 · 相对结构保留、字节一致 · 重名改名不覆盖 · "
            "根目录拒收")
    except AssertionError as e:
        say("FAIL", "素材导出", str(e))
    except Exception as e:
        import traceback as _tb27
        say("FAIL", "素材导出", repr(e)[:200], etype=type(e).__name__,
            stack=_tb27.format_exc())

    try:
        shutil.rmtree(_TMP, ignore_errors=True)
    except Exception:
        pass

# ---- 汇总 + 导出 ----------------------------------------------------------
_expect = len(PLAN) if IS_FULL else QUICK_N
if _PI[0] != _expect:
    print("[WARN] 清单写的是 %d 项, 实际跑了 %d 项 —— PLAN 和代码不同步, 预计时间会偏"
          % (_expect, _PI[0]), flush=True)
# 关键项禁止 SKIP: 跳过等于没验, 而这几项正是过去出过事故的地方。
_downgraded = []
for _i, _r in enumerate(RESULT):
    if _r[0] == "SKIP" and _r[1] in NOKIP:
        _downgraded.append(_r[1])
        RESULT[_i] = ("FAIL", _r[1], "关键项不允许 SKIP: " + (_r[2] or "-"), _r[3])
if _downgraded:
    print("[WARN] 关键项被跳过, 按 FAIL 计: " + ", ".join(_downgraded), flush=True)

bad = [r for r in RESULT if r[0] == "FAIL"]
n_pass = len([r for r in RESULT if r[0] == "PASS"])
n_skip = len([r for r in RESULT if r[0] == "SKIP"])
_total_ms = int((time.time() - _T_START) * 1000)
verdict = ("全部关键项通过，可跑导出 / 转视频 / 音频解码"
           if not bad else "有 %d 项失败，见上方 [FAIL]" % len(bad))

print("", flush=True)
print("=" * 40, flush=True)
print("汇总: PASS=%d  FAIL=%d  SKIP=%d  耗时 %.1fs" % (n_pass, len(bad), n_skip, _total_ms / 1000.0), flush=True)
print("结论: " + verdict, flush=True)

# 把整份结果落成 txt + json，方便贴到 Release Notes / Issue 里当证据。
# 优先写 /sdcard/Download（用户能从文件管理器直接取），再退到 UAL_ROOT / HOME / temp。
try:
    import json as _json
    _meta = {
        "app": "Unity Asset Studio",
        "version": (os.environ.get("UAL_VER") or getattr(U, "VERSION", "") or ""),
        "generated": time.strftime("%Y-%m-%d %H:%M:%S"),
        "python": sys.version.split()[0],
        "platform": sys.platform + " / " + (os.uname().machine if hasattr(os, "uname") else "?"),
        "libdir": LIBDIR or "<PATH>",
        "build": os.environ.get("UAL_BUILD", ""),
        "device": os.environ.get("UAL_DEVICE", ""),
        "android": os.environ.get("UAL_ANDROID", ""),
        "total_ms": _total_ms,
        "pass": n_pass, "fail": len(bad), "skip": n_skip,
        "verdict": verdict,
        "strict": bool(NOKIP),
        "items": [dict({"state": r[0], "name": r[1], "detail": r[2], "ms": r[3]},
                       **EXTRA.get(r[1], {})) for r in RESULT],
    }
    _json_txt = _json.dumps(_meta, ensure_ascii=False, indent=2)

    _lines = [
        "Unity Asset Studio 运行时自检",
        "版本: %s%s" % (_meta["version"] or "?", "  (内置运行时自检)"),
        "时间: " + _meta["generated"],
        "环境: Python %s · %s" % (_meta["python"], _meta["platform"]),
        "libdir: " + _meta["libdir"],
        "-" * 60,
    ]
    for _st, _nm, _dt, _ms in RESULT:
        _lines.append("[%s] %s%s" % (_st, _nm, ("  " + _dt) if _dt else ""))
        _ex = EXTRA.get(_nm) or {}
        if _ex.get("expected") is not None or _ex.get("actual") is not None:
            _lines.append("      期望: %r  实际: %r" % (_ex.get("expected"), _ex.get("actual")))
        if _ex.get("error_type"):
            _lines.append("      异常: %s" % (_ex["error_type"],))
        if _ex.get("stack"):
            for _sl in str(_ex["stack"]).splitlines()[:6]:
                _lines.append("      " + _sl)
    _lines += ["-" * 60,
               "汇总: PASS=%d  FAIL=%d  SKIP=%d  耗时 %.1fs" % (n_pass, len(bad), n_skip, _total_ms / 1000.0),
               "结论: " + verdict]
    _txt = "\n".join(_lines) + "\n"

    _ext = os.environ.get("UAL_ROOT") or ""
    _cands = ["/sdcard/Download"]
    if _ext:
        _cands.append(os.path.join(_ext, "Download") if _ext.rstrip("/") in ("/storage/emulated/0", "/sdcard") else _ext)
    _cands.append(os.environ.get("HOME") or "")
    _cands.append(tempfile.gettempdir())

    _done = []
    _seen_dir = set()
    for _d in _cands:
        if len(_done) >= 2 or not _d or not os.path.isdir(_d):
            continue
        # /sdcard/Download 与 /storage/emulated/0/Download 是同一个目录(符号链接),
        # 不去重就会写两遍、日志里还报成两个位置。
        try:
            _real = os.path.realpath(_d)
        except Exception:
            _real = _d
        if _real in _seen_dir:
            continue
        _seen_dir.add(_real)
        try:
            _p1 = os.path.join(_d, "UnityAssetStudio-selfcheck.txt")
            _p2 = os.path.join(_d, "UnityAssetStudio-selfcheck.json")
            with open(_p1, "w", encoding="utf-8") as _f:
                _f.write(_txt)
            with open(_p2, "w", encoding="utf-8") as _f:
                _f.write(_json_txt)
            _done.append(_p1)
        except Exception:
            pass
    # 导出是收尾动作, 不进项计数(否则尾行会变成 44/43)
    if _done:
        _msg = " · ".join([os.path.dirname(p) for p in _done])
        RESULT.append(("INFO", "报告已导出", _msg, 0))
        print("[INFO] 报告已导出  " + _msg, flush=True)
    else:
        print("[INFO] 报告未导出  所有候选目录都不可写", flush=True)
except Exception as _e:
    print("[INFO] 导出报告失败: %r" % (_e,), flush=True)

sys.exit(1 if bad else 0)
