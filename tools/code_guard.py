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
import subprocess, shutil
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
                # 消息不能写死"必抛 AttributeError": UnityPy 1.25.4 实测
                # image_data 可写、property=False, 自检第 40 项白纸黑字写着"可写"。
                # 规则要拦的是"绕过流数据兜底", 不是某个版本的属性只读性。
                emit("PY_READONLY_IMAGE_DATA", "FAIL", self.path, node.lineno,
                     f"直接给 .{t.attr} 赋值会绕过 _stream_bytes 流数据兜底，"
                     "且不同 UnityPy 版本可写性不一致(1.25.4 实测可写、property=False)",
                     "不要赋值 image_data；把 _stream_bytes 返回的 raw 直接传给解码/fallback")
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

    def visit_Call(self, node):
        # setattr 一样能绕过流数据兜底, 只查 ast.Attribute 会漏
        fn = node.func
        fname = fn.id if isinstance(fn, ast.Name) else ""
        if fname == "setattr" and len(node.args) >= 2:
            a1 = node.args[1]
            if isinstance(a1, ast.Constant) and a1.value == "image_data":
                emit("PY_READONLY_IMAGE_DATA", "FAIL", self.path, node.lineno,
                     "setattr(..., 'image_data', ...) 同样绕过 _stream_bytes 流数据兜底",
                     "改用 _stream_bytes 取 raw 直接解码；不要回写对象属性")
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
            # pass; continue 这种混写, 旧判据两个都不成立 -> 直接漏掉。
            # 判据改成"全是 Pass/Continue/Break, 且至少有一个跳转", 让混写也归到 SILENT_CONTINUE。
            only_continue = (all(isinstance(s, (ast.Pass, ast.Continue, ast.Break)) for s in body)
                             and any(isinstance(s, (ast.Continue, ast.Break)) for s in body))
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

    # APK 直解入口只认 isfile: .xapk 拆包与"解压后的 xapk 目录"都会被当场拒掉。
    # 这不是假设 —— beta.33 真栽在这里, 前端"选文件夹"按钮填进去直接被 API 打回。
    if "APK_ACCEPT_EXT" in text and "isfile(" in text and "_apk_entry_ok" not in text:
        _ln = next((i for i, l in enumerate(text.splitlines(), 1) if "isfile(" in l), 0)
        emit("PY_APK_ENTRY_ISFILE", "FAIL", path, _ln,
             "APK 入口用 os.path.isfile 判死, 解压后的 xapk 目录会被直接拒掉",
             "抽出 _apk_entry_ok(a): 目录放行, 文件按扩展名, 不存在/相对路径拒; 路由与自检共用")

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
    dup = [(n, c, decl_lines[n]) for n, c in decls.items() if c > 1]
    if dup:
        # 每个文件只报一条: 这条规则纯正则、不做作用域分析, 逐变量报会让 baseline
        # 随一次无关改动整片失效(变量名从 ×21 变 ×22, key 就变了)。
        # message 固定, 变量明细放 evidence, baseline 才能稳定生效。
        first = min(dup, key=lambda x: x[2])
        emit("JS_DUP_DECL", "WARN", path, first[2],
             "同一文件存在 let/const 重复声明（纯正则无作用域分析，需人工确认）",
             "优先给巨型内联脚本做作用域化拆分；新增的非 vendor 文件不允许出现",
             ", ".join(f"{n}×{c}" for n, c, _ in sorted(dup)[:12])
             + (" …" if len(dup) > 12 else ""))


