#!/usr/bin/env python3
"""一条命令跑出 APK 直解的数字。

需要后端已经在跑（app 打开后内置后端监听 18080，或 Termux 模式 8080）。
脚本只做四件事：可选清空旧输出 → POST /api/apk → 轮询 /api/status → 打印数字。

    # 冷启动口径（先删输出目录，最慢、也最诚实）
    python3 tools/bench_apk.py --apk /storage/emulated/0/Download/Game.apk --clean

    # 复跑口径（保留已有文件，走 skip 快路径，和 README 里 93.4 s 同口径）
    python3 tools/bench_apk.py --apk /storage/emulated/0/Download/Game.apk

    # 机器可读
    python3 tools/bench_apk.py --apk ... --json > bench.json

口径说明写进输出里，不用猜：`cold` / `reuse` 会出现在结果第一行。
"""
import argparse
import json
import os
import shutil
import sys
import time
import urllib.request

DEFAULT_ROOTS = ["/storage/emulated/0", "/sdcard"]


def post(url, payload):
    data = json.dumps(payload).encode()
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def get(url):
    with urllib.request.urlopen(url, timeout=15) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def pick_port(explicit):
    if explicit:
        return explicit
    for p in (18080, 18081, 18082, 18083, 18084, 18085,
              8080, 8081, 8082, 8083, 8084, 8085):
        try:
            st = get("http://127.0.0.1:%d/api/status" % p)
            if st.get("ver"):
                return p
        except Exception:
            continue
    return None


def find_out_root(status):
    root = status.get("root") or ""
    if root and os.path.isdir(root):
        return root
    for r in DEFAULT_ROOTS:
        if os.path.isdir(r):
            return r
    return ""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--apk", required=True, help="设备上的 APK 绝对路径")
    ap.add_argument("--name", default="", help="任务名（输出目录名），默认取 APK 文件名")
    ap.add_argument("--port", type=int, default=0)
    ap.add_argument("--clean", action="store_true", help="先删输出目录，得到冷启动数字")
    ap.add_argument("--json", action="store_true", help="只输出 JSON")
    ap.add_argument("--timeout", type=int, default=7200)
    a = ap.parse_args()

    port = pick_port(a.port)
    if not port:
        print("找不到后端。先把 app 打开（内置后端在 18080-18085），或 Termux 模式启动后端。",
              file=sys.stderr)
        return 2

    st = get("http://127.0.0.1:%d/api/status" % port)
    if st.get("running"):
        print("后端正在跑别的任务，等它结束再来。", file=sys.stderr)
        return 2

    name = a.name or os.path.splitext(os.path.basename(a.apk))[0]
    out_root = find_out_root(st)
    out_dir = os.path.join(out_root, name) if out_root else ""

    if a.clean and out_dir and os.path.isdir(out_dir):
        shutil.rmtree(out_dir, ignore_errors=True)

    basis = "cold" if a.clean else "reuse"
    cfg = {
        "apk": a.apk,
        "name": name,
        "tex": True,
        "sprite": True,
        "audio": True,
        "decode": True,
        "generic": True,
    }

    t0 = time.time()
    r = post("http://127.0.0.1:%d/api/apk" % port, cfg)
    if not r.get("ok"):
        print("启动失败: %s" % r.get("msg"), file=sys.stderr)
        return 3

    last_total = 0
    while True:
        time.sleep(1.0)
        s = get("http://127.0.0.1:%d/api/status" % port)
        total = int(s.get("total") or 0)
        done = int(s.get("processed") or 0)
        if total and total != last_total:
            last_total = total
        if not s.get("running"):
            break
        if time.time() - t0 > a.timeout:
            print("超时 %.0f 秒，后端仍在跑。" % (time.time() - t0), file=sys.stderr)
            return 4

    elapsed = time.time() - t0
    s = get("http://127.0.0.1:%d/api/status" % port)
    result = {
        "basis": basis,
        "apk": a.apk,
        "name": name,
        "out_dir": s.get("out_dir") or out_dir,
        "seconds": round(elapsed, 1),
        "total": int(s.get("total") or 0),
        "ok": int(s.get("ok") or 0),
        "fail": int(s.get("fail") or 0),
        "skip": int(s.get("skip") or 0),
        "audio_ok": int(s.get("aok") or 0),
        "audio_fail": int(s.get("afail") or 0),
        "error": s.get("error") or "",
        "port": port,
        "ver": s.get("ver", ""),
        "env": s.get("env", ""),
    }
    if result["seconds"] > 0:
        result["per_second"] = round(result["total"] / result["seconds"], 2)

    if a.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0

    print("%s · %s v%s (%s)" % (basis, result["name"], result["ver"], result["env"]))
    print("  elapsed   %.1f s" % result["seconds"])
    print("  assets    %d total, %d ok, %d fail, %d skip"
          % (result["total"], result["ok"], result["fail"], result["skip"]))
    print("  audio     %d ok, %d fail" % (result["audio_ok"], result["audio_fail"]))
    if result.get("per_second"):
        print("  rate      %s assets/s" % result["per_second"])
    print("  output    %s" % result["out_dir"])
    if result["error"]:
        print("  error     %s" % result["error"])
    return 0 if not result["error"] else 5


if __name__ == "__main__":
    sys.exit(main())
