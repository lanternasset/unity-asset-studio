# Unity Asset Studio

**一个 APK，在你手机上把 Unity / Godot / Cocos / Ren'Py / RPG Maker 游戏里的贴图、精灵、音频全部抽出来。免 root、免电脑、免 Termux。更多功能在 beta 版，欢迎体验（可能存在问题）。**

**简体中文** | [English](README.md)

[![License: AGPL v3](https://img.shields.io/badge/License-AGPL_v3-blue.svg)](LICENSE) ![Version](https://img.shields.io/badge/version-1.2.0--beta.46-orange) ![Arch](https://img.shields.io/badge/arm64--v8-only-blue)

![总览](docs/screenshots/00-overview.png)

---

## 下载

**下载 APK，安装，选包，出图。不需要电脑，不需要配置环境。**

`UnityAssetStudio-1.2.0-beta.46.apk` —— 68.04 MB，arm64-v8a，Android 7.0+ —— 在 [Releases](https://github.com/lanternasset/unity-asset-studio/releases) 下载。

跑通了的话，[来留一句](https://github.com/lanternasset/unity-asset-studio/issues/new?template=it_works.yml)：游戏名 + 出了什么，两个空，不用日志。后面的人靠这些记录判断这东西在自己机器上值不值得装。

首次启动会把自带的 8.3 MB 运行时解到 App 存储里（手机上 10~30 秒，自带进度遮罩）；之后每次启动后端起 HTTP 只要几百毫秒——x86 上实测 273 ms，见 [启动速度](#启动速度)。不用 Termux、不用 pip、不用 clang、不用 root。

## 为什么要把整个运行时塞进 APK

桌面上的 AssetStudio、UABE 都很好用，但它们要你先把游戏包弄到电脑上，通常 2 GB 起步。手机上过去的办法只有两个：root 加 Magisk 模块，或者在 Termux 里拼一堆脚本，还得 `pkg install clang` 现场编译十几分钟。

所以解释器跟着 app 一起发：

```
┌─ APK · 68 MB · arm64-v8a ──────────────────────────────┐
│  WebView 界面              6 个 Tab · 中文 / English    │
│  assets/runtime.zip  →  files/pyroot                   │
│      CPython 3.14 · Pillow 13.0 · UnityPy 1.25.4       │
│  lib/arm64-v8a/libpy314.so          解释器本体          │
│  lib/arm64-v8a/libffmpeg.so         视频 / 音频         │
│  lib/arm64-v8a/libvgmstream_cli.so  FSB5 → WAV         │
│  lib/arm64-v8a/libtexdec.so         NDK C 纹理解码      │
└────────────────────────────────────────────────────────┘
              ↓ exec + HTTP 127.0.0.1:18080
```

解释器**不是**用 `Py_Initialize` 嵌进去的——实机必闪退。app 直接把 `libpy314.so` 当进程 `exec` 起来。Android 的 W^X 限制只锁可写的 `app_data_file`，只读的安装目录依然可执行，所以解释器能直接从 `/data/app/` 里跑。

选包 → 自动识别引擎 → 只把需要的数据解到临时目录 → 走标准导出管线 → 产物落到 App 专属目录 `Android/data/com.unityimg.tool/files/out/<任务名>/`（系统相册看不到）并登记进素材库，需要拿出来时用里面的导出。不做全解包，所以快，也不吃你存储。

## 幕后故事

一开始它就是个跑在 Termux 里的 Python 脚本：`pkg install clang`，在手机上编一个纹理解码核，等，然后看着它啃一个 4700 素材的游戏啃半小时。能用，但很难受。

后来解码核重写成 C，vgmstream 接进线程池，同样的活降到 618 秒。可 Termux 还在后台——每十秒被冻结机制 `SIGSTOP` 一次，依赖一更新就换着花样 `ModuleNotFoundError`。

那就把依赖搬进 APK。CPython、Pillow、UnityPy、ffmpeg、vgmstream 和那个 C 解码核，现在就是 68 MB 的 app 本体。按官方文档那样把解释器 `Py_Initialize` 嵌进 App 进程，实机崩了三次才确认这条路是死的；改成从只读安装目录里 `exec` 解释器二进制，第一次就通了。

同一个游戏：30 分钟 → 618 秒 → 跳过路径 93 秒 → 全量写盘 444 秒（814 MB）。它不再是一个脚本了。

## 实测数字

| 轮次 | 耗时 | 产出 | 口径 |
|---|---|---|---|
| 初版 Termux（纯 Python 解码） | 30+ 分钟 | — | 不导模型 |
| Termux 调优后（原生核 + 线程池） | 618.3 s | 4,698 个 | 不导模型 |
| β 早期，极速档 | 93.4 s | 4,702 个 | **复用输出目录，走「已存在就跳过」快路径**；不导模型 |
| **1.2.0-beta.27，极速档** | **444.3 s** | **3,737 个文件 / 814 MB** | 真包 18,983 对象 / 245 网格，逐件 GLB，全量写盘 |

单张 1024×1024 解码：**ASTC 7.0 s → 0.077 s（90 倍）**，**PVRTC 7.1 s → 0.047 s（150 倍）**，靠的是 C 核。

**93.4 s 和 444.3 s 不是性能退化。** 93.4 s 那一轮只跑对象遍历、走的是跳过路径，259 张 PNG 在内存里解码完却没写盘（磁盘 0 张）；444.3 s 这一轮真的落了 3,737 个文件，其中存 PNG 就占 200.4 s。前一个数字不产出，后一个产出 814 MB，不能放在一起比。想自己复现：`python3 tools/bench_apk.py --apk <路径> --clean` 标 `cold`，去掉 `--clean` 复用目录就是 `reuse` 口径。

想自己复现：`python3 tools/bench_apk.py --apk <路径> --clean` 会标 `cold`；去掉 `--clean` 复用目录，就是这张表用的 `reuse` 口径。数字从 `/api/status` 直接读，不是手动掐表。

## 真机实测

上面那张表混了不同时期的机器和口径，这一节只有一个设备、一个包、一个版本。
设备 iQOO Neo11（Android 17 / OriginOS 7），极速档，包是 `com.sanaesanta.pusutto`
（Unity IL2CPP，18,983 对象 / 245 网格 / 2552 个无类型树 MonoBehaviour）。
数据来自 **1.2.0-beta.26** 的实跑日志；beta.27 只加了贴图类型白名单和体积账，默认不改变导出链路。

| 阶段 | 耗时 |
|---|---|
| 解包（APK → 临时目录，2 个文件） | 1.4 s |
| 加载序列化文件 + 建材质/贴图关联 | 30.8 s |
| 对象遍历 + 解码 + 写盘（worker） | 444.3 s |
| ↳ 其中存 PNG（线程累计，非墙钟） | 200.4 s |
| ↳ 其中纹理解码 | 21.7 s |
| 音频 36 个（并行度 6） | ~1 s |
| **APK 直解全流程（含收尾与报告）** | **478.1 s** |

| 结果 | |
|---|---|
| 成功 / 失败 / 跳过 | 3,737 / 0（音频 0）/ 340 |
| 产物总量 | 814.2 MB |
| 挂上贴图的网格 | **157 / 245**（有材质的 158 个里中了 157 个） |
| UV 覆盖 | 244 / 245 个网格带 `vt` |
| 光照贴图跳过 | 112 张（烘焙用，不参与底色） |
| 体积构成 | `.png` 408 个 722.1 MB · `.glb` 245 个 51.4 MB · `.wav` 36 个 21.5 MB · `.ttf` 4 个 9.8 MB · `.json` 490 个 8.2 MB · `.bytes` 2,552 个 1.1 MB |
| 内存 | 起步 1,729 MB，后段回落到 544 MB |
| 产物体检 | 1,183 个头部全部正常 |

两句实话：**内存峰值 1.7 GB**，8 GB 以下的机器要留意后台；**重跑会走跳过路径**，同样的目录第二次只要几十秒。

## 启动速度

界面不等 Python。`onCreate` 先 `web.loadUrl()` 把页面挂上去，之后才起解释器线程，所以 WebView 立刻出画面，后端在后面自己起，起来了再把遮罩撤掉。

x86_64 Linux / CPython 3.12.11，5 次冷启动（`python3 tools/bench_start.py --runs 5`，口径 = 进程启动 → 首个 HTTP 200）：

| | 中位 | 最快 | 最慢 |
|---|---|---|---|
| **1.2.0-beta.4** | **273 ms** | 263 ms | 289 ms |
| 1.2.0-beta.3 | 1275 ms | 1264 ms | 1306 ms |

**这张表停在 beta.4，beta.5 之后没有复测。** 运行时从 r46 涨到 r48，后端从约 380 KB 涨到 464 KB，真实数字大概率比 273 ms 略高，只是没测过就不写。手机上首次启动还要另外解 8.3 MB 运行时（10~30 s），那一步不计入这里。

省下的那 1 秒不是调参调出来的。`/api/status` 以前写的是 `"unitypy": bool(_boot_unitypy())`，等于第一个状态请求要陪着 UnityPy 整个导入跑完，而那是全进程最贵的一步。现在它只报 `warming: true`，导入继续在自己的线程里跑。导入本身的账：裸解释器 60 ms，`PIL.Image` 170 ms，标准库那组（http.server / zipfile / plistlib / pickle）94 ms，`PIL + UnityPy` 1269 ms。

App 里撤遮罩的条件也从「睡够」改成了「端口真的通」：壳每 60 ms 探一次 `127.0.0.1:<端口>`，一能连上就撤，上限 20 秒。之前是硬的 `Thread.sleep(1500)`——快机器上白等，慢机器上还没好就撤了。

两句实话：这是 x86 的数，ARM 手机会更慢；而且这测的是后端起服务，**首次**启动还要把 8.3 MB 运行时解到 App 存储里，那一步 10~30 秒，有自己的进度遮罩。

## 功能

| 功能 | 说明 |
|---|---|
| **APK 直解** | 自动识别 Unity / Godot / Cocos / Ren'Py / RPG Maker / Love2D / 通用包（Unreal `.pak` 仅识别），可读已安装应用或磁盘上的 APK |
| **模型** | `Mesh` → **带贴图的 `.glb`**，不再是一堆没材质的 `.obj`：先按 `MeshRenderer.m_Materials` → `Material.m_SavedProperties.m_TexEnvs` 把渲染器和贴图对上，再塞进 GLB，导出来直接是有皮的。Unity 的 OBJ 导出不带法线时自动补平滑法线。转不出来才退回 `.obj`。**一律逐件导出，一个 Mesh 一个 GLB**：合并成场景的开关已移除，因为合并出来的东西实测永远是白模。默认关闭，勾上才跑（解 `m_CompressedMesh` 比较慢） |
| **内置 3D 预览** | 素材库新增「模型」分类，点 `.glb` 全屏看：单指拖动旋转、双指缩放、一键复位，屏下直接给面数 / 顶点数 / 网格数 / 有没有贴图 / 包围盒尺寸。three.js r140 + GLTFLoader 打进 APK，离线可用，不联网 |
| **每次导出有回执** | 输出目录里多两个文件：`report.json` 和 `文件清单.txt`。里面有各目录的文件数与字节、耗时、最后 100 条失败日志，还有对每个 `.png/.wav/.obj/.json/.otf/.ttf` 的头部体检（0 字节、假 PNG、坏 WAV 会点名，最多 200 条）。求人帮忙时报错直接贴这个，跑基准时也能拿它做逐文件比对 |
| **每类独立开关** | 十一个勾选框，不打包：贴图、Sprite、音频、FSB5 转 WAV、包内现成媒体、TextAsset、字体、MonoBehaviour、材质、着色器、动画、模型。老的 `misc` / `more` 键照样按原语义展开，beta.5 时期写的脚本不会一调就全关 |
| **组件** | `MonoBehaviour` → `.json`，走 TypeTree，按真实类名命名（`m_Script` → `MonoScript.m_ClassName`，所以是 `PlayerData_101.json` 而不是 `MonoBehaviour_101.json`）。没有类型树就落 `.bytes` 原始字节，日志会明说 |
| **材质 / 着色器 / 动画** | `Material`、`AnimationClip` → TypeTree JSON（单数组超过 300 项收成 `{_len, _head}`，5000 条曲线不会写成 40 MB）；`Shader` → 文本就存 `.shader`，DXBC 存 `.dxbc`，其余 `.bin` |
| **文本与字体** | `TextAsset` 落 `文本/`（按内容定扩展名：json / xml / csv / txt / png / bytes），`Font` 落 `字体/`，直接是能装的 `.ttf` / `.otf` |
| **安装包容器** | 选 `.xapk` / `.apks` / `.aab` 会自动拆出内部 `base.apk`、`split_*.apk`、`.obb` 一起扫，OBB 里的素材也算 |
| **H5 / Capacitor 套壳包** | WebView 套壳游戏（Capacitor / Cordova / 纯 H5）导出 `js/json/html/css`，生成 `_数值候选.txt` 候选清单（货币/价格类置顶，同名文件按目录分开）。改完把数值写回原包，纯 Python 走 v2 方案重签：xapk 进 xapk 出，每个 split 同一把 key 签名，`.so` / `resources.arsc` 对齐；原包不动 |
| **纹理解码** | ETC / ETC2 / ASTC / PVRTC / BC / ATC / Crunch，原生 C 实现，比纯 Python 快 90~150 倍 |
| **容器格式** | PKM / PVR / KTX2（Basis UASTC） |
| **音频** | AudioClip 原样提取；FSB5 容器经 vgmstream 解成 WAV |
| **速度档位** | 极速 / 标准 / 省空间，控制 PNG 压缩级别、PNG 保存线程、音频线程，并明写每档代价（极速：体积大 20~50 %，速度约 1.8~2.5 倍） |
| **贴图替换** | 扫贴图列表、指定新 PNG、把改动写回**新的**包并另存到输出目录，原包不动。写回时统一退 RGBA32（手机上没法重新编码 ASTC/ETC/DXT） |
| **贴图分辨率上限** | 原图 / 2048 / 1024 / 512 四档，超出按 LANCZOS 降采样后再压 PNG。默认原图，不改动既有结果 |
| **体积账** | 报告里直接给：最大 8 张 PNG 的真名 + 尺寸 + MB、按 `>=4096 / >=2048 / >=1024 / <1024` 分档统计，以及「设成 1024 预计降到约 X MB」的估算。不用再猜体积压在哪 |
| **RPG Maker 解密** | 自动从 `System.json` 找 `encryptionKey`，三级兜底策略 |
| **序列帧转视频** | FFmpeg 合成，可挂音频轨 |
| **素材库** | 九类全覆盖（图片 / 精灵图 / 音频 / 视频 / 模型 / 网页 / 文本 / 字体 / 其他），手势缩放灯箱、音频播放器、文本直接预览、类型筛选、文件名搜索；可勾选单个文件或整类导出到自选目录 |
| **断点续跑** | 中断后按文件名跳过已有产物、不解码，重跑只要几秒 |
| **运行时自检** | **64 项完整功能测试**，分 L0~L5 六层：L0 运行时底座（解释器、Pillow 读写、UnityPy、原生纹理解码真解 BC1 块逐像素比对、三个大库 dlopen、ffmpeg 实跑实编、vgmstream CLI 正反测 + 内嵌 CRI ADX 真解成 WAV、输出目录可写、启动耗时）；L1 容器与引擎（假 APK 直解分类、Cocos/Ren’Py/Unreal/RPG Maker/Godot 识别含反例）；L2 资源导出（组件/材质/着色器、GLB 结构、导出回执、空间预检、素材库 MIME、贴图关联、产物体检判坏、贴图限流防 OOM、日志折叠、全源码格式化占位符静态核对）；L3 流数据（`.resS` 补注册、合并顶点表对齐——合并导出已从界面移除，这一项只做回归保护、保证 `_scene_glb()` 没坏、贴图全链 mock→PNG→GLB）；L4 前端与壳（i18n 覆盖：每个 `mvT()` 必须有英文；素材库分类规则；按钮宽度：`flex:0 0 auto` 必须显式 `width:auto`；路径穿越防护）；L5 并发与清理（存图线程池不误报失败、HTTP 7 条路由、4 线程并发 API、断点续跑）。每项独立临时目录、结束清理；SKIP 必带原因单独计数。面板带实时进度（`k/N` + 已用/剩余），结果落 `Download/UnityAssetStudio-selfcheck.txt` / `.json`，含版本、构建标识、设备型号、Android 版本、每项期望/实际/耗时。真机（arm64）实测 **PASS=55 / SKIP=0 / FAIL=0，5.4 s**（beta.36 实跑，iQOO Neo11）；x86 虚拟机基准 **PASS=55 / SKIP=6，约 7~11 s** —— 那 6 项是 x86-only 的原生路径（texdec / dlopen / vgmstream），`/tmp/x86lib` 没备好时一律 SKIP，真机上全部 PASS。项数沿革：beta.19 起 44 项，beta.20 起 51 项，beta.23 起 54 项，beta.35 起 58 项（扫描白名单 / 多分包探针），beta.44 起 61 项（容器回包 / 数值定位 / 网页资源导出），beta.45 起 63 项（素材库全覆盖 / 素材导出），beta.46 起 64 项（页签宽度）。beta.23 新增的四项都冲着「错了要能被抓住」：贴图扩展直解（`texture2ddecoder.decode_bc1` 真解一个 4×4 块并逐像素校验）、外置流数据夹具（手搓一个合法 UnityFS v6 包，从 `.resS` 取字节）、贴图硬门槛正反例、archspec 缺失时的兜底注入|

## 截图

| 首页 | 素材库 |
|---|---|
| ![](docs/screenshots/01-home.png) | ![](docs/screenshots/02-gallery.png) |

| 选包 | 直解结果 |
|---|---|
| ![](docs/screenshots/03-apk-select.png) | ![](docs/screenshots/04-apk-result.png) |

素材库那张是真跑出来的：一趟 2,086 张贴图 + 2,081 个精灵 + 563 个音频。

### 支持的引擎

| 引擎 | 能拿到什么 | 深度 |
|---|---|---|
| **Unity**（Mono / IL2CPP） | Texture2D、Sprite、AudioClip；有 key 时解 AES-128 加密包 | 完整 |
| **Godot 3 / 4** | `.stex` / `.ctex` 载荷、音频流、原始图片 | 完整 |
| **Cocos Creator / Cocos2d-x** | `.plist` 图集按帧切开（trim 的帧贴回 sourceSize，旋转帧转回来），图片、音频 | 图集 |
| **Ren'Py** | `.rpa` 归档（RPA-2.0 / 3.0 / 3.2）里的图片、音频、脚本、字体 | 归档 |
| **RPG Maker MV / MZ** | 素材直搬 + `.rpgmvp` / `.png_` 解密，密钥自动找 | 完整 |
| **Love2D** | `.love`（本质是 zip）里的图片与音频 | 归档 |
| **Unreal**（`.pak`） | 引擎判定里会点名并给出 pak 数量，**本版不解包** | 仅识别 |

表里没有的包仍然会走通用扫描，把包里现成的 png / jpg / webp / ogg / mp3 / m4a 全捡出来。

## 兼容矩阵

由用户填，一行一个能跑通（或跑不通）的组合。表里没有你的机型时，开个 issue 报两个数字，比点 star 有用。

| 机型 | Android | 引擎 | 结果 |
|---|---|---|---|
| iQOO Neo11 | 17（OriginOS 7） | Unity IL2CPP | 3,737 个文件 / 814 MB，478 s（明细见下节） |
| iQOO Neo11 | 17（OriginOS 7） | RPG Maker MV | 解密 + 音频解码正常 |

加一行的办法：点右下角「自检」，复制汇总行，写清引擎，[开 issue](https://github.com/lanternasset/unity-asset-studio/issues/new/choose)。跑不通的情况见[已知限制](#已知限制)。

## 用法

1. 打开 app。后端起来后顶部变绿显示 `v1.1.0`（通常不到 1 秒）。
2. **APK 直解** Tab → 选包 → 起任务名 → 勾要的东西 → 开始。
3. 看日志区：只有你本来就在底部时才自动跟随，往上翻不会被拽回去；**复制日志** 一键拿全文。
4. 结果去 **素材库** 看：图片点开缩放、文本直接预览，要拷出来就勾选文件（或整类）→ 导出 → 选目录。产物存放在 App 专属目录，系统相册和别的 App 都不会看到。

出问题先点右下角 **自检**，64 项结果（54 项时真机 PASS 51 / SKIP 3）会自动存到 `Download/UnityAssetStudio-selfcheck.txt`，比什么都说明问题，也正好是开 issue 该贴的东西。

## Termux 模式（可选）

仍然保留，非 arm64 设备或者想改代码时用它：

```bash
pkg install -y python clang lld llvm ffmpeg git unzip
git clone https://github.com/lanternasset/unity-asset-studio.git
cd unity-asset-studio
bash install.sh                       # 依赖 + 后端 + 端口检查
cp img_tool/unity_img_tool.py ~/unity_img_tool.py
bash unity_tool.sh start              # 然后让 Termux 留在后台
```

APK 会先探 18080–18085 找内置后端，再探 8080–8085 找 Termux，两种模式可以共存，`status` 会报它连上了哪个。

## 发布通道

版本号是语义化的，不是构建计数器。`1.2.3` 的含义固定：主版本 = 破坏性变更，次版本 = 新能力，修订号 = 只修 bug。

| 通道 | 长什么样 | versionCode | 在哪 |
|---|---|---|---|
| **稳定版** | `1.1.0` | `10100999` | 标着 *Latest* 的那个 release |
| **测试版** | `1.2.0-beta.46` | `10200046` | 标着 *Pre-release* 的 release |
| Alpha | 只内部用 | — | 草稿，不发布 |

`versionCode` 由 `build.sh` 从 `versionName` 推出来，不给任何人手改计数器的机会：

```
versionCode = 主*10,000,000 + 次*100,000 + 修订*1,000 + pre
pre：稳定版 = 999，测试版 = 1..998
```

这样 `1.2.0-beta.27` 能覆盖 `1.2.0-beta.7`，`1.2.0` 能覆盖任何 `1.2.0-beta.*`，而 `1.2.0-beta.27` 永远盖不掉已经发的 `1.2.0`。版本号带预发布后缀时，界面标题会多一个橙色 `BETA`。

稳定版只在一条 beta 线安静一段时间、没有新 bug 之后才切。必须尽快到稳定用户手里的修复走 `1.1.x`，其余都攒到下一条 beta。

## 从源码构建

需要 JDK 17+、Android SDK build-tools 33，以及 `img_apk/libs/arm64-v8a/`——那 275 个预编 `.so`（CPython、ffmpeg、vgmstream、`libtexdec.so`）**不在 git 里**，144 MB 塞不进仓库。直接下 Release 里的 APK 更省事。

```bash
cd img_apk
cp build.env.example build.env        # 填你的 SDK 路径
APP_VER=1.1.0 bash build.sh
```

构建链是 `ecj + d8 + aapt2 + apksigner` 手搓的，没有 Gradle、没有 NDK 工程、不用 Android Studio。工具链版本、这 275 个原生对象的生成方式、`runtime.zip` 的结构和 `RT_STAMP` 规则见 **[BUILDING.md](BUILDING.md)**。

## 已知限制

- **只有 arm64-v8a。** 2018 年以后的手机都是，但 x86 主机上的模拟器不行。
- **压缩格式贴图写不回去。** ASTC/ETC/DXT 在手机上没法重新编码，替换只支持未压缩贴图和 PNG 写回。
- **APK 直解不续跑。** 每次重解到临时目录；**导出素材** Tab 支持续跑。
- **仅 Termux 模式：Android 12+ 的后台冻结。** Termux 挂后台约 10 秒会被 `SIGSTOP`，把两个 app 的电池策略都设成「无限制」。内置版没有这个问题。
- **有些字体本来就没像素。** Unity 的 `Font Texture` 占位纹理 `size=0`，会显示成空引用，本来就没东西可导。
- **单件 GLB 不带 Transform（已知未修）。** `_mesh_glb()` 只取网格顶点，不吃 `m_LocalScale`。有些模型自带缩放，导出来尺寸会离谱——实测有一个 371×527×259，而同批正常件都在 0.1~1.0。修它要读父级 Transform 链。
- **少数贴图会挂错（排查中）。** 材质槽为空时按名字猜图，猜不中就可能挂到法线/遮罩上，表现为整件纯白或纯荧光绿。真包 245 网格里 157 个挂对，剩下几个还在定位。
- **烘焙光照贴图不导出。** `LDR_LLL1_*` 这类 Lightmap 对看模型没用，默认跳过并计数（真包上 112 张）。

## 签名

从 1.0.3 起，Release 全部用一把私有的 4096 位 RSA 密钥签名，**不再**是 1.0.0–1.0.2 用的那把公开 Android 调试密钥。核对下载的包：

```bash
apksigner verify --print-certs UnityAssetStudio-1.1.0.apk
```

证书 SHA-256 必须一字不差等于：

```
B3:7B:AA:99:6E:21:E7:FD:85:14:97:9C:A7:FE:9E:1A:84:A8:8F:05:1E:91:96:03:72:FA:8D:53:3F:42:89:71
```

对不上就说明这个文件不是这个项目发的。

`1.2.0-beta.x` 这些预发布版也是这把钥匙签的——1.0.2 之后就没再用过调试密钥，所以不存在一个「debug 版本」能覆盖装在正式版上面的情况。

**1.0.3 换了签名身份**，所以 Android 不允许它覆盖 1.0.x 安装。先卸载旧版——`/storage/emulated/0/` 下的导出文件不受影响，app 数据里的项目登记会清空。

自编译：单独跑 `bash build.sh` 仍然用公开的 `keystore/debug.keystore`。想让自己的包能覆盖安装官方版，就用正式密钥签：

```bash
KS=/path/to/uas-release.jks KS_ALIAS=uas KS_PASS=... KEY_PASS=... bash build.sh
```

## 合规

本工具只解析文件格式，本身不含任何游戏素材。请仅用于**你自己拥有或已购买**的应用，做个人备份、学习、改 mod。**由本工具导出的素材**不得再分发或商用；**软件本身**依 AGPL-3.0 允许商业使用（见下节）。仓库和 Release 里没有任何游戏资源。

## 许可证

[AGPL-3.0](LICENSE)。**商业使用是允许的**——但衍生作品，包括把它当网络服务提供给他人，必须同样以 AGPL-3.0 开源。只有在你想**闭源**分发时，才需要向作者取得另行授权。

## 第三方组件

见 [THIRD_PARTY.md](THIRD_PARTY.md)。主要依赖：[UnityPy](https://github.com/K0lb3/UnityPy)（MIT）、[vgmstream](https://github.com/vgmstream/vgmstream)、[FFmpeg](https://ffmpeg.org/)（LGPL）、CPython（PSF）。