def scan_frontend(repo):
    """前端文案与后端能力对不上, 是用户直接受害的那类 bug。

    后端早就自动拆 .xapk, 界面却写"解压后那种", 等于教用户先手动解压一遍。
    这类错误纯靠人眼是很难发现的 —— 因为两边单看都没错。
    """
    root = Path(repo)
    for hp in list(root.rglob("index.html")):
        sp = str(hp).replace("\\", "/")
        if "/build/" in sp or "/node_modules/" in sp:
            continue
        try:
            text = hp.read_text(encoding="utf-8", errors="replace")
        except Exception as _re:
            print(f"[警告] 读不动前端文件 {hp}: {_re!r}", file=sys.stderr)
            continue
        if ".xapk" not in text.lower():
            continue
        # 先把否定式表述剥掉: "不用先解压""无需解压"本身就是在明确"不必解压",
        # 直接 find("先解压") 会把它当成误导文案 —— 规则误报一次就没人信了。
        _scan = re.sub(r"(不(用|需|必|要)?|无(需|须)|免)(先)?解压(一遍|包)?", "", text)
        bad_copy = ("解压后那种", "先解压", "手动解压", "自行解压")
        for b in bad_copy:
            idx = _scan.find(b)
            if idx >= 0:
                ln = _scan[:idx].count("\n") + 1
                emit("UI_XAPK_MISLEADING_COPY", "FAIL", hp, ln,
                     f"文案出现「{b}」, 但后端支持 .xapk/.apks/.aab 整包自动拆包",
                     "删掉教人解压的说法, 主按钮文案直接写 .xapk/.apks/.aab")
                break
        m = re.search(r'onclick="apkPick\(\)"[^>]*>([^<]*)<', text)
        if m and ".xapk" not in m.group(1).lower():
            ln = text[:m.start()].count("\n") + 1
            emit("UI_XAPK_MISLEADING_COPY", "WARN", hp, ln,
                 f"选包主按钮文案「{m.group(1).strip()}」没提 .xapk, 用户会以为要自己解压",
                 "主按钮写全：选包（.apk / .xapk / .apks / .aab）")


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

    # 关键项防删: 这些断言是真事故之后补上去的, 被人"顺手删掉"就静默失效。
    # 缺任何一个都算 FAIL —— 自检本身的覆盖范围也得有门禁看着。
    must = {
        "_apk_entry_ok": "APK 入口准入（目录/.xapk 放行, .txt/不存在/相对路径拒）",
        "XAPK 容器展开": "XAPK 容器展开(含解压目录与折叠)",
        "entry_bad": ".txt 被入口拒的断言",
        "nope.apk": "不存在的路径被入口拒的断言",
        "relative/": "相对路径被入口拒的断言",
        "贴图硬门槛": "贴图硬门槛",
        "兜底注入": "兜底注入",
        "依赖闭包": "依赖闭包",
        # beta.35 补: 这两项是用户点名要的真反例。只查项名不够 ——
        # PLAN 里留个名字、实现被删照样"有"，所以同时钉住实测调用与夹具特征。
        "扫描白名单": "扫描列表只出 .apk/.xapk/.apks/.aab(.zip 不进列表)",
        "_apk_find([_sc])": "扫描白名单的实测调用(防只留 PLAN 不留实现)",
        "多分包探针": "Mod 探针扫全部分包",
        "split_config.arm64_v8a.apk": "多分包夹具(字段只写在 split 里)",
        "_mod_fingerprint": "非 Unity 包必须给引擎/库实证",
        "容器回包": "xapk 进改完还是 xapk(回包往返回归)",
        "APK Sig Block 42": "回包产物必须真有 v2 签名块, 不是只跑通不验",
        "数值定位": "同名文件不许撞名 + 货币类排最前(真机日志出过 core.js 撞名)",
        "网页资源导出": "落盘必须保留 assets/ 前缀(剥掉=回包全落空) + web_dir 回写",
        # beta.45 补: 产物搬进 App 专属目录后, 素材库是唯一入口, 导出是唯一出口。
        "素材库全覆盖": "网页/文本/字体/认不出的产物都要能列出来(以前全被丢掉)",
        "_lib_classify(\"\", \"a.bin\") == \"other\"": ".bin 只进 other, 不许混进音频页",
        "素材导出": "整类/选中导出: 相对结构 + 字节一致 + 重名不覆盖 + 根目录拒收",
        "_export_dest_ok(\"/\") is None": "根目录必须拒收(不然几十个文件糊满 /sdcard)",
        # beta.46 补: 真机截图里素材库只剩一个页签, 用户以为功能被删了。
        "页签宽度": "flex:0 0 auto 的按钮必须显式 width:auto(全局 button 是 100%, 否则一屏只剩一个)",
        "width:100%": "页签宽度这项要能说出病因(全局 button{width:100%})",
    }
    missing = [k for k in must if k not in text]
    if missing:
        emit("SELFCHECK_XAPK_COVERAGE", "FAIL", path, 0,
             "自检缺关键项断言: " + ", ".join(f"{k}({must[k]})" for k in missing),
             "这些项对应真实事故, 只能改不能删; 真要下线请同步改这条规则并说明")


# 环境缺工具导致的 SKIP 不算"检查没跑"。
# 本地/CI 没装 apksigner 时 APK_SIGNER_NO_TOOL 会一直红, 逼人每次 --allow-skip,
# 那个开关一开就把真正的 DYN_SKIP_ARCH 也放过去了 —— 闸门等于没关。
# 只豁免这一类环境项, 且下面会单独打印出来, 不静默吞掉。
SKIP_EXEMPT = {"APK_SIGNER_NO_TOOL"}


# ---------------- version / APK checks ----------------

