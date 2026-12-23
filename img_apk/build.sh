#!/usr/bin/env bash
# Unity素材导出 —— 壳 APK 构建脚本
# 不依赖 Gradle / NDK，只用 Android SDK 的 build-tools 手工链：
#   ECJ 编译 Java  ->  d8 转 dex  ->  aapt2 编译链接资源  ->  注入 assets  ->  zipalign + apksigner
#
# 用法：
#   ./build.sh                 直接构建（自动下载 ECJ）
#   cp build.env.example build.env && ./build.sh   自定义路径/签名
set -euo pipefail
cd "$(dirname "$0")"

# ---------- 配置：build.env > 环境变量 > 默认值 ----------
for f in build.env ../build.env; do [ -f "$f" ] && . "./$f"; done

SDK="${ANDROID_SDK_ROOT:-${ANDROID_HOME:-$HOME/android-sdk}}"
BT="${BT:-$SDK/build-tools/33.0.3}"
AJ="${AJ:-$SDK/platforms/android-33/android.jar}"
KS="${KS:-keystore/debug.keystore}"
KS_ALIAS="${KS_ALIAS:-androiddebugkey}"
KS_PASS="${KS_PASS:-android}"
KEY_PASS="${KEY_PASS:-android}"
APP_VER="${APP_VER:-1.1.0}"
OUT="${OUT:-UnityAssetStudio_v${APP_VER}.apk}"
ECJ_JAR="${ECJ_JAR:-}"
ECJ_URL="${ECJ_URL:-https://repo1.maven.org/maven2/org/eclipse/jdt/ecj/3.33.0/ecj-3.33.0.jar}"

# ---------- 环境检查 ----------
command -v java >/dev/null || { echo "缺少 java，请先安装 JDK 17+"; exit 1; }
[ -d "$SDK" ] || { echo "找不到 Android SDK：$SDK"; echo "设置 ANDROID_SDK_ROOT，或复制 build.env.example 为 build.env 后修改"; exit 1; }
[ -d "$BT" ] || { echo "找不到 build-tools：$BT"; exit 1; }
[ -f "$AJ" ] || { echo "找不到 android.jar：$AJ"; exit 1; }
[ -f "$KS" ] || { echo "找不到签名文件：$KS"; exit 1; }

# ---------- 版本号唯一来源 ----------
# versionCode 不是计数器，是 versionName 的编码：
#   1.1.0        -> 10100999   (stable，末位 999)
#   1.2.0-beta.1 -> 10200001   (测试版，末位是 beta 序号)
# 这样同一版里 beta 永远小于 stable，跨版本又严格递增，Android 覆盖安装不会打架。
python3 - <<'PY'
import re, sys
man = open('AndroidManifest.xml', encoding='utf-8').read()
vn = re.search(r'android:versionName="([^"]+)"', man).group(1)
m = re.match(r'^(\d+)\.(\d+)\.(\d+)(?:-(alpha|beta|rc)\.(\d+))?$', vn)
if not m:
    sys.exit('[x] versionName 必须形如 1.2.0 或 1.2.0-beta.3，现在是: ' + vn)
maj, mi, pa, ch, num = m.groups()
pre = 999 if not ch else int(num)
if ch and not (1 <= pre <= 998):
    sys.exit('[x] 测试版序号必须 1..998')
code = int(maj) * 10_000_000 + int(mi) * 100_000 + int(pa) * 1_000 + pre
man2 = re.sub(r'android:versionCode="\d+"', 'android:versionCode="%d"' % code, man)
if man2 != man:
    open('AndroidManifest.xml', 'w', encoding='utf-8').write(man2)
print('[ver] %s -> versionCode %d' % (vn, code))
PY

# ---------- 版本号同步 ----------
# 版本号唯一来源是 AndroidManifest；把它的 versionName 写进前端兜底值，
# 免得 index.html 里留着一个过期的 '1.0.x'（浏览器直开或桥没起来时会露出来）
python3 - <<'PY'
import os, re
man = open('AndroidManifest.xml', encoding='utf-8').read()
vn = re.search(r'android:versionName="([^"]+)"', man).group(1)
p = 'assets/www/index.html'
s = open(p, encoding='utf-8').read()
s2 = re.sub(r"var APP_VER = '[^']*';", "var APP_VER = '%s';" % vn, s, count=1)
if s2 != s:
    open(p, 'w', encoding='utf-8').write(s2)
