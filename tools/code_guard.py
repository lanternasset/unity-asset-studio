#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
code_guard.py —— 代码冲突 / 假绿 / 已知回归门禁
用法:
  python3 tools/code_guard.py --repo . --strict
  python3 tools/code_guard.py --repo . --apk build/app.apk --expected-md5 xxx --expected-size 67813018 --strict
  python3 tools/code_guard.py --repo . --pyroot /path/pyroot --dynamic --strict
  python3 tools/code_guard.py --repo . --selfcheck-py selfcheck.py --strict --json guard_report.json
"""
import argparse
import ast
import hashlib
import io
import json
import os
import platform
import re
import subprocess
import sys
import zipfile
from collections import Counter
from pathlib import Path

FINDINGS = []
SKIP_DIRS = {".git", ".venv", "venv", "__pycache__", "build", "dist", "node_modules", ".gradle", "pyroot", "site-packages"}
CJK_RE = re.compile(r"[\u4e00-\u9fff]")


_SRC_CACHE = {}


def _line_has_allow(path, line, rule):
    """行级豁免: 该行或上一行写了 `guard-allow <RULE>[: 理由]` 就跳过。
    故意为之的写法(比如自检里主动探测 image_data 可写性)必须能就地声明,
    否则只能去改代码迎合规则, 那是让规则比问题更重要。"""
    try:
        fp = _SRC_CACHE.get(path)
        if fp is None:
            with open(path, encoding="utf-8", errors="replace") as f:
                fp = _SRC_CACHE[path] = f.readlines()
        for i in range(max(0, int(line) - 2), min(len(fp), int(line) + 1)):
            t = fp[i]
            if "guard-allow" in t and rule in t:
                return True
    except Exception:
        return False
    return False


def emit(rule, severity, file, line, message, fix="", evidence=""):
    if line and _line_has_allow(str(file), int(line), rule):
        return
    FINDINGS.append({
        "rule": rule,
        "severity": severity,
        "file": str(file),
        "line": int(line or 0),
        "message": message,
        "evidence": evidence[:600],
        "fix": fix,
    })


def iter_files(repo, exts):
    repo = Path(repo)
    for p in repo.rglob("*"):
        if not p.is_file():
            continue
        if any(part in SKIP_DIRS for part in p.parts):
            continue
        if p.suffix.lower() in exts:
            try:
                if p.stat().st_size > 8 * 1024 * 1024:
                    continue
            except OSError:
                continue
            yield p


# ---------------- Python AST checks ----------------

class PyGuard(ast.NodeVisitor):
    def __init__(self, path, text):
        self.path = path
        self.text = text
        self.module_globals = set()
        self.top_defs = Counter()
        self.top_assigns = Counter()
        self.top_assign_lines = {}
        self.in_top = True
        self._scope = []

    def visit_Module(self, node):
        for stmt in node.body:
            if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                self.module_globals.add(stmt.name)
            elif isinstance(stmt, ast.Assign):
                for t in stmt.targets:
                    if isinstance(t, ast.Name):
                        self.module_globals.add(t.id)
            elif isinstance(stmt, (ast.Import, ast.ImportFrom)):
                for a in stmt.names:
                    self.module_globals.add(a.asname or a.name.split(".")[0])
        self.generic_visit(node)

    def visit_FunctionDef(self, node):
        self._check_top_def(node)
        self._check_func_scope(node)
        self._check_func_rules(node)
        self._scope.append(node.name)
        self.generic_visit(node)
        self._scope.pop()

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_ClassDef(self, node):
        self._check_top_def(node)
        self._scope.append(node.name)
        self.generic_visit(node)
        self._scope.pop()

    def _check_top_def(self, node):
        # 只有"同一作用域内重名"才是冲突。不同类各有一个 __init__、
        # 不同测试段各有一个局部类名, 都是正常写法, 不能一律判重。
        key = (tuple(self._scope), node.name)
        self.top_defs[key] += 1
        if self.top_defs[key] == 2:
            where = ".".join(self._scope) or "模块顶层"
            emit("PY_DUP_TOP_DEF", "FAIL", self.path, node.lineno,
                 f"{where} 内重复定义 {node.name}，后者会静默覆盖前者",
                 "改名或删除重复定义；如果是有意条件定义，放到 if 分支里")

    def visit_Assign(self, node):
        # 只读属性赋值：data.image_data = raw
        for t in node.targets:
            if isinstance(t, ast.Attribute) and t.attr in ("image_data",):
                recv = t.value
                if isinstance(recv, ast.Name) and recv.id in ("self", "cls"):
                    continue   # 普通 Python 对象自己的字段, 不是 Unity 的只读属性
                emit("PY_READONLY_IMAGE_DATA", "FAIL", self.path, node.lineno,
                     f"对只读属性 .{t.attr} 赋值，真实 UnityPy 会抛 AttributeError 并被吞",
                     "不要赋值 image_data；直接把 _stream_bytes 返回的 raw 传给解码/fallback")
            if isinstance(t, ast.Name):
                # 顶层重复赋值检查已移除: scan_python_file 不给节点挂 parent,
                # 原来的 hasattr 判断恒为 False, 这段从写下来那天起就没执行过。
                pass
        # 音频白名单混入 .bin
        if isinstance(node.value, (ast.Tuple, ast.List, ast.Set)):
            vals = [e.value for e in node.value.elts if isinstance(e, ast.Constant) and isinstance(e.value, str)]
            audio_ext = {".ogg", ".wav", ".mp3", ".m4a", ".aac", ".flac", ".opus", ".fsb"}
            if ".bin" in vals and len(set(vals) & audio_ext) >= 2:
                emit("PY_AUDIO_BIN", "FAIL", self.path, node.lineno,
                     "音频扩展名白名单包含 .bin，会把大纹理 .bin 当音频",
                     "移除 .bin，改用 magic（OggS/RIFF/ID3/fLaC/FSB5）判断音频", repr(vals))
        self.generic_visit(node)

    def visit_Dict(self, node):
        seen = {}
        for key in node.keys:
            if key is None:  # **kwargs 展开
                continue
            if isinstance(key, ast.Constant) and isinstance(key.value, (str, int, float, bytes)):
                k = (type(key.value).__name__, key.value)
                if k in seen:
                    emit("PY_DUP_DICT_KEY", "FAIL", self.path, key.lineno,
                         f"字典重复键 {key.value!r}（首次在第 {seen[k]} 行），后者静默覆盖",
                         "去重并确认保留的是正确映射（尤其纹理格式表/统计表）")
                else:
                    seen[k] = key.lineno
        self.generic_visit(node)

    def visit_ExceptHandler(self, node):
        is_broad = node.type is None
        if isinstance(node.type, ast.Name) and node.type.id in ("Exception", "BaseException"):
            is_broad = True
        if isinstance(node.type, ast.Tuple):
            names = [e.id for e in node.type.elts if isinstance(e, ast.Name)]
            if any(n in ("Exception", "BaseException") for n in names):
                is_broad = True
        if is_broad:
            body = node.body
            has_raise = any(isinstance(s, ast.Raise) for s in ast.walk(node))
            has_log = False
            for n in ast.walk(node):
                if isinstance(n, ast.Call):
                    fn = n.func
                    name = fn.id if isinstance(fn, ast.Name) else (fn.attr if isinstance(fn, ast.Attribute) else "")
                    if name.lower() in ("_log", "log", "print", "warn", "warning", "error", "exception", "traceback"):
                        has_log = True
            only_silent = all(
                isinstance(s, ast.Pass) or
                (isinstance(s, ast.Return) and (s.value is None or (isinstance(s.value, ast.Constant) and s.value.value is None))) or
                (isinstance(s, ast.Assign) and isinstance(s.value, ast.Constant) and s.value.value is None)
                for s in body
            )
            only_continue = all(isinstance(s, (ast.Continue, ast.Break)) for s in body)
            if node.type is None and not has_raise:
                emit("PY_BARE_EXCEPT", "FAIL", self.path, node.lineno,
                     "裸 except 会吞掉 KeyboardInterrupt/SystemExit/编程错误",
                     "改为 except Exception as e，并记录类型/堆栈")
            elif only_silent and not has_raise and not has_log:
                emit("PY_SILENT_EXCEPT", "FAIL", self.path, node.lineno,
                     "宽泛 except 静默把异常变成 None/Pass，根因会丢失（典型：image_data 赋值失败伪装成缺流）",
                     "记录异常类型并分类；不要用同一个 except 吞掉 AttributeError/ImportError/FileNotFoundError")
            elif only_continue and not has_log:
                emit("PY_SILENT_CONTINUE", "WARN", self.path, node.lineno,
                     "宽泛 except 只 continue，可能静默跳过坏对象",
                     "至少计数并记录一次原因")
        self.generic_visit(node)

    def _check_func_scope(self, node):
        if not ("save_png" in node.name or node.name in ("_save_png_job",)):
            return
        args = {a.arg for a in node.args.args + node.args.kwonlyargs + node.args.posonlyargs}
        if node.args.vararg: args.add(node.args.vararg.arg)
        if node.args.kwarg: args.add(node.args.kwarg.arg)
        assigned = set()
        for n in ast.walk(node):
            if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store):
                assigned.add(n.id)
        for n in ast.walk(node):
            if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load) and n.id in ("T_STAT", "_t"):
                if n.id not in args and n.id not in assigned and n.id not in self.module_globals:
                    emit("PY_THREAD_LOCAL_LEAK", "FAIL", self.path, n.lineno,
                         f"线程池函数 {node.name} 引用了外层局部变量 {n.id}，运行时会 NameError 且可能被 except 吞掉",
                         f"把 {n.id} 作为参数传入，或改用线程安全统计对象/锁")

    def _check_func_rules(self, node):
        src = ast.get_source_segment(self.text, node) or ""
        if node.name == "_register_ress":
            if "low in cabs" in src and "already" not in src:
                emit("PY_REGISTER_NO_ALREADY_COUNT", "WARN", self.path, node.lineno,
                     "_register_ress 对已存在 cab 直接 continue，没有 already 计数，日志会把“已注册”误报成“未发现”",
                     "统计 added/already/cabs_not_dict/listdir_failed，日志分别输出")
            if "isinstance(cabs, dict)" in src and "cabs_not_dict" not in src:
                emit("PY_REGISTER_SILENT_RETURN0", "WARN", self.path, node.lineno,
                     "env.cabs 非 dict 时直接 return 0，外部无法区分“没有文件”和“cabs 结构不对”",
                     "记录原因，不要用返回 0 代表所有情况")
        if node.name == "_stream_bytes":
            if "get_cab" in src and ".lower()" not in src.split("get_cab", 1)[1][:160]:
                emit("PY_CAB_CASE_ASSUME", "WARN", self.path, node.lineno,
                     "_stream_bytes 用原始 basename 调 get_cab，依赖 UnityPy simplify_name 做大小写归一；注册端是小写，需确认一致",
                     "查询前统一 .lower()，或注册端同时保留原始/小写 key")
            if "get_resource_data" in src and "_log" not in src:
                emit("PY_STREAM_NO_HIT_LOG", "WARN", self.path, node.lineno,
                     "_stream_bytes 没有命中层日志，真包出错时无法区分官方/cab/磁盘哪层失败",
                     "前 3 次命中/失败打印 cand、cab 类型、offset/size、实际字节数")
        if ("scene_glb" in node.name or "_scene" in node.name) and "renderer" not in src.lower():
            emit("PY_SCENE_NO_RENDERER_FILTER", "WARN", self.path, node.lineno,
                 "场景合并函数未出现 renderer 过滤，可能把无 renderer 的孤立 Mesh 混进 scene_glb",
                 "只合并带 Renderer/Transform 的分件；孤立 Mesh 单独归类")


def scan_python_file(path):
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except Exception as e:
        emit("PY_READ_FAIL", "FAIL", path, 0, f"读取失败 {e!r}")
        return
    try:
        tree = ast.parse(text, filename=str(path))
    except SyntaxError as e:
        emit("PY_SYNTAX", "FAIL", path, e.lineno or 0, f"语法错误: {e.msg}")
        return
    # 给节点补 parent 简化顶层赋值判断（可选）
    PyGuard(path, text).visit(tree)

    # 轻量正则：zip 解压穿越风险
    for i, line in enumerate(text.splitlines(), 1):
        if "extractall(" in line and "safe" not in line.lower() and "commonpath" not in line.lower():
            emit("PY_ZIP_EXTRACTALL", "WARN", path, i,
                 "直接 extractall 可能被包内 ../ 路径穿越写到外部目录",
                 "逐条校验 zip entry 名称，拒绝绝对路径/../，只保留 basename 到临时目录")


# ---------------- Java / JS / HTML checks ----------------

def scan_java_file(path):
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    for i, line in enumerate(lines):
        s = line.strip()
        if "@JavascriptInterface" in s:
            rest = s.split("@JavascriptInterface", 1)[1].strip()
            if not rest:
                j = i + 1
                while j < len(lines):
                    t = lines[j].strip()
                    if not t or t.startswith("//") or t.startswith("@"):
                        j += 1
                        continue
                    break
                decl = lines[j].strip() if j < len(lines) else ""
                ln = j + 1 if j < len(lines) else i + 1
            else:
                decl, ln = rest, i + 1
            if not decl.startswith("public"):
                emit("JAVA_JSINTERFACE_NOT_PUBLIC", "FAIL", path, ln,
                     f"@JavascriptInterface 后紧跟的不是 public 方法: {decl[:80]}",
                     "注解必须挂在 public 方法上；私有辅助函数不要加 @JavascriptInterface")
        if ("Toast.makeText" in line or re.search(r"\btoast\s*\(", line)) and CJK_RE.search(line) and "L(" not in line:
            emit("JAVA_HARDCODED_TOAST", "FAIL", path, i + 1,
                 "壳 Toast 硬编码中文，英文界面会漏中文",
                 "统一走 L(zh, en)，并检查所有 Toast 调用")


def scan_js_file(path):
    # 第三方库与压缩产物不做 let/const 重名检查: 这条规则是纯正则, 做不到作用域分析,
    # 而 minified 代码里短变量名在不同函数间重复是压缩器的常规操作, 扫了只是刷屏。
    _p = str(path).replace("\\", "/")
    if "/vendor/" in _p or _p.endswith(".min.js"):
        return
    text = path.read_text(encoding="utf-8", errors="replace")
    lines = text.splitlines()
    decls = Counter()
    decl_lines = {}
    for i, line in enumerate(lines, 1):
        for m in re.finditer(r"\b(?:let|const)\s+([A-Za-z_$][\w$]*)", line):
            name = m.group(1)
            decls[name] += 1
            decl_lines.setdefault(name, i)
        if "成功" in line and "success" in line:
            emit("JS_SUCCESS_BOOL_AS_COUNT", "WARN", path, i,
                 "成功计数附近出现 success，确认不是把布尔 success:true 当数量渲染",
                 "接口布尔用 ok/accepted；计数用 success_count/failed_count，前端 Number() 兜底")
    for name, c in decls.items():
        if c > 1:
            emit("JS_DUP_DECL", "WARN", path, decl_lines[name],
                 f"同一文件 let/const 重复声明 {name} × {c}（可能作用域不同，需确认）",
                 "去重或确认不是死代码/遮蔽")


# ---------------- selfcheck fake-green checks ----------------

def scan_selfcheck(path):
    if not path or not Path(path).exists():
        emit("SELFCHECK_MISSING", "WARN", path or "selfcheck.py", 0,
             "未找到 selfcheck.py，无法检查假绿 mock")
        return
    text = Path(path).read_text(encoding="utf-8", errors="replace")
    if "_FakeTex" in text and ("贴图" in text or "Texture" in text):
        emit("SELFCHECK_FAKE_TEX", "FAIL", path, 0,
             "自检里 _FakeTex 直接返回现成 PIL 图，绕过“从 Unity 对象取字节/真实解码”",
             "贴图全链必须走真实 Texture2D/Texture2DConverter/texture2ddecoder；mock 只能测分支不能标 PASS")
    if not re.search(r"(UnityPy\.export\.Texture2DConverter|Texture2DConverter|texture2ddecoder|texture2ddecoder\.decode)", text):
        emit("SELFCHECK_NO_REAL_DECODER", "FAIL", path, 0,
             "自检没有引用真实 UnityPy Texture2DConverter/texture2ddecoder，无法证明贴图真能解",
             "增加真实 import + 真实 BC1/RGBA32/ETC2/ASTC 解码断言；缺依赖直接 FAIL，不要 SKIP 成绿")
    if "汇总:" not in text and "PASS=" not in text:
        emit("SELFCHECK_NO_SUMMARY", "WARN", path, 0, "自检未发现汇总输出格式")


# ---------------- version / APK checks ----------------

def extract_versions(repo):
    files = []
    for name in ("VERSION", "version.txt", "AndroidManifest.xml", "build.gradle", "build.gradle.kts", "build.sh", "patch_build.py"):
        p = Path(repo) / name
        if p.exists():
            files.append(p)
    found = []
    for p in files:
        text = p.read_text(encoding="utf-8", errors="replace")
        for i, line in enumerate(text.splitlines(), 1):
            for pat in (
                r'android:versionName\s*=\s*["\']([^"\']+)["\']',
                r'versionName\s*[:=]\s*["\']([^"\']+)["\']',
                r'VERSION\s*[:=]\s*["\']([^"\']+)["\']',
                r'\bVER\s*[:=]\s*["\']?([0-9]+\.[0-9]+\.[0-9]+[^\s"\']*)',
            ):
                for m in re.finditer(pat, line, re.I):
                    found.append((p, i, m.group(1)))
    return found


def scan_versions(repo, apk=None):
    vf = Path(repo) / "VERSION"
    expected = None
    if vf.exists():
        expected = vf.read_text(encoding="utf-8", errors="replace").strip().splitlines()[0].strip()
    found = extract_versions(repo)
    if expected:
        for p, ln, v in found:
            if v != expected:
                emit("VER_MISMATCH", "FAIL", p, ln,
                     f"版本号不一致：VERSION={expected!r}，此处={v!r}",
                     "versionName/versionCode/VER/文件名/GitHub tag 全部对齐后再出包")
    else:
        vals = {v for _, _, v in found}
        if len(vals) > 1:
            emit("VER_AMBIGUOUS", "WARN", repo, 0,
                 f"未找到 VERSION 文件，且多处版本号不一致: {sorted(vals)}",
                 "增加 VERSION 单一来源")
    if apk and expected:
        name = Path(apk).name
        if expected not in name:
            emit("VER_APK_FILENAME", "FAIL", apk, 0,
                 f"APK 文件名 {name} 不包含版本 {expected}",
                 "安装包文件名带版本号，避免和 Release 对不上")


def scan_apk(apk, expected_md5=None, expected_size=None, repo=None):
    p = Path(apk)
    if not p.exists():
        emit("APK_MISSING", "FAIL", apk, 0, "APK 文件不存在")
        return
    data = p.read_bytes()
    md5 = hashlib.md5(data).hexdigest()
    size = len(data)
    emit("APK_FINGERPRINT", "INFO", apk, 0, f"APK md5={md5} size={size}")
    if expected_md5 and md5 != expected_md5.lower():
        emit("APK_MD5_MISMATCH", "FAIL", apk, 0,
             f"APK md5 不匹配: 实际 {md5}, 期望 {expected_md5}")
    if expected_size and int(expected_size) != size:
        emit("APK_SIZE_MISMATCH", "FAIL", apk, 0,
             f"APK 大小不匹配: 实际 {size}, 期望 {expected_size}")
    try:
        z = zipfile.ZipFile(p)
        names = z.namelist()
        libs = ["lib/arm64-v8a/libpy314.so", "lib/arm64-v8a/libffmpeg.so",
                "lib/arm64-v8a/libvgmstream_cli.so", "lib/arm64-v8a/libtexdec.so"]
        for lib in libs:
            if lib not in names:
                emit("APK_LIB_MISSING", "FAIL", apk, 0, f"APK 缺少 {lib}", "检查 NDK/jniLibs 打包")
        # 包内 py 源码与仓库一致性
        if repo:
            repo_by_name = {}
            for q in iter_files(repo, {".py"}):
                repo_by_name.setdefault(q.name, []).append(q)
            checked = 0
            for n in names:
                bn = os.path.basename(n)
                if bn in ("selfcheck.py", "worker.py", "main.py") and bn in repo_by_name:
                    try:
                        zdata = z.read(n)
                    except Exception:
                        continue
                    for q in repo_by_name[bn][:1]:
                        ldata = q.read_bytes()
                        checked += 1
                        if hashlib.sha256(zdata).hexdigest() != hashlib.sha256(ldata).hexdigest():
                            emit("APK_SOURCE_MISMATCH", "FAIL", apk, 0,
                                 f"包内 {n} 与仓库 {q} 内容不一致（包不是当前源码打的）",
                                 "重新出包或同步源码；Release Notes 标明 commit")
            # 本项目把 python 后端塞在 assets/runtime.zip 里, 顶层根本没有 .py,
            # 不展开就永远 UNCHECKED —— 那这条一致性检查等于没有。
            if checked == 0 and "assets/runtime.zip" in names:
                try:
                    with zipfile.ZipFile(io.BytesIO(z.read("assets/runtime.zip"))) as rz:
                        for n in rz.namelist():
                            bn = os.path.basename(n)
                            if bn.endswith(".py") and bn in repo_by_name:
                                zd = rz.read(n)
                                q = repo_by_name[bn][0]
                                checked += 1
                                if hashlib.sha256(zd).hexdigest() != hashlib.sha256(
                                        q.read_bytes()).hexdigest():
                                    emit("APK_SOURCE_MISMATCH", "FAIL", apk, 0,
                                         f"runtime.zip 内 {bn} 与仓库 {q} 不一致（包不是当前源码打的）",
                                         "重新出包或同步源码；Release Notes 标明 commit")
                except Exception as e:
                    emit("APK_ZIP_READ", "FAIL", apk, 0, f"assets/runtime.zip 读取失败 {e!r}")
            if checked == 0:
                emit("APK_SOURCE_UNCHECKED", "WARN", apk, 0,
                     "APK 内未找到可对照的 .py（含 assets/runtime.zip），无法确认包与源码一致")
    except Exception as e:
        emit("APK_ZIP_READ", "FAIL", apk, 0, f"APK zip 读取失败 {e!r}")


# ---------------- dynamic import ----------------

_ELF_ARCH = {0x03: "x86", 0x28: "arm", 0x3E: "x86_64", 0xB7: "aarch64"}


def _elf_arch(root):
    """从 pyroot 里随便找一个 .so 读 ELF 头, 判断这套运行时是什么架构。

    跨架构跑动态导入没有意义: x86 CI 上 import aarch64 的 PIL 一定 ImportError,
    那报出来的 FAIL 是环境造成的假警报, 会把真问题淹掉。"""
    root = Path(root)
    for p in root.rglob("*.so"):
        try:
            with open(p, "rb") as f:
                hdr = f.read(20)
            if hdr[:4] != b"\x7fELF" or len(hdr) < 20:
                continue
            e_machine = hdr[18] | (hdr[19] << 8)
            return _ELF_ARCH.get(e_machine, "")
        except OSError:
            continue
    return ""


def run_dynamic(repo, pyroot=None, python_cmd=None, timeout=40):
    if pyroot:
        _pa = _elf_arch(pyroot)
        _cur = platform.machine().lower()
        _norm = lambda x: "aarch64" if x in ("aarch64", "arm64") else (
            "x86_64" if x in ("x86_64", "amd64") else x)
        if _pa and _norm(_pa) != _norm(_cur):
            emit("DYN_SKIP_ARCH", "SKIP", "dynamic", 0,
                 f"pyroot 是 {_pa}, 当前机器是 {_cur}: 跨架构不跑动态导入",
                 "在设备或同架构环境下执行 ——strict")
            print(f"[WARN] 动态导入检查已跳过: pyroot={_pa} 本机={_cur}"
                  f" —— 跨架构时这条检查等于不存在, 别当成已通过", file=sys.stderr)
            return
    cmd = python_cmd or sys.executable
    env = os.environ.copy()
    if pyroot:
        pyroot = Path(pyroot)
        cands = [pyroot, pyroot / "lib", pyroot / "lib" / "python3.14",
                 pyroot / "lib" / "python3.14" / "site-packages",
                 pyroot / "lib" / "python3.14" / "lib-dynload",
                 pyroot / "lib" / "python314.zip"]
        pp = [str(c) for c in cands if c.exists()]
        if pp:
            env["PYTHONPATH"] = os.pathsep.join(pp + ([env["PYTHONPATH"]] if env.get("PYTHONPATH") else []))
    # 动态检查走"真实启动路径": 先 import 后端(它会注入 fmod_toolkit 空壳、
    # 给 astc_encoder 补 archspec 替身), 再要求真解一张 RGBA32。
    # 只写 `import UnityPy` 的话, 真机上缺 fmod_toolkit 会直接假红。
    backend = Path(repo) / "img_tool"
    code = r'''
import sys
sys.path.insert(0, __BK__)
try:
    import unity_img_tool as _U          # 触发 patch_fmod / patch_astc
    import UnityPy.export.Texture2DConverter as _C
    _im = _C.parse_image_data(bytes(bytearray(range(64))), 4, 4, 4, (0, 0, 0, 0), 0, None, True)
    assert _im.size == (4, 4), _im.size
    print("DECODE_OK")
except Exception as e:
    print("IMPORT_UNITYPY_FAIL:" + repr(e))
    raise
try:
    import texture2ddecoder
    print("T2D_OK")
except Exception as e:
    print("T2D_WARN:" + repr(e))
'''.replace("__BK__", repr(str(backend)))
    try:
        # -s: 不加载 user site-packages。否则机器上碰巧装了 archspec/UnityPy 的话,
        # 缺依赖也能"导入成功", 这条检查就白做了 —— 真机上 pyroot 是唯一来源。
        r = subprocess.run([cmd, "-s", "-c", code], env=env, capture_output=True, text=True, timeout=timeout)
    except Exception as e:
        emit("DYN_RUN_FAIL", "FAIL", "dynamic", 0, f"动态导入命令执行失败 {e!r}")
        return
    out = (r.stdout or "") + "\n" + (r.stderr or "")
    if r.returncode != 0:
        emit("DYN_IMPORT_FAIL", "FAIL", "dynamic", 0,
             "UnityPy.export.Texture2DConverter 真实导入失败（典型：缺 archspec/astc_encoder）",
             "把 archspec 打入 pyroot，或改 texture2ddecoder/延迟导入；自检必须在同一环境真 import", out[-400:])
    elif "T2D_WARN" in out:
        emit("DYN_T2D_WARN", "WARN", "dynamic", 0,
             "texture2ddecoder 未安装或导入失败；确认是否已用 libtexdec 替代", evidence=out[-300:])


# ---------------- main ----------------

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", default=".")
    ap.add_argument("--apk")
    ap.add_argument("--expected-md5")
    ap.add_argument("--expected-size", type=int)
    ap.add_argument("--selfcheck-py")
    ap.add_argument("--pyroot")
    ap.add_argument("--python-cmd")
    ap.add_argument("--dynamic", action="store_true", help="真实 import UnityPy.export.Texture2DConverter")
    ap.add_argument("--strict", action="store_true", help="有 FAIL 退出码 1")
    ap.add_argument("--fail-on-warn", action="store_true")
    ap.add_argument("--json")
    ap.add_argument("--baseline", help="存量基线 json；只对基线之外的新问题判 FAIL")
    ap.add_argument("--update-baseline", action="store_true", help="把当前结果写成基线")
    args = ap.parse_args()

    repo = Path(args.repo).resolve()
    if not repo.exists():
        print(f"repo 不存在: {repo}", file=sys.stderr)
        sys.exit(2)

    # Python
    for p in iter_files(repo, {".py"}):
        scan_python_file(p)

    # Java
    for p in iter_files(repo, {".java"}):
        scan_java_file(p)

    # JS/HTML
    for p in iter_files(repo, {".js", ".html", ".htm"}):
        scan_js_file(p)

    # 自检假绿
    sc = Path(args.selfcheck_py) if args.selfcheck_py else None
    if sc is not None and not sc.exists():
        # 相对 repo 找不到就按文件名在仓库里搜(selfcheck 实际在 img_tool/ 下)
        cands = list(repo.rglob(sc.name))
        if cands:
            sc = cands[0]
    if sc is None:
        cands = list(repo.rglob("selfcheck.py"))
        sc = cands[0] if cands else None
    scan_selfcheck(sc)

    # 版本一致性
    scan_versions(repo, args.apk)

    # APK
    if args.apk:
        scan_apk(args.apk, args.expected_md5, args.expected_size, repo)

    # 动态 import
    if args.dynamic:
        run_dynamic(repo, args.pyroot, args.python_cmd)

    # 存量基线: 历史欠账不阻断, 但新增同类问题必须阻断。
    base_n = 0
    if args.baseline:
        bp = Path(args.baseline)
        bkey = lambda f: "%s|%s|%s" % (
            f["rule"],
            os.path.relpath(str(Path(f["file"]).resolve()), str(repo))
            if os.path.isabs(str(Path(f["file"]).resolve())) else str(f["file"]),
            f["message"][:80])
        if args.update_baseline:
            cur = Counter(bkey(f) for f in FINDINGS if f["severity"] in ("FAIL", "WARN"))
            bp.parent.mkdir(parents=True, exist_ok=True)
            bp.write_text(json.dumps(dict(cur), ensure_ascii=False, indent=2, sort_keys=True),
                          encoding="utf-8")
            print(f"[基线] 写入 {sum(cur.values())} 条 / {len(cur)} 类 -> {bp}")
        elif bp.exists():
            base = Counter(json.loads(bp.read_text(encoding="utf-8")))
            seen = Counter()
            for f in FINDINGS:
                if f["severity"] not in ("FAIL", "WARN"):
                    continue
                k = bkey(f)
                seen[k] += 1
                if seen[k] <= base.get(k, 0):
                    f["baseline"] = True
                    base_n += 1
        else:
            print(f"[基线] {bp} 不存在, 全部按新增处理(可先跑 --update-baseline)")

    # 输出
    order = {"FAIL": 0, "WARN": 1, "SKIP": 2, "INFO": 3}
    FINDINGS.sort(key=lambda x: (order.get(x["severity"], 9), x["file"], x["line"]))
    for f in FINDINGS:
        loc = f"{f['file']}:{f['line']}" if f["line"] else f["file"]
        ev = f" | {f['evidence']}" if f["evidence"] else ""
        tag = f["severity"] + ("·存量" if f.get("baseline") else "")
        print(f"[{tag}] {f['rule']} {loc} · {f['message']}{ev}")
        if f["fix"] and f["severity"] in ("FAIL", "WARN"):
            print(f"        fix: {f['fix']}")

    counts = Counter(f["severity"] for f in FINDINGS)
    new_fail = len([f for f in FINDINGS
                    if f["severity"] == "FAIL" and not f.get("baseline")])
    print("\n===== SUMMARY =====")
    print(f"FAIL={new_fail}(新增) 存量={base_n} WARN={counts['WARN']} "
          f"FAIL总={counts['FAIL']} SKIP={counts['SKIP']} INFO={counts['INFO']}")

    if args.json:
        Path(args.json).write_text(json.dumps({
            "counts": dict(counts),
            "new_fail": new_fail,
            "baseline_hits": base_n,
            "findings": FINDINGS,
        }, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"JSON -> {args.json}")

    bad = new_fail > 0 or (args.fail_on_warn and counts["WARN"] > 0)
    if args.strict and bad:
        sys.exit(1)


if __name__ == "__main__":
    main()