def extract_versions(repo):
    # 这个项目是手工 ecj+d8+aapt2+apksigner 构建, AndroidManifest.xml 与 build.sh
    # 都在 img_apk/ 子目录里。原来只扫 repo 根, 等于一个版本号都看不到。
    names = {"VERSION", "version.txt", "AndroidManifest.xml", "build.gradle",
             "build.gradle.kts", "build.sh", "patch_build.py", "index.html"}
    files = []
    for p in Path(repo).rglob("*"):
        try:
            if not p.is_file() or p.name not in names:
                continue
        except OSError as _oe:
            print(f"[警告] os.stat 失败 {p}: {_oe!r}", file=sys.stderr)
            continue
        sp = str(p).replace("\\", "/")
        if "/build/" in sp or "/node_modules/" in sp or "/.git/" in sp or "/build_embed/" in sp:
            continue
        files.append(p)
    found = []
    for p in files:
        text = p.read_text(encoding="utf-8", errors="replace")
        for i, line in enumerate(text.splitlines(), 1):
            # 构建脚本里 sed/re.sub 的模式串会把 versionName=... 的写法本身写进文件,
            # 原来连"[^"这种半截正则都被当成版本号, 直接触发 VER_AMBIGUOUS 误报。
            if any(t in line for t in ("sed ", "re.sub", "finditer", "replace(", "s/version")):
                continue
            # <?xml version="1.0"?> 会被 VERSION\s*[:=] 当成版本号(re.I 忽略大小写)
            if "<?xml" in line or "xml version" in line.lower():
                continue
            for pat in (
                r'android:versionName\s*=\s*["\']([^"\']+)["\']',
                r'versionName\s*[:=]\s*["\']([^"\']+)["\']',
                r'VERSION\s*[:=]\s*["\']([^"\']+)["\']',
                r"var\s+APP_VER\s*=\s*'([^']+)'",
                r'\bVER\s*[:=]\s*["\']?([0-9]+\.[0-9]+\.[0-9]+[^\s"\']*)',
            ):
                for m in re.finditer(pat, line, re.I):
                    v = m.group(1)
                    # 版本号必须从数字开头, 排掉正则片段与纯 SDK 数字
                    if not re.match(r"^\d+\.\d+", v):
                        continue
                    found.append((p, i, v))
    return found


def _expected_version(repo):
    """版本号的唯一来源: 有 VERSION 用它, 否则用 AndroidManifest 的 versionName。

    本项目是手工 aapt2 构建, 版本只写在 img_apk/AndroidManifest.xml,
    根目录从来没有 VERSION 文件 —— 原来 expected 恒为 None, 一致性检查等于没开。
    """
    vf = Path(repo) / "VERSION"
    if vf.exists():
        return vf.read_text(encoding="utf-8", errors="replace").strip().splitlines()[0].strip()
    for mf in Path(repo).rglob("AndroidManifest.xml"):
        sp = str(mf).replace("\\", "/")
        if "/build/" in sp or "/.git/" in sp:
            continue
        try:
            m = re.search(r'android:versionName\s*=\s*"([^"]+)"',
                          mf.read_text(encoding="utf-8", errors="replace"))
        except Exception as _e:
            print(f"[警告] 读 manifest 失败 {mf}: {_e!r}", file=sys.stderr)
            continue
        if m:
            return m.group(1)
    return None


def _vc_from_name(vn):
    """versionName -> 期望 versionCode: maj*1e7 + mi*1e5 + pa*1e3 + pre。

    pre: beta/alpha/rc 取序号, 正式版取 999。这条公式 build.sh 里写死过一份,
    两边一旦不同步, 手机上覆盖安装会失败或降级 —— 靠人眼比对是靠不住的。"""
    m = re.match(r"^(\d+)\.(\d+)\.(\d+)(?:-(alpha|beta|rc)\.(\d+))?$", vn or "")
    if not m:
        return None
    maj, mi, pa, ch, num = m.groups()
    pre = 999 if not ch else int(num)
    if ch and not (1 <= pre <= 998):
        return None
    return int(maj) * 10_000_000 + int(mi) * 100_000 + int(pa) * 1_000 + pre


