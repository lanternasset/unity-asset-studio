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
    # 内置运行时里必须有(音频解码全靠它); 纯 PC 环境没装就不该判红
    say("FAIL" if LIBDIR else "SKIP", "vgmstream",
        "未找到" + ("" if LIBDIR else "(非内置运行时, 跳过)"))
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

    try:
        shutil.rmtree(_TMP, ignore_errors=True)
    except Exception:
        pass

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
