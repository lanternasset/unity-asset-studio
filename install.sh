#!/data/data/com.termux/files/usr/bin/bash
# ============================================================
# Unity Asset Tool — 后端一键安装 / 自检脚本 (Termux)
#
#   用法（推荐）:
#     curl -fsSL https://raw.githubusercontent.com/lanternasset/unity-asset-studio/main/install.sh | bash
#
#   或者先下载再跑（能看到完整输出）:
#     curl -fsSL -o ~/install.sh https://raw.githubusercontent.com/lanternasset/unity-asset-studio/main/install.sh
#     bash ~/install.sh
#
#   可选环境变量:
#     UAL_RAW=<镜像地址>      raw.githubusercontent.com 访问不了时换镜像
#     UAL_PORT=8090           指定后端端口（默认自动挑 8080-8085 里空闲的）
#     UAL_SKIP_PKG=1          跳过 pkg install（依赖已装好时用，快很多）
#     UAL_DEV=1               非 Termux 环境下也继续（仅用于调试）
#
#   重复执行是安全的：已装的包会跳过，后端已在跑就只做健康检查。
# ============================================================
set -uo pipefail

RAW="${UAL_RAW:-https://raw.githubusercontent.com/lanternasset/unity-asset-studio/main}"
PY="$HOME/unity_img_tool.py"
LOG="$HOME/unity_backend.log"
PORTFILE="$HOME/.ual_port"
FAILED=""

say()  { printf '\n\033[1;36m==> %s\033[0m\n' "$*"; }
ok()   { printf '    \033[32m✓\033[0m %s\n' "$*"; }
warn() { printf '    \033[33m!\033[0m %s\n' "$*"; }
die()  { printf '\n\033[31m✗ %s\033[0m\n' "$*"; exit 1; }

# ---------- 0. 环境检查 ----------
say "检查环境"
if [ -n "${PREFIX:-}" ] && case "$PREFIX" in *com.termux*) true ;; *) false ;; esac; then
  ok "Termux 环境 ($PREFIX)"
elif [ "${UAL_DEV:-0}" = "1" ]; then
  warn "非 Termux 环境，UAL_DEV=1 继续（仅调试）"
else
  die "这不是 Termux。请在 F-Droid 版 Termux 里运行本脚本（Google Play 那个版本已停更，不能用）"
fi

command -v python >/dev/null 2>&1 || command -v python3 >/dev/null 2>&1 || \
  die "没有 python。先执行: pkg install -y python"

PY3="$(command -v python3 || command -v python)"
ok "Python: $("$PY3" -V 2>&1)"

if [ -w /storage/emulated/0 ] 2>/dev/null; then
  ok "公共存储可写"
else
  warn "公共存储不可写，运行 termux-setup-storage 并允许授权（后端会自动回退到 ~/storage/shared）"
fi

# ---------- 1. 系统包 ----------
if [ "${UAL_SKIP_PKG:-0}" = "1" ]; then
  warn "UAL_SKIP_PKG=1，跳过 pkg install"
else
  say "安装系统依赖（python / clang / ffmpeg）"
  pkg install -y python 2>&1 | tail -3
  # clang 系用于编译纹理解码内核，失败只影响速度，不影响功能
  if pkg install -y clang lld llvm 2>&1 | tail -2; then ok "clang/llvm"; else warn "clang/llvm 安装失败：只能用纯 Python 解码（慢 90-150 倍）"; fi
  # ffmpeg 只服务「序列帧转视频」
  if pkg install -y ffmpeg 2>&1 | tail -2; then ok "ffmpeg"; else warn "ffmpeg 安装失败：转视频功能不可用"; fi
fi

# ---------- 2. Python 依赖（逐个装，失败不中断） ----------
say "安装 Python 依赖"
pip_need() {
  local pkg="$1"
  if "$PY3" -c "import ${2:-$1}" >/dev/null 2>&1; then
    ok "$pkg 已存在"; return 0
  fi
  if pip install --no-input --disable-pip-version-check "$pkg" >/dev/null 2>&1; then
    ok "$pkg"
  else
    warn "$pkg 安装失败"
    FAILED="$FAILED $pkg"
    return 1
  fi
}

