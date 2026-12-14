#!/usr/bin/env python3
"""出包前的 Java 源码硬检查（不依赖编译，跑在 ECJ 之前）。

只查两类会"编译通过但真机出错"的问题：
1. @JavascriptInterface 挂在非 public 方法上 —— WebView 静默不注入，前端调用 undefined。
2. Toast.makeText 里直接写中文字面量 —— 英文界面仍弹中文，必须走 L(zh, en)。
"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(ROOT, "src")
CJK = re.compile(r"[\u4e00-\u9fff]")


def java_files():
    for base, _, names in os.walk(SRC):
        for n in names:
            if n.endswith(".java"):
                yield os.path.join(base, n)


def strip_comments(s):
    s = re.sub(r"/\*.*?\*/", "", s, flags=re.S)
    s = re.sub(r"//[^\n]*", "", s)
    return s


def match_paren(s, i):
    """s[i] == '('，返回配对 ')' 的下标。"""
    d = 0
    q = ""
    while i < len(s):
        c = s[i]
        if q:
            if c == "\\":
                i += 2
                continue
            if c == q:
                q = ""
        else:
            if c in "\"'":
                q = c
            elif c == "(":
                d += 1
            elif c == ")":
                d -= 1
                if d == 0:
                    return i
        i += 1
    return -1


def main():
    errs = []
    n_js = 0
    for path in java_files():
        raw = open(path, encoding="utf-8").read()
        code = strip_comments(raw)
        rel = os.path.relpath(path, ROOT)

        for m in re.finditer(r"@JavascriptInterface", code):
            n_js += 1
            tail = code[m.end():m.end() + 400].lstrip()
            # 跳过其它注解
            while tail.startswith("@"):
                nl = tail.find("\n")
                tail = tail[nl + 1:].lstrip() if nl >= 0 else ""
            decl = tail.split("{")[0].split(";")[0].strip()
            if not decl.startswith("public"):
                errs.append("%s: @JavascriptInterface 挂在非 public 成员上: %s" % (rel, decl[:90]))

        for m in re.finditer(r"Toast\.makeText\s*\(", code):
            st = m.end() - 1
            en = match_paren(code, st)
            if en < 0:
                continue
            args = code[st:en + 1]
            if CJK.search(args) and "L(" not in args:
                errs.append("%s: Toast.makeText 里有中文硬编码，请走 L(zh, en): %s"
                            % (rel, " ".join(args.split())[:110]))

    if n_js < 10:
        errs.append("只找到 %d 个 @JavascriptInterface（预期 >=10），接口可能被误删" % n_js)

    if errs:
        print("[x] Java 源码检查未通过：")
        for e in errs:
            print("   - " + e)
        return 1
    print("[✓] Java 源码检查: %d 个 JS 接口全在 public 方法上 · Toast 无中文硬编码" % n_js)
    return 0


if __name__ == "__main__":
    sys.exit(main())
