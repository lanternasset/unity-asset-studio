#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
冷启动基准: 拉起后端 -> 轮询 /api/status 直到首次可用, 记录毫秒数。

用法:
    python3 tools/bench_start.py                 # 默认 3 次
    python3 tools/bench_start.py --runs 5
    python3 tools/bench_start.py --script ../img_tool/unity_img_tool.py

口径说明(别自己骗自己):
  - 量的是"进程起来 -> HTTP 能应答", 不含 APK 端点/前端页面加载, 也不含手机冷启动的系统开销。
  - 只跟同一台机器上的历史数字比; 跨设备数值没有可比性。
  - --warm 会先跑一次丢弃, 用来区分冷/热(文件缓存)。
"""
import argparse, json, os, subprocess, sys, tempfile, time, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
DEF = os.path.join(os.path.dirname(HERE), "img_tool", "unity_img_tool.py")


def wait_ready(port, proc, deadline):
    url = "http://127.0.0.1:%d/api/status" % port
    while time.time() < deadline:
        if proc.poll() is not None:
            return None
        try:
            with urllib.request.urlopen(url, timeout=0.3) as r:
                if r.status == 200:
                    json.loads(r.read().decode("utf-8"))
                    return True
        except Exception:
            pass
        time.sleep(0.01)
    return False


def one_run(script, home):
    env = dict(os.environ)
    env["HOME"] = home
    env.pop("UAL_VER", None)
    port_file = os.path.join(home, ".ual_port")
    # 上一轮的端口文件必须删掉, 否则会读到已死进程的端口, 表现成"启动失败"
    try:
        os.remove(port_file)
    except OSError:
        pass
    t0 = time.time()
    proc = subprocess.Popen([sys.executable, script], cwd=os.path.dirname(script),
                            env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    port = None
    deadline = t0 + 30
    while time.time() < deadline:
        if os.path.exists(port_file):
            try:
                port = int(open(port_file).read().strip())
                break
            except Exception:
                pass
        if proc.poll() is not None:
            return None
        time.sleep(0.005)
    if port is None:
        proc.kill()
        return None
    ok = wait_ready(port, proc, deadline)
    dt = (time.time() - t0) * 1000.0
    try:
        proc.terminate()
        proc.wait(timeout=5)
    except Exception:
        proc.kill()
    return dt if ok else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--script", default=DEF)
    ap.add_argument("--warm", action="store_true", help="先跑一次丢弃, 结果按热启动口径")
    a = ap.parse_args()
    script = os.path.abspath(a.script)
    if not os.path.exists(script):
        sys.exit("找不到后端脚本: " + script)

    home = tempfile.mkdtemp(prefix="benchhome_")
    print("[bench] backend: %s" % script)
    print("[bench] python  : %s" % sys.version.split()[0])
    if a.warm:
        one_run(script, home)
        print("[bench] warm-up 完成, 以下为热启动")

    vals, bad = [], 0
    for i in range(a.runs):
        ms = one_run(script, home)
        if ms is None:
            bad += 1
            print("  run %d: 启动失败" % (i + 1))
        else:
            vals.append(ms)
            print("  run %d: %.0f ms" % (i + 1, ms))
    if not vals:
        sys.exit("[bench] 没有一次成功")

    vals.sort()
    med = vals[len(vals) // 2]
    print("\n[result] n=%d%s  最快 %.0f ms  中位 %.0f ms  最慢 %.0f ms"
          % (len(vals), ("  失败 %d" % bad) if bad else "", vals[0], med, vals[-1]))
    print("[result] basis=process_start->first_http_200  (%s)"
          % ("warm" if a.warm else "cold"))


if __name__ == "__main__":
    main()