def scan_versioncode(repo):
    for mf in Path(repo).rglob("AndroidManifest.xml"):
        sp = str(mf).replace("\\", "/")
        if "/build/" in sp or "/.git/" in sp:
            continue
        try:
            text = mf.read_text(encoding="utf-8", errors="replace")
        except Exception as _e:
            print(f"[警告] 读 manifest 失败 {mf}: {_e!r}", file=sys.stderr)
            continue
        mv = re.search(r'android:versionName\s*=\s*"([^"]+)"', text)
        mc = re.search(r'android:versionCode\s*=\s*"(\d+)"', text)
        if not (mv and mc):
            continue
        want = _vc_from_name(mv.group(1))
        got = int(mc.group(1))
        if want is None:
            emit("VER_VERSIONCODE_FORMULA", "FAIL", mf, 0,
                 f"versionName {mv.group(1)!r} 不符合 maj.min.pat[-beta.N] 形态, 无法推导 versionCode",
                 "版本号统一成 1.2.0 或 1.2.0-beta.34 这种")
        elif want != got:
            emit("VER_VERSIONCODE_FORMULA", "FAIL", mf, 0,
                 f"versionCode={got}, 按 {mv.group(1)} 应为 {want}",
                 "从 AndroidManifest 的 versionName 重算 versionCode, 别手填")


def scan_versions(repo, apk=None):
    expected = _expected_version(repo)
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
    # 没显式给 --pyroot 时, 自动找仓库里的内置运行时。
    # 不找的话 --dynamic 会拿系统 python 去 import UnityPy —— 在 x86 CI 上必然
    # DYN_IMPORT_FAIL, 把"跨架构跑不了"误报成"代码坏了"; 反过来若本机恰好装了
    # UnityPy, 又会假绿。两种都是错, 必须先判架构。
    if not pyroot:
        for _c in (Path(repo) / "build_embed" / "pyroot",
                   Path(repo).parent / "build_embed" / "pyroot"):
            if _c.is_dir():
                pyroot = str(_c)
                break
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


def scan_apk_signer(apk, expected_sha256):
    """校验 APK 签名证书指纹, 防止误用 debug key 或换了 key 导致无法覆盖安装。"""
    if not expected_sha256:
        return
    want = re.sub(r"[^0-9a-fA-F]", "", expected_sha256).lower()
    if len(want) != 64:
        emit("APK_SIGNER_BADARG", "FAIL", "apk", 0,
             f"--expected-signer-sha256 不是 64 位十六进制: {expected_sha256!r}")
        return
    as_bin = None
    home = os.environ.get("ANDROID_HOME") or os.environ.get("ANDROID_SDK_ROOT") or ""
    if home:
        for bt in sorted((Path(home) / "build-tools").glob("*"), reverse=True):
            c = bt / "apksigner"
            if c.exists():
                as_bin = str(c)
                break
    if not as_bin and shutil.which("apksigner"):
        as_bin = shutil.which("apksigner")
    if not as_bin:
        emit("APK_SIGNER_NO_TOOL", "SKIP", "apk", 0,
             "找不到 apksigner, 无法校验签名证书指纹",
             "设 ANDROID_HOME 指向 SDK, 或把 apksigner 加进 PATH")
        return
    try:
        r = subprocess.run([as_bin, "verify", "--print-certs", str(apk)],
                           capture_output=True, text=True, timeout=120)
    except Exception as e:
        emit("APK_SIGNER_RUN_FAIL", "FAIL", "apk", 0, f"apksigner 执行失败 {e!r}")
        return
    out = (r.stdout or "") + (r.stderr or "")
    m = re.search(r"SHA-256 digest:\s*([0-9a-fA-F:]+)", out)
    if not m:
        emit("APK_SIGNER_UNREADABLE", "FAIL", "apk", 0,
             "apksigner 输出里读不到 SHA-256 指纹", "手动跑 apksigner verify --print-certs 看输出", out[-300:])
        return
    got = re.sub(r"[^0-9a-fA-F]", "", m.group(1)).lower()
    if got != want:
        emit("APK_SIGNER_MISMATCH", "FAIL", "apk", 0,
             f"签名证书 SHA-256 不匹配: 实际 {got}, 期望 {want}",
             "用正式 keystore 重签; 换过 key 的包必须卸载旧版才能装")


