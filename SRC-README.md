# Unity Asset Studio 1.2.0-beta.44 源码包

导出时间：2026-12-23　对应 main 分支　versionCode 10200044

## 目录

```
repo/
  img_tool/
    unity_img_tool.py    后端主程序（约 9600 行，单文件）
    selfcheck.py         运行时自检（61 项）
  img_apk/
    AndroidManifest.xml  版本号唯一来源（versionName / versionCode）
    build.sh             构建脚本：ECJ + d8 + aapt2 + apksigner，无 Gradle
    src/com/unityimg/tool/
      MainActivity.java  壳（WebView + CPython JNI + SAF 选择器）
      BuildStamp.java    build.sh 生成，不入库
    assets/www/index.html  前端（约 2600 行，内联 JS）
  tools/
    code_guard.py        静态门禁（954 行，规则实现）
    guard_baseline.json  存量基线（84 条，只许降不许升）
    GUARD-NOTES.md       门禁说明：退出码/硬规矩/口径
  docs/BUILD-TIMELINE.md
  native/                25 个 C/C++ 源（libtexdec 等）

## 没打进来的东西

- `*.apk`：历史安装包，体积大且与源码无关
- `build/`：编译中间产物（ecj.jar、classes、dex）
- `.git/`：完整历史，需要的直接看仓库
- `keys/*.jks`：签名密钥，**不在源码包内，也不在仓库内**
- `build_embed/pyroot/`：内置 Python 运行时（约 85MB，aarch64 二进制 + 依赖），
  由 `build.sh` 在 `repo` 的**上一级**目录使用，打包源码时必须单独准备

## 构建前提（缺一样都跑不起来）

1. **内置运行时** `../build_embed/pyroot/`，内含
   `lib/python3.14/site-packages/{PIL,UnityPy,...}`、`libtexdec.so`、
   `libvgmstream_cli.so`、`libffmpeg.so`，架构 **aarch64**
2. Android SDK：`ANDROID_HOME` 指向含 `build-tools/33.0.3` 的目录
3. JDK（跑 ECJ / apksigner）
4. node（前端语法自检，可选）

## 出包

```bash
cd repo/img_apk
KS=/path/to/your.jks KS_ALIAS=uas KS_PASS=xxx KEY_PASS=xxx \
APP_VER=1.2.0-beta.44 OUT=UnityAssetStudio-1.2.0-beta.44.apk \
ANDROID_HOME=/path/to/android-sdk bash build.sh
```

`build.sh` 会自动：
- 从 AndroidManifest 的 versionName 推导 versionCode
- 把 versionName 同步进 `index.html` 的 `APP_VER` 和 `unity_img_tool.py` 的 `VERSION`
- 重打 `assets/runtime.zip`（把后端 + 自检 + 前端塞进去）
- 用 runtime.zip 的 md5 生成 `BuildStamp.java`（决定壳是否重解压运行时）

## 门禁

```bash
cd repo
python3 tools/code_guard.py --repo . --selfcheck-py img_tool/selfcheck.py \
    --baseline tools/guard_baseline.json --json build/guard_static.json
```

退出码：0 通过 / 1 严格模式有新增 FAIL、WARN 或 SKIP / 3 基线棘轮拒绝。

## 已知未解

`com.osawariheaven.leonaandmaam` 这个包：`m_Name` 读得出，但
`m_Width=0 / m_Height=0 / m_TextureFormat=-1 / m_CompleteImageSize=-1`，
三条失败各差 **24 字节**（需 160 读 136、需 349676 读 349652、需 2796348 读 2796324），
判定为 Texture2D 类型树与实际数据错位 24 字节，真因未定位。