# 后端自己的 VERSION 也一起对齐(壳会用 UAL_VER 注入, 这里只修 Termux 兜底默认值)
for _q in ('../img_tool/unity_img_tool.py', '../../build_embed/pyroot/unity_img_tool.py'):
    if os.path.exists(_q):
        _t = open(_q, encoding='utf-8').read()
        _t2 = re.sub(r'VERSION = os\.environ\.get\("UAL_VER"\) or "[^"]*"',
                     'VERSION = os.environ.get("UAL_VER") or "%s"' % vn, _t, count=1)
        if _t2 != _t:
            open(_q, 'w', encoding='utf-8').write(_t2)
print('[sync] APP_VER =', vn)
PY

# ---------- 静态门禁：有新增 FAIL 就不许出包 ----------
# 放在版本同步之后：门禁要检查的是"即将打进包里的东西"。
# 同步之前跑，INDEX.html 里还是上一版的 APP_VER，升版本第一次构建必然
# 被 VER_MISMATCH 拦下 —— 拦的是一个 build 自己马上要修的假阳性。
# 存量欠账记在 tools/guard_baseline.json，只拦"这次新引入"的问题。
# 跳过门禁：GUARD_SKIP=1 ./build.sh（只该在门禁自身出故障时用，别常态跳）
REPO_ROOT="$(cd .. && pwd)"
if [ "${GUARD_SKIP:-0}" != "1" ] && [ -f "$REPO_ROOT/tools/code_guard.py" ]; then
  echo "[门禁] 静态检查…"
  if ! python3 "$REPO_ROOT/tools/code_guard.py" --repo "$REPO_ROOT" \
        --selfcheck-py "$REPO_ROOT/img_tool/selfcheck.py" \
        --baseline "$REPO_ROOT/tools/guard_baseline.json" \
        --json "$REPO_ROOT/build/guard_static.json" --strict; then
    echo "[门禁] 有新增 FAIL，停止出包。看 build/guard_static.json"
    exit 3
  fi
fi

# ---------- 重打 runtime.zip ----------
# 必须在 VERSION / APP_VER 同步之后打, 否则包里永远是上一版的默认版本号。
# www/index.html 一并进包: 运行时自检的 i18n 覆盖项要读它。
if [ -d ../../build_embed/pyroot ]; then
  echo "[rt] 重打 runtime.zip"
  cp ../img_tool/unity_img_tool.py ../img_tool/selfcheck.py ../../build_embed/pyroot/ 2>/dev/null || true
  mkdir -p ../../build_embed/pyroot/www
  cp assets/www/index.html ../../build_embed/pyroot/www/
  ( cd ../../build_embed/pyroot && rm -f ../runtime.zip \
      && zip -qr9 ../runtime.zip lib unity_img_tool.py selfcheck.py www/index.html ) \
    || { echo "[x] runtime.zip 重打失败"; exit 1; }
  cp ../../build_embed/runtime.zip assets/runtime.zip
  echo "[rt] runtime.zip $(stat -c %s assets/runtime.zip) B  md5 $(md5sum assets/runtime.zip | cut -d' ' -f1)"

  # ---------- 运行时戳必须由内容决定 ----------
  # 病根: 以前 RT_STAMP 是 MainActivity 里手写的固定串, 忘改就静默不重解压,
  # 结果 beta.29~beta.32 加的所有后端修复 (typetree 诊断 / XAPK 展开 / 自检 55 项)
  # 一个都没进到用户手机 —— 界面显示新版, 跑的还是首次安装时的旧 pyroot。
  # 现在打什么包就写什么戳, 想忘都忘不掉。
  RTH=$(md5sum assets/runtime.zip | cut -d' ' -f1 | cut -c1-16)
  mkdir -p src/com/unityimg/tool
  {
    printf 'package com.unityimg.tool;\n\n'
    printf '/** build.sh 自动生成, 勿手改勿入库。runtime.zip md5 前 16 位。 */\n'
    printf 'final class BuildStamp {\n'
    printf '    static final String RT = "r-%s";\n' "$RTH"
    printf '}\n'
  } > src/com/unityimg/tool/BuildStamp.java
  echo "[rt] RT_STAMP = r-$RTH"
fi