# ---------------- main ----------------

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", default=".")
    ap.add_argument("--apk")
    ap.add_argument("--expected-md5")
    ap.add_argument("--expected-size", type=int)
    ap.add_argument("--expected-signer-sha256",
                    help="APK 签名证书 SHA-256 指纹(带不带冒号都行), 不匹配判 FAIL")
    ap.add_argument("--selfcheck-py")
    ap.add_argument("--pyroot")
    ap.add_argument("--python-cmd")
    ap.add_argument("--dynamic", action="store_true", help="真实 import UnityPy.export.Texture2DConverter")
    ap.add_argument("--strict", action="store_true", help="有 FAIL 退出码 1")
    ap.add_argument("--fail-on-warn", action="store_true")
    ap.add_argument("--json")
    ap.add_argument("--baseline", help="存量基线 json；只对基线之外的新问题判 FAIL")
    ap.add_argument("--update-baseline", action="store_true", help="把当前结果写成基线")
    ap.add_argument("--force", action="store_true",
                    help="配合 --update-baseline: 允许基线变大(新增 key 会逐条列出)")
    ap.add_argument("--allow-skip", action="store_true",
                    help="严格模式下允许 SKIP 不算失败(默认 SKIP 也算)")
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

    # 前端文案 vs 后端能力
    scan_frontend(repo)

    # 版本一致性
    scan_versions(repo, args.apk)
    scan_versioncode(repo)

    # APK
    if args.apk:
        scan_apk(args.apk, args.expected_md5, args.expected_size, repo)
        scan_apk_signer(args.apk, args.expected_signer_sha256)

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
            old = Counter()
            if bp.exists():
                try:
                    old = Counter(json.loads(bp.read_text(encoding="utf-8")))
                except Exception as _be:
                    print(f"[基线] 旧基线读不动({_be}), 按空基线处理")
            grew = [(k, cur[k] - old.get(k, 0)) for k in cur if cur[k] > old.get(k, 0)]
            shrank = sum(old.values()) - sum(cur.values())
            # 棘轮: 基线只能降或持平。允许无脑覆盖等于给"顺手洗白"开后门,
            # 新增的问题会一夜之间变成"历史存量", 门禁就废了。
            if grew and not args.force:
                print(f"[基线] 拒绝写入: 有 {len(grew)} 类问题比旧基线更多"
                      f"(总条数 {sum(old.values())} -> {sum(cur.values())})")
                for k, dn in grew[:20]:
                    print(f"        +{dn}  {k}")
                print("        确认这些确实是历史包袱再加 --force; 否则先修掉。")
                sys.exit(3)
            bp.parent.mkdir(parents=True, exist_ok=True)
            bp.write_text(json.dumps(dict(cur), ensure_ascii=False, indent=2, sort_keys=True),
                          encoding="utf-8")
            print(f"[基线] 写入 {sum(cur.values())} 条 / {len(cur)} 类 -> {bp}"
                  + (f" (较旧基线 {shrank:+d} 条)" if old else ""))
            if grew:
                print(f"[基线] --force 放行 {len(grew)} 类增长:")
                for k, dn in grew[:20]:
                    print(f"        +{dn}  {k}")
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
    # "新增"必须按 severity 分开算。原来 --fail-on-warn 用 counts["WARN"] 是全量,
    # 一开就把 51 条历史 WARN 全炸了, 基线机制形同废掉。
    new_fail = len([f for f in FINDINGS
                    if f["severity"] == "FAIL" and not f.get("baseline")])
    new_warn = len([f for f in FINDINGS
                    if f["severity"] == "WARN" and not f.get("baseline")])
    new_skip = len([f for f in FINDINGS
                    if f["severity"] == "SKIP" and f["rule"] not in SKIP_EXEMPT])
    for f in FINDINGS:
        if f["severity"] == "SKIP" and f["rule"] in SKIP_EXEMPT:
            print("[豁免] %s %s · %s (环境缺工具, 不计入严格失败)"
                  % (f["rule"], f["file"], f["message"][:70]))
    print("\n===== SUMMARY =====")
    print(f"FAIL={new_fail}(新增) 存量={base_n} WARN={counts['WARN']}(新增 {new_warn}) "
          f"FAIL总={counts['FAIL']} SKIP={counts['SKIP']} INFO={counts['INFO']}")

    if args.json:
        Path(args.json).write_text(json.dumps({
            "counts": dict(counts),
            "new_fail": new_fail,
            "new_warn": new_warn,
            "new_skip": new_skip,
            "baseline_hits": base_n,
            "findings": FINDINGS,
        }, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"JSON -> {args.json}")

    # 严格模式下 SKIP 也是问题: DYN_SKIP_ARCH 这类"动态检查没跑起来"曾经
    # 让 --dynamic --strict 照样 exit 0 —— 检查压根没执行, 门禁却报通过。
    skip_bad = new_skip > 0 and not args.allow_skip
    bad = new_fail > 0 or (args.fail_on_warn and new_warn > 0) or skip_bad
    if args.strict:
        if new_fail > 0:
            print(f"[严格] {new_fail} 条新增 FAIL")
        if args.fail_on_warn and new_warn > 0:
            print(f"[严格] {new_warn} 条新增 WARN(存量不计)")
        if skip_bad:
            print(f"[严格] {new_skip} 条 SKIP —— 没跑不等于通过, 加 --allow-skip 才放行")
        if bad:
            sys.exit(1)


if __name__ == "__main__":
    main()