# 硬性依赖：没有就直接退出，装了也没用
pip_need unitypy  || die "unitypy 是地基，装不上无法继续。检查网络后重跑本脚本"
pip_need pillow   || die "pillow 装不上无法继续"
pip_need numpy    || warn "numpy 缺失，部分纹理解码会退回纯 Python"

# 可选：缺了功能降级，不影响主流程
pip_need texture2ddecoder || true
pip_need etcpak           || true
pip_need brotli           || true
pip_need lz4              || true
pip_need tpk_ar           || true
pip_need astc-encoder-py  || true
pip_need fmod_toolkit     || true
pip_need pyfmodex         || true

# ---------- 3. 下载后端 ----------
say "下载后端 unity_img_tool.py"
if curl -fsSL --retry 2 -m 60 -o "$PY.tmp" "$RAW/img_tool/unity_img_tool.py"; then
  if grep -q '^VERSION = ' "$PY.tmp"; then
    mv "$PY.tmp" "$PY"; ok "$PY ($(wc -c < "$PY" | tr -d ' ') 字节)"
  else
    rm -f "$PY.tmp"; die "下载到的文件不像后端源码（缺 VERSION 行），检查 UAL_RAW"
  fi
else
  rm -f "$PY.tmp"
  if [ -f "$PY" ]; then warn "下载失败，沿用已有的 $PY"; else die "下载失败。国内网络可试 UAL_RAW=https://ghproxy.net/https://raw.githubusercontent.com/lanternasset/unity-asset-studio/main bash install.sh"; fi
fi

# ---------- 4. 已在运行则只做健康检查 ----------
probe_ports() {
  "$PY3" - <<'EOF'
import urllib.request, sys
for p in range(8080, 8086):
    try:
        r = urllib.request.urlopen("http://127.0.0.1:%d/api/status" % p, timeout=0.6)
        if r.status == 200:
            print(p); sys.exit(0)
    except Exception:
        pass
sys.exit(1)
EOF
}

if LIVE_PORT="$(probe_ports)"; then
  say "后端已在运行"
  ok "端口 $LIVE_PORT"
  echo "$LIVE_PORT" > "$PORTFILE"
  curl -s -m 3 "http://127.0.0.1:$LIVE_PORT/api/status" | "$PY3" -c 'import sys,json;d=json.load(sys.stdin);print("    版本:",d.get("ver"),"| 输出根:",d.get("root"))' 2>/dev/null
else
  # ---------- 5. 选端口并启动 ----------
  say "启动后端"
  PORT="${UAL_PORT:-}"
  if [ -z "$PORT" ]; then
    PORT="$("$PY3" - <<'EOF'
import socket
for p in range(8080, 8086):
    s = socket.socket()
    try:
        s.bind(("127.0.0.1", p)); s.close(); print(p); break
    except OSError:
        s.close()
EOF
)"
  fi
  [ -n "$PORT" ] || die "8080-8085 全被占用，用 UAL_PORT=其他端口 重试"

  command -v termux-wake-lock >/dev/null 2>&1 && termux-wake-lock
  pkill -f "unity_img_tool.py" 2>/dev/null
  sleep 0.5
  UAL_PORT="$PORT" nohup "$PY3" -u "$PY" >> "$LOG" 2>&1 &
  echo "$PORT" > "$PORTFILE"

  # ---------- 6. 健康检查 ----------
  for i in $(seq 1 20); do
    sleep 0.6
    if curl -sf -m 2 "http://127.0.0.1:$PORT/api/status" >/dev/null 2>&1; then
      ok "后端已启动 · 端口 $PORT"
      break
    fi
    [ "$i" = "20" ] && { warn "20 秒没响应，看日志: tail -30 $LOG"; FAILED="$FAILED backend-start"; }
  done
fi

# ---------- 7. 汇总 ----------
say "完成"
if [ -n "$FAILED" ]; then
  printf '    \033[33m以下部分未成功，不影响主流程：\033[0m\n'
  for f in $FAILED; do printf '      - %s\n' "$f"; done
  printf '    \033[33m需要时单独重试：pip install <包名>\033[0m\n'
else
  printf '    \033[32m全部就绪。打开「Unity 素材导出」App，右上角应显示绿点。\033[0m\n'
fi
printf '\n    后端日志: %s\n    手动重启: bash ~/unity_tool.sh restart\n\n' "$LOG"
