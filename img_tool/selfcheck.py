#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
内置运行时自检 —— 一次性验证 解释器 / Pillow / UnityPy / ffmpeg / vgmstream 是否可用。
App 里点右下角「自检」等价于：  libpy314.so -u selfcheck.py
Termux 里也可以跑：            python3 selfcheck.py
退出码 0 = 全部关键项通过，1 = 有失败项。
"""
import os, sys, shutil, ctypes, subprocess, tempfile, time, contextlib

LIBDIR = os.environ.get("UAL_LIBDIR") or ""
RESULT = []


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


def say(state, name, detail=""):
    RESULT.append((state, name, detail))
    print("[%s] %s%s" % (state, name, ("  " + detail) if detail else ""), flush=True)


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
            _src = (ctypes.c_uint8 * 8)()
            _out = (ctypes.c_uint8 * 64)()
            with quiet():
                _rc = _l.texdec_bc1(ctypes.cast(_src, ctypes.c_void_p), 4, 4,
                                    ctypes.cast(_out, ctypes.c_void_p))
            say("PASS", "texdec", "原生解码就绪 %.0f KB  试解BC1 ok(rc=%s)"
                % (os.path.getsize(_td) / 1024.0, _rc))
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

# ---- 6. vgmstream ----------------------------------------------------------
vg = libpath("vgmstream_cli")
if not vg:
    say("FAIL", "vgmstream", "未找到")
else:
    try:
        r = subprocess.run([vg], capture_output=True, text=True, timeout=25)
        txt = ((r.stdout or "") + (r.stderr or "")).strip()
        head = " / ".join([l.strip() for l in txt.splitlines() if l.strip()][:2])
        say("PASS", "vgmstream", "rc=%d %s" % (r.returncode, head[:160]))
    except Exception as e:
        say("FAIL", "vgmstream", repr(e))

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

# ---- 汇总 -----------------------------------------------------------------
bad = [r for r in RESULT if r[0] == "FAIL"]
print("", flush=True)
print("=" * 40, flush=True)
print("汇总: PASS=%d  FAIL=%d  SKIP=%d" % (
    len([r for r in RESULT if r[0] == "PASS"]), len(bad),
    len([r for r in RESULT if r[0] == "SKIP"])), flush=True)
print("结论: " + ("全部关键项通过，可跑导出 / 转视频 / 音频解码"
                  if not bad else "有 %d 项失败，见上方 [FAIL]" % len(bad)), flush=True)
sys.exit(1 if bad else 0)