# ---------- 前端语法自检 ----------
# index.html 里的 i18n 大字典一旦漏个逗号，整块 script 不执行，
# 表现为"点切换语言没反应"，而且中文界面看着完全正常，极易漏掉。
if command -v node >/dev/null 2>&1; then
  n=$(python3 - <<'PY'
import re
s = open('assets/www/index.html', encoding='utf-8').read()
blocks = re.findall(r'<script[^>]*>(.*?)</script>', s, re.S)
for i, blk in enumerate(blocks):
    open('/tmp/_uas_chk%d.js' % i, 'w', encoding='utf-8').write(blk)
print(len(blocks))
PY
)
  for i in $(seq 0 $((n-1))); do
    node --check "/tmp/_uas_chk$i.js" || { echo "[x] 前端脚本第 $i 块语法错误，停止出包"; exit 1; }
  done
  echo "[check] 前端 $n 块脚本语法通过"
else
  echo "[warn] 没装 node，跳过前端语法自检"
fi

mkdir -p build
if [ -z "$ECJ_JAR" ] || [ ! -f "$ECJ_JAR" ]; then
  ECJ_JAR="build/ecj.jar"
  if [ ! -f "$ECJ_JAR" ]; then
    echo "[0/7] 下载 Eclipse 编译器"
    curl -fL --retry 3 -o "$ECJ_JAR" "$ECJ_URL" || {
      echo "ECJ 下载失败。可手动下载后放到 build/ecj.jar，或设 ECJ_JAR=/路径/ecj.jar"
      exit 1
    }
  fi
fi

rm -rf build/classes build/dex && mkdir -p build/classes build/dex

if [ -d libs ]; then
  [ -f libs/arm64-v8a/libpython3.14.so ] || { echo "缺少 libpython3.14.so（内置运行时）"; exit 1; }
  [ -f assets/runtime.zip ] || { echo "缺少 assets/runtime.zip（标准库）"; exit 1; }
fi

echo "[0.5/7] Java 源码硬检查（JS 接口可见性 / Toast 中文）"
python3 check_src.py || { echo "[x] 源码检查未通过，停止出包"; exit 1; }

echo "[1/7] 编译 Java (ECJ)"
java -jar "$ECJ_JAR" -1.8 -nowarn -cp "$AJ" -d build/classes \
  $(find src -name '*.java')

echo "[2/7] d8 生成 dex"
"$BT/d8" --min-api 24 --lib "$AJ" --output build/dex \
  $(find build/classes -name '*.class')

echo "[3/7] 编译资源"
"$BT/aapt2" compile --dir res -o build/res.zip

echo "[4/7] 链接 APK"
"$BT/aapt2" link -o build/base.apk -I "$AJ" \
  --manifest AndroidManifest.xml \
  --min-sdk-version 24 --target-sdk-version 33 \
  build/res.zip

echo "[5/7] 注入 classes.dex 与 assets"
python3 - <<'PY'
import zipfile, shutil, os
shutil.copy('build/base.apk', 'build/withdex.apk')
with zipfile.ZipFile('build/withdex.apk', 'a', zipfile.ZIP_DEFLATED) as z:
    z.write('build/dex/classes.dex', 'classes.dex')
    for root, _, files in os.walk('assets'):
        for f in files:
            full = os.path.join(root, f)
            arc = os.path.relpath(full, '.')
            # 已压缩的大包不再二次压缩，省构建时间
            comp = zipfile.ZIP_STORED if full.endswith('.zip') else zipfile.ZIP_DEFLATED
            z.write(full, arc, compress_type=comp)
    # 内置 Python 运行时：所有 ELF 作为 native 库放进 lib/arm64-v8a
    if os.path.isdir('libs'):
        for root, _, files in os.walk('libs'):
            for f in files:
                full = os.path.join(root, f)
                arc = 'lib/' + os.path.relpath(full, 'libs')
                z.write(full, arc, compress_type=zipfile.ZIP_DEFLATED)
PY

echo "[6/7] 对齐"
"$BT/zipalign" -f -p 4 build/withdex.apk build/aligned.apk

echo "[7/7] 签名"
"$BT/apksigner" sign --ks "$KS" --ks-key-alias "$KS_ALIAS" \
  --ks-pass "pass:$KS_PASS" --key-pass "pass:$KEY_PASS" \
  --out "$OUT" build/aligned.apk

echo "=== 校验 ==="
"$BT/aapt2" dump badging "$OUT" | sed -n "1,6p"
"$BT/apksigner" verify --print-certs "$OUT" | sed -n "1,3p"
ls -la "$OUT"
