# Changelog

All notable changes are documented here.

**1.0.0 is the first release of the single-APK line** — the interpreter and the decoders now live inside the app. Everything under 0.9.x is the same backend during its Termux era, kept for history.

## [1.2.0-beta.46] - 2026-12-26

hotfix：beta.45 真机截图里，素材库进去只剩一个「图片 1302」页签，用户以为其余分类被删了。

### Fixed
- **素材库九个页签只看得见第一个**：全局 `button{width:100%}` 遇上页签容器的 `flex:0 0 auto`
  （flex-basis:auto 会取 width 当基准），每个页签被撑成满屏宽，横向滚动里只露出当前选中的那个。
  给 `.lib-cats button` 补 `width:auto`。同一个坑，`.lib-ops` / `.tv-top` / `.exp-chips` 当初都写了
  `width:auto`，唯独页签这一条漏了。
- 自检 63 → **64 项**：新增「页签宽度」扫全表所有 `button{...flex:0 0 auto|flex:none...}` 规则，
  必须显式 `width:auto`；已用负例验证（把 `width:auto` 注掉，这一项立刻红并指名那条规则）。
  门禁 `must` 同步钉住。

## [1.2.0-beta.45] - 2026-12-26

主线：**产物搬进 App 专属目录（系统相册彻底看不到）、素材库九类全覆盖、可按勾选或整类导出到自选目录**。
以前解一张图相册就多一张，而且网页/文本/字体/认不出的产物导出成功了却在素材库里看不见、也拿不出来。

### Changed
- **输出根改为 `Android/data/com.unityimg.tool/files/out/<任务名>/`**：这个位置不在 MediaProvider 索引区，
  解多少张图相册都不会多一张。启动与登记项目时各写一次 `.nomedia` 兜底（只对 App 自己建的目录写，
  不碰用户手动登记的外部目录）。老项目留在 `/storage/emulated/0/<任务名>/` 的仍能打开、能导出。
- 白名单从单根改成多根（专属目录 + 公共存储），路径穿越防护改由 `_under_roots()` 统一判定，不再放行任意 sdcard 路径。

### Added
- **素材库九类全覆盖**：图片 / 精灵图 / 音频 / 视频 / 模型 / **网页 / 文本 / 字体 / 其他**。
  以前 `_lib_classify` 只认五种，其余整类返回 None 被扫描直接丢掉——组件/材质/着色器/动画归文本，
  `js/json/html/css` 归网页，`ttf/otf/woff2` 归字体，认不出的落「其他」，不再有任何产物从素材库里消失。
- **导出**：勾选单个文件导出，或按当前分类整类导出；落点由系统选目录器选（SAF），保持相对目录结构，
  重名自动改名成 `文件名__父目录名` 不覆盖；根目录 / 系统目录 / 深度不足的路径一律拒收。
- **文本预览**：`.txt/.json/.js/.xml/.shader/...` 点开直接看前 64 KB（依次试 utf-8 / utf-8-sig / gb18030 / latin-1，
  控制字符超阈值判二进制不硬解），带一键复制。
- 导出后可触发媒体扫描，让导出到相册目录的文件立刻出现在系统相册里。
- 自检 61 → **63 项**（素材库全覆盖 13 组分类断言 + 扫描不丢文件；素材导出：字节一致、相对结构、重名不覆盖、根目录拒收）；
  门禁 `must` 同步钉住这四项，防止「PLAN 留名、实现被删」。

### Fixed
- 产物落在 sdcard 根下导致相册被解包图淹掉——这是本次主线要解决的问题本身。
- 认不出的文件在素材库里整类消失（导出成功但界面里找不到），现在统一落「其他」。
- 两处静默 `except` 补日志（白名单根比对失败、导出后取大小失败），不再无声跳过。

## [1.2.0-beta.44] - 2026-12-23

主线：**WebView 套壳游戏（Capacitor / Cordova / 纯 H5）的网页资源提取 → 改数值 → 写回原包 → v2 重签**，
全程手机端完成，不依赖 java / apksigner / PC。

### Added
- **网页资源导出**：`js/json/html/css` 按 `assets/` 完整前缀落盘（回包按原路径写回）；
  生成 `_数值候选.txt` 候选清单——货币/价格类置顶，同名文件按目录分开显示，行号可直接跳。
- **纯 Python APK v2 重签**：内置 RSA-2048 自签密钥，`apksigner verify` 实测 v2=true；
  xapk/apks 进、同格式容器出，base + 全部 split 用同一把 key 重签（签名不一致系统拒绝一起装）；
  `.so` 16384 对齐、`resources.arsc` 强制 STORED、其余条目 4 对齐，`extractNativeLibs=false` 的包也能装上。
- **回包目录自动填**：网页资源导出后 `web_dir` 回写状态，前端自动填入回包框；
  手动改过不覆盖，本地留存上次目录；后端空 `webdir` 兜底用状态里的 `web_dir`。
- 自检 58 → **61 项**：容器回包（条目名/顺序不变、v2 块、旧 v1 签名清零、辅助报告不入包）、
  数值定位（重名路径、货币置顶）、网页资源导出（前缀保留、web_dir 回写）；门禁 `must` 同步钉住。

### Fixed
- 非 Unity 包跑完不再空跑 Unity 管线（对象 0/0 仍打"硬门槛全过"的误导日志）。
- 网页资源路径曾剥掉 `assets/` 前缀，回包一个文件都替换不到且不报错。
- 回包白名单收紧：只覆盖 zip 内已存在条目，排除 `_数值候选.txt` / `report.json` / `文件清单.txt`，
  不新增 `dex/so/manifest` 路径。

### beta.28 ~ beta.40（累计摘要）
- xapk / 解压目录入口：选目录进入、扫描列表折叠分包、容器展开后扫全部分包；
  MOD 探针在 base 同目录自动补入 split。
- 门禁大修：SKIP 也拦、fail-on-warn 只算新增、基线棘轮、三条防事故规则。
- 修复运行时版本戳写死、导致前几版修复不进用户手机的问题。

## [1.2.0-beta.27] - 2026-12-17

五版连发，主线只有一条：**真包上的白模和体积究竟是怎么回事**。测试包是
`com.sanaesanta.pusutto`（Unity/IL2CPP，18983 对象 / 245 网格），每一版都在真机上跑完全流程。

### beta.23 — 找到「贴图 0 张」的真断点

`_tex_png_bytes` 里写的是 `o.read().image`，而 UnityPy 1.25 的 `Texture2D` 根本没有 `read()`
（`read()` 在 `ObjectReader` 上）。`AttributeError` 被外层 `except` 吞掉，by_pid 现场解码这条路
**从来没有返回过一个字节**。改成 `o.read() if hasattr(o, "read") else o`。

同一版接进 `tools/code_guard.py`：打包前静态扫描、出包后 `--apk/--expected-md5/--expected-size`、
真机 `--dynamic` 三模式，任何 FAIL 直接 `exit 3` 不出包。首跑 FAIL=86，暴露出脚本自身 6 类问题
（打包形态下后端藏在 `runtime.zip` 里，一致性检查永远是 WARN），修完新增项归零。
自检 47→54 项，第 40 项把 `_FakeTex` 换成真的 `UnityPy.classes.Texture2D` 全参构造——
正是这一改把上面那个 `o.read()` 立刻抓了出来。

### beta.24 — 259 张 PNG 写出了，索引还是空的

`_tex_idx` 只在建关联时扫一次输出目录，那时目录是空的；之后 259 张 PNG 全部落盘，索引一个字都没回填。
到模型阶段逐张 miss，退回 by_pid 现场重解，而那时 bundle reader 已经关了——真包上挂图 2/49。
现在每落一张立刻回填，并且导出后重扫磁盘。同时删掉合并模型功能（一律逐件导出），新增 UV 覆盖日志。
修后 **245 个网格里 157 个挂上图**，有材质的 158 个中了 157 个。

### beta.25 — 报告里混着上一次的旧账

输出目录按游戏名建，重跑复用，于是 `1067 MB` 里混着上一次的产物，出现「体检 1053 > 成功 801」。
`_write_report` 加 `mtime + 2 < t0` 过滤，只统计本次，另给 `files_stale` 字段和一行说明。

### beta.26 — 排除烘焙光照贴图（一次判断错误）

`LDR_LLL1_*` 那一大片全黑图是 Unity 的 Lightmap，加进跳过名单。**结果只省了 12 MB**
（734.3 → 722.1 MB，112 张），因为这个包的 lightmap 都是 256/512 的小图。
「黑图必然是体积大头」这个假设是错的；这一版主要价值是把它证伪，顺带修掉空 basename
让 `os.path.exists()` 对着 stage 目录返回 True 的误判。

### beta.27 — 把体积账摊开，选择权交出去

722 MB 不是压缩问题而是分辨率问题（408 张平均 1.77 MB，大量 2048²/4096² 底图）。
新增「贴图分辨率上限」下拉（原图 / 2048 / 1024 / 512，记在 localStorage，默认原图不改变既有行为），
超出时解码后用 LANCZOS 降采样。报告新增 PNG 体积账：最大 8 张的真名 + 尺寸 + MB、
按 `>=4096 / >=2048 / >=1024 / <1024` 分档、以及「若设 1024 预计降到约 X MB」的估算。

同时修掉反复刷屏的 `缺流数据#1: position`：`else` 分支原来对所有非 Mesh/音频/字体对象都走贴图解码，
现在加类型白名单（Texture2D / Sprite / Cubemap / Texture2DArray / RenderTexture），非贴图对象直接跳过。

### 已知未修

- `AmeKnit_Clothes_572` / `AmeKnit_Hat_573` 导出纯荧光绿、`AmeParka_normal` / `Body_576` 纯白，
  疑似材质槽为空后按名字猜图挂错，待真机日志定位。
- 单件 GLB 不带 Transform：`_mesh_glb()` 不吃 `m_LocalScale`，`Body_576` 导出尺寸 371×527×259
  （正常件都在 0.1~1.0），需要读父级 Transform 才能修正。

## [1.2.0-beta.22] - 2026-12-15

### 自检从"证明能跑"改成"证明能抓错"

上一版 47 项里 46 项绿，而贴图一张都没出。问题不在条目数量，在于**每一项都只
验证"正确输入得到正确结果"**，没有一项验证"错误输入会被拦住"。这次补的四个
机制，每一个都先被自己抓到过真问题才留下：

**依赖闭包（48）** — 逐份 dist-info 读 `Requires-Dist`，只做 `find_spec` 定位，
不执行。真机（`pyroot` 前缀）严格模式，任何装进来的包缺依赖直接 FAIL。
`astc_encoder_py` 的 METADATA 白纸黑字写着 `Requires-Dist: archspec>=0.2`，
**这一项能自动抓住 beta.20 的贴图全灭**，不需要任何人先知道 archspec 存在。

**解码负例（49）** — 10 组非法输入 + 2 组约束：少 1 字节 / 宽为 0 / 未知格式
字节不足 / 1x1 / 超长 / 全零 / 反推 / 不污染对象。
**写这一项的时候当场抓到两个真 bug**：
- `fmt=4` 但字节差 1 个，会被降级成 RGB24 出一张错位花图（看起来像成功）
- 已知格式字节不够时，最后一行会无条件 `return L`

修法：新增 `UNITY_RAW_BPP` 精确字节表，已知未压缩格式字节不齐一律 None，
只有格式号完全不认识时才按通道数反推。

**静默点基线（50）** — 全文件"`except` 之后什么都不做"的个数不许涨（上限 72）。
200 个 `except` 里 72 个直接 `pass`，这就是"磁盘 PNG 0 张"查不出来的土壤。
新增静默必须显式改这个数字，顺手想一遍为什么。

**兜底注入（51）** — 运行时把 archspec 藏掉，验证 `_patch_astc` 三层兜底真的
把官方解码路径救回来。这是对 beta.20 事故的机器化回归，不是靠记忆。

### 这三个机制被验证过会红

故意制造三种故障，确认对应项 FAIL 且报对地方：

| 变异 | 期望 | 实际 |
|---|---|---|
| 跳过未压缩格式的字节检查 | 49 FAIL | `RGBA32少1字节必须拒(得(8, 8))` |
| 新增一个 `except: pass` | 50 FAIL | `静默 except 从 72 涨到 73` |
| 删掉 archspec 替身兜底 | 51 FAIL | `archspec 缺失时三层兜底没救回官方解码器` |
| 伪造 `Requires-Dist: definitely_missing_mod` | 48 FAIL | `fakepkg -> definitely_missing_mod` |

### 已知未处理

- 未转换纹理的总体积上限仍未做
- 加载 28.9 s / 内存峰值 2.5 GB 未动
- 贴图朝向对不对，等真包出图后拿原图对照

## [1.2.0-beta.21] - 2026-12-15

### 修掉一个从第一天就在的打包错误：内置运行时缺 archspec

真机 46/47 项里唯一 FAIL 的是「流式贴图直解」，报"花图"。查下来根因不在解码逻辑：

```
UnityPy/export/Texture2DConverter.py:9   import astc_encoder
astc_encoder/__init__.py:19              from .encoder import ...
astc_encoder/encoder.py:6                from archspec.cpu import host
→ ModuleNotFoundError: No module named 'archspec'
```

`archspec` 是 `astc_encoder` 的硬依赖，但打包时没进 `runtime.zip`。于是
`Texture2DConverter` 整个模块导入失败，`parse_image_data` 一起废掉，所有贴图
静默退到自带 fallback —— 而那条路不翻转，出来的每张图都是上下颠倒的。
`data.image` 走的正是这条路，失败后被 `except Exception: im = None` 吞掉，
外面只能看到「磁盘 PNG 0 张」。**这比流数据取不到更早、更致命。**

- 补 `archspec 0.2.9`（89 KB，纯 Python，无 .so）进内置运行时
- `_patch_astc()` 三层兜底：真库 → 塞最小 `archspec` 替身让它走包内 `_encoder_none` → 空壳
- `_unity_tex_fallback` 统一翻转：所有分支出来都按 Unity 约定上下翻一次，
  与官方 `parse_image_data` 语义对齐，避免"走哪条路决定图正不正"
- `_decode_with_raw` 记录 `DEC_SRC`（src / err / label），官方路径失败不再静默
- `_img_diag` 末尾追加「解码路=official|fallback(异常)」
- 启动时打一行「贴图解码器: UnityPy 官方就绪 / 不可用(原因)」
- 自检 46 → **47 项**，新增「贴图解链」：RGBA32/ETC2/ASTC 三路真解码，
  缺任何一路当场 FAIL，杜绝再次假绿

### 已知未处理

- 未转换纹理的总体积上限仍未做
- 加载 28.9 s / 内存峰值 2.5 GB 未动
- 贴图朝向是否正确，等真包出图后再对照

## [1.2.0-beta.20] - 2026-12-15

### 修：拿到流数据字节之后的那一步(贴图 0 张的真正断点)
- 旧写法是 `data.image_data = _rawb` 再读 `data.image`。这条路能走通, 但拿到的字节
  又被写回对象、再触发一次 property 读取, 中间任何一步异常都被
  `except Exception: im = None` 吞掉, 日志一个字都不留 —— 于是 251 张贴图静默失败,
  外面只能看到「磁盘已有 PNG 0 张」。
- 改成 `_decode_with_raw(data, raw)`: 拿到的字节直接喂解码器, 先走 UnityPy 官方
  `parse_image_data`(完整 CONV_TABLE + flip), 它不认的再走自带解码器。**不再写回对象。**
- `_unity_tex_fallback(t, raw_bytes=None)` 新增外部字节入口, 流式贴图不用再假设
  `t.image_data` 有值。

### 修：未压缩纹理明明有完整字节却被判"未转换"(272.8 MB)
- 加一条按字节数反推通道数的兜底: 格式号不认识 / 解码器缺失, 但 `len(raw) >= w*h*4`
  时直接按 RGBA32 还原, 3 通道按 RGB24, 2 通道按 LA, 1 通道按 L。
- 该分支排在所有压缩格式判断之后, ASTC 4x4 与 BC7 同样是 1 字节/像素, 但它们在前面
  已经 return, 不会被抢走(自检有反向断言)。
- 字节连 1 通道都不够时**照样拒绝**, 不出半张花图。

### 修：`data.image` 失败不再静默
- 新增 `_img_diag()`, 每次失败打一行: 宽高 / 格式号+可读名 / 内联字节数 /
  m_CompleteImageSize / mip 数 / StreamData 的 path-offset-size / 异常类型与消息 /
  判定(缺字节? 还是格式不认?)。前 6 条进日志。

### 修：`_stream_bytes` 补齐 docstring 承诺但没实现的兜底
- 原来只到「cab 是 SerializedFile 就用它的 reader」。现在补上:
  d) 遍历 `env.files` 里的 BundleFile, 按 entry 名再找一遍;
  e) 最后直接读 stage 目录里的真实文件。
- 命中时前 3 次打日志: 走的哪一层、读了多少字节、图的宽高与格式。

### 修：未转换归档用的是"真的那份字节"
- 以前落 `.bin` 时重新读 `data.image_data`, 流式贴图那个字段本来就是空的, 于是
  已经拿到字节但解码失败的图被误报成「缺流数据」。现在用本轮实际取到的字节。

### 自检 46 项
- 新增「流式贴图直解」: 真 Texture2D(内联为空) + 内存 cab → 取字节 → 直接解码,
  断言像素逐字节一致(含 flip)、且不写回对象。
- 新增「像素反推兜底」: RGBA32/RGB24 还原、字节不足必须拒绝、不抢 ETC2。
- 「流数据兜底」从 4 组扩到 6 组: 加 bundle_entry 与磁盘两层。

### 已知未处理
- 未转换纹理的总体积上限仍未做(本次修完后真正落 .bin 的应该会大幅减少)。
- 加载 28.9 s / 内存峰值 2.5 GB 未动。

## [1.2.0-beta.19] - 2026-12-15

### 修：APK 直解页「成功」显示 `true`
- 根因是 beta.18 给 `/api/status` 补健康字段时写成 `d["ok"] = True`，直接覆盖了
  `STATE["ok"]`（导出成功计数）。前端 `a-ok` 读的就是这个字段，于是布尔值被当数字渲染。
- 改 `d["alive"] = True`，`ok` 恢复为计数。自检加断言 `type(status.ok) is int` —— 用 `type()`
  而不是 `isinstance()`，因为 `True` 也是 `int` 的子类，`isinstance` 抓不住这种污染。

### 修：`data.unity3d` 里内嵌 `.resS` 取不到字节（贴图 0 张的根因）
- 现象：`网格 49 · 直接关联贴图 48 · 磁盘 PNG 0 张`，同时 `缺流数据#N path='globalgamemanagers.assets.resS'
  磁盘=False cab=True` —— 索引认得名字，字节读不出来。
- 新增 `_stream_bytes(data, af)`，四层兜底：UnityPy 官方 `get_resource_data` →
  `cab` 本身是 reader 就 `Position + read_bytes` → `cab` 是 SerializedFile 就用它的 `.reader` →
  按 `{name}.resource` / `{name}.assets.resS` 换候选名再试。
- 取到字节后塞回 `data.image_data`，UnityPy 解码与自带 ETC/ASTC 解码两条路都能直接用。
- 取不到时**不再静默**：前 3 条打印「流数据取不到 #n: 名字 · 原因（短读 24/999 这种）」。

### 修：孤立 Mesh 污染场景合并
- 196 个没有 Renderer / Transform 的 Mesh（prefab 源、合并源）原先也进了 `_mesh_groups`，
  结果 `合并分件 245 个`，`scene_3.glb` 被 206 个无材质灰片堆满。
- 改为：只合并有 Renderer 的分件（49 个），孤立 Mesh 只计数（`_by_orphan`），不再进 GLB。

### 自检 44 项
- 新增「流数据兜底」4 组断言：内存 cab 命中 / `cab.reader` 兜底 / 短读必须拒绝并给原因 / 无 StreamData。
- `vgmstream` 两项判据修正：只有「内置 `libvgmstream_cli.so` 存在却拉不起来」才判 FAIL；
  PC 环境没装记 SKIP 并写原因，不再误判成红。

### 已知未处理
- 未转换纹理 8 个 272.8 MB（VRAM 未压缩）仍原样落盘，无上限。
- 加载 28.9 s / 内存峰值 2.5 GB：`data.unity3d` + 18983 对象全程驻留，未做按需读。

## [1.2.0-beta.18] - 2026-12-14

### 自检升级为 43 项完整功能测试
- 分层：L0 运行时底座 / L1 容器与引擎 / L2 资源导出 / L3 流数据与合并 / L4 前端与壳 / L5 并发与清理。
- 每项独立临时目录，结束清理；不复用输出目录，避免「跳过已存在文件」的假速度。
- 新增 10 项：HTTP 路由（7 条断言，含越界路径必须拒绝）、4 线程并发 API、假 APK 直解分类链路、
  多引擎容器识别（含反例）、RPG Maker 密钥反推、素材库分类规则、贴图全链（mock Texture2D → PNG → GLB）、
  路径穿越防护、断点续跑、i18n 覆盖（每个 `mvT()` 必须有英文）。
- SKIP 必须带原因并单独计数，不混进全绿；x86 `PASS=37 FAIL=0 SKIP=3`（3 个是 arm64 `.so` 不在 x86 环境），
  真机实测 **43/43 全过、SKIP 0、3.7 s**（Neo11 / Android 15 / arm64）。

### 实时进度
- `selfcheck.py` 每行带 `k/N` 与「已用 Xs · 剩余约 Ys」，剩余按实际速率 ÷ 基准速率放大。
- 壳改为逐行推 `window.__selfCheckLine(...)`，面板即时追加 + 进度条，不再等 30 秒一次性刷出。
- 超时从「固定 45 秒强杀」改为「空闲 90 秒才杀，硬上限 5 分钟」—— 还在出行的进程不该被杀。
- 输出截断阈值 28 KB → 120 KB。

### 报告字段
- 导出 `UnityAssetStudio-selfcheck.json/.txt` 增加：构建标识（运行时戳 + 版本 + versionCode）、
  设备型号、Android 版本 / SDK、版本号；每项含状态/详情/耗时。

### 修
- `/api/status` 补 `ok` 字段（健康检查接口该有，之前只有 `ver`）。
- 导出报告那一行原先也走计数，尾行会显示 `44/43`；改为只打印不计数。

### 构建期硬检查
- 新增 `check_src.py`，在 ECJ 之前跑：`@JavascriptInterface` 必须挂在 `public` 方法上
  （挂错 WebView 静默不注入，前端只会看到 `undefined`）；`Toast.makeText` 里不许出现中文硬编码（必须走 `L(zh, en)`）。
- `build.sh` 新增「重打 runtime.zip」阶段：必须在版本号同步之后打包，否则包内 `VERSION` 默认值永远是上一版；
  `www/index.html` 一并进包（运行时自检的 i18n 项要读它）。
- `build.sh` 尾部 `| head` 改为 `| sed -n`，消除 SIGPIPE 导致的构建退出码 141。

## [1.2.0-beta.17] — 2026-12-14 · beta

**全量体检。把源码从头扫了一遍（pyflakes + AST 结构扫描 + 关键路径逐行读），修掉 9 处问题，其中 1 处是本版自己埋的连环雷。**

### Fixed — 存图线程池每张图都误报失败（最要紧）
- `_save_png_job` 跑在线程池里，却写 `T_STAT["save"]` —— 而 `T_STAT` 是 `_worker` 的局部变量，线程里必然 `NameError`。
- `im.save()` 在报错行之前就执行完了，所以 PNG 其实已落盘，却被 `except` 记进 `_save_fail`。
- 之前没暴露，是因为 `.resS` 解不出、图片一张都没走到存盘。beta.16 修好流数据后，这里会立刻变成「几千张全部存失败」。
- 改成模块级 `_SAVE_MS` + 锁，自检项「存图线程池」真跑一次写盘，断文件存在、失败数 0、耗时入账、信号量归位。反向验证过：改回旧写法立刻 `[FAIL] 图写成功却被记成失败 1 次`。

### Fixed — 未压缩纹理目录名不可读、README 永远空
- Unity 分支归档名是 `Unity_fmt47` 这种数字，`UNSUP_TOOLS` 按 `ETC2`/`ASTC` 查工具 —— 永远查不到，`未转换/README.txt` 只有 Godot 包才生成。
- 加 `UNITY_TEX_FMT` 格式表 + `_unity_fmt_label()`：47→ETC2、48→ASTC、17→浮点数据、30→PVRTC、10→DXT、4→VRAM未压缩，未知保留 `Unity_fmtN`。
- Unity 分支补上 `unsup_stats` 累计（数量/体积/尺寸分布），收尾写 README 并打一行汇总日志。

### Fixed — OBJ 里没写 vt/vn 的位置被当成第 0 条
- `ti`/`ni` 为 0 表示「这条边没有」，原来原样保留 0，落到 `0 <= ni < len(nrm)` 里就是**合法的第 0 条法线**。
- 混着有/无 vn 的 OBJ 会把错法线焊到顶点上。改为显式 `-1`。

### Fixed — 同名外部资源被静默丢弃
- `_apk_extract` 按文件名平铺，同名只留第一个（Unity 的 `m_StreamData` 只给文件名，没有目录可用）。逻辑没错，但之前一声不吭 —— 万一是被丢的那个才真在用，贴图会静默变灰。现在会打一行「同名外部资源 N 个已跳过」。

### Fixed — 前端 `fmtSize` 声明两次
- 两个实现（`K/M` 与 `KB/MB/GB`），后者覆盖前者，前一个是死代码。删掉旧的那行，全局只剩一个。

### Fixed — 壳的 Toast 在英文界面弹中文
- 6 条硬编码中文（未找到 Termux / 无可用文件管理器 / 已复制 / 复制失败 / 再按一次退出）。
- 加 `MainActivity.L(zh, en)`：优先读界面语言设置，没设过就跟系统语言。原来插在内部类里编译不过，已挪到 Activity 本体。

### Cleanup
- `UNSUP_TOOLS` 重复的 `"ASTC"` 键、`WRITE_ORDER_REV` 重复赋值、`ThreadingHTTPServer` 重复导入与未用别名、RPG 密钥查找的裸 `open()`。
- pyflakes 从 3 条告警→ 0 条。

自检 28 → 30 项，x86 `PASS=27 FAIL=0 SKIP=3`。

## [1.2.0-beta.16] — 2026-12-14 · beta

**合并功能把成品做得不如合并之前。这一版修掉三个根因，不是调参。**

### Fixed — scene_3.glb 打不开（`Invalid typed array length: 9216`）
- `_scene_glb` 里 `pos_all` / `nrm_all` 无条件按顶点累加，`uv_all` 只在「这件有 UV」时才累加。
- 一批分件里只要掺一个没 UV 的件，它后面所有带 UV 的件整体前移：accessor 声明 `count: 400`，bufferView 只剩 1600 字节（要 3200），three.js 直接抛异常黑屏。
- `scene_1`(17 件) / `scene_2`(22 件) 恰好 UV 情况一致所以没炸，`scene_3`(206 件) 一混就废。
- 改成无 UV 也往 UV 表补 `(0, 0)` 占位，三张顶点表严格同下标；`TEXCOORD_0` 仍只在真有三 UV 时挂。
- 复现：300 顶点带 UV + 200 顶点无 UV + 400 顶点带 UV → 修复前 `_check_glb` 报 `accessor 8 越界: 要 3200 字节, bufferView 只剩 1600`，修复后 0 越界且 C 的 UV 仍是自己的 `(0.5, 0.5)`。

### Fixed — 48~64 MB 纹理被当成音频
- `LIB_AUD_EXT` 里混着 `.bin`，于是未转换归档的 `FlowMapTexture_46.bin`(48 MB)、`FluidsPrebakedTexture_41.bin`(64 MB)、`ShorelinePos_48.bin` 全进了素材库音频页，整屏「不可播」把真 wav 挤下去。
- 去掉 `.bin`。音频能不能播只看真解码产物（wav/ogg/fsb），`.bin` 属于「未转换」目录，不再进分类。

### Added — 合并不合格自动降级
- 合并是我们自己拼的 GLB，没有上游兜底。写盘前先跑 `_check_glb`，结构不合格就日志写明原因并把这批分件降级成独立 GLB，不再让用户拿到打不开的文件。

### Fixed — 灰模根因：UnityPy 不认裸 `.resS`
- `get_resource_data` 用 `env.get_cab(basename)` 找流数据，而 `UnityPy.load()` 只登记它能识别的序列化文件/bundle，裸 `.resS` 被跳过，永远 `FileNotFoundError`。
- 加载后扫 stage 目录，凡 `.resS`/`.resource` 且不在 `cabs` 里的，按小写 basename 补注册（`_register_ress`），幂等。
- 「缺流数据」日志改成分开报 `磁盘=<bool> cab=<bool>`，避免再把「bundle 虚拟路径不存在」误判成「文件没解出来」。

### Added — 自检两项
- 「流数据注册」：注册数、key 规则、不碰 `data.unity3d`、二次调用幂等、注册后能按 offset 读出字节。
- 「合并顶点对齐」：有UV/无UV/有UV 三分件混合，断言 0 越界且 UV 顶点数与归属分件一致。

自检 26 → 28 项，x86 `PASS=25 FAIL=0 SKIP=3`。

## [1.2.0-beta.15] — 2026-12-14 · beta

**修 beta.14 的致命回归。beta.14 跑完会抛 `TypeError: not all arguments converted during string formatting`。**

### Fixed — 收尾行格式化崩溃
- 改文案时多传了 `STATE["afail"]`，文案里漏了对应的 `(音频 %d)`：5 个占位符、6 个实参。产物完整落盘，死在最后一行，界面显示「致命错误」。
- 收尾行抽成 `_done_line()` 纯函数，可被自检直接调用。

### Added — 自检「格式化参数」
- 用 `ast` 静态扫全源码，每处「字面量 % (元组)」的占位符数与实参个数逐个比对，当前 181 处全过。
- 反向验证：改回错配 → `[FAIL] 格式化参数 行5215: 占位符5 实参6`。

### Fixed — 槽位兜底从未生效
- `kl[1:] in _TEX_COLOR_SLOT` 里集合元素本身带下划线，去掉就永远对不上。抽成 `_is_color_slot()`，加 5 条断言（`_MainTex`/`_Colortex`/`_BaseColormap` 认，`_BumpMap`/`_MaskTex` 拒）。

### Changed — 日志口径
- `PNG 索引 N 张` 在导出前扫磁盘，首次必为 0。改为同时报磁盘已有 PNG 与内存贴图索引。
- 无 renderer 的孤立 Mesh 不再计入「贴图未关联」，单独显示。

自检 25 → 26 项，x86 `PASS=23 FAIL=0 SKIP=3`。

## [1.2.0-beta.14] — 2026-12-14 · beta

按真机 334 MB 包的实际数据修的四类问题（不是合成样本）。

### Fixed — 错误标签
- 完成行里的 `空引用 %d` 打印的其实是 `STATE["skip"]`（产物已存在 / 内容为空 / 写 0 字节的合集），跟空引用无关。改为 `跳过 %d(产物已存在/内容为空)`。真机上看到的「空引用 740」并不存在。
- 网格关联率日志后新增分类行：`材质链没打通 N 个: 无材质 a(装配在别处) · 有材质但贴图槽空/跨文件 b`。

### Fixed — 日志折叠
- `_MORE_WARNED` 全局开关从未被置 True，导致每个无类型树对象都返回提示、调用方逐条打印。334 MB 包里 612 个 MonoBehaviour 打了 612 行同一句话。改为只记账（`MORE_NOSKIP`），跑完汇总一行：`[警告] 无类型树 612 个, 已落 .bytes(不可读, 不是导出失败) · 按类型: ...`。

### Fixed — 材质名反查与通道过滤
- 新增 `_tex_key()`，把 `M_AC_Belt` / `AC_Belt_Mat` / `T_AC_Belt_D` / `AC_Belt(Clone)` 归一到同一个 key。原来用网格名直猜贴图，中间隔着 M_/T_/_D 一层命名约定。
- 材质槽兜底不再无条件取第一个槽（第一个槽常是 `_BumpMap`，法线就被当成了底色）：先找 `_MainTex/_BaseMap/_BaseColorMap/...`，再退到槽名不含 bump/normal/mask 的候选。
- 索引构建时先过 `_is_color_tex()`，法线/遮罩不进索引。

### Added — GLB 内嵌贴图限分辨率
- `_fit_tex()` / `GLB_TEX_MAX`（默认 1024，env 可覆盖，0 = 不限）。尺寸没超就一个字节不动；超了才缩，缩放后 PNG 与 JPEG 取小的；带 alpha 一律留 PNG。
- 实测：纯色 2048 16,915→4,547 B；噪声 2048 1,141,639→216,762 B；带 alpha 2048 21,241→5,694 B；512 原样。

### Changed — 产物体检
- 从只看 magic 改为结构校验。GLB：版本、声明长度、JSON 可 parse、accessor 边界、texture source 越界、image mimeType。PNG 查 `IEND` 尾块；WAV 扫 `fmt `/`data`；json 可 parse；>64 MB 的 GLB 只验头。

### Added — 自检 18 → 25 项
新增 `贴图关联`、`产物体检`、`贴图限流`、`日志折叠`。四项均做反向验证（逻辑改坏后自检必须 FAIL）。x86 全量 `PASS=22 FAIL=0 SKIP=3`（3 项是 arm64 专属 `.so`），真机 arm64 `PASS=25 FAIL=0 SKIP=0`，启动到可交互 0.47 s。

### Not in this version
- 无 TypeTree 的 Renderer/Material 关键字段二进制兜底解析。
- 导出「保留骨架/节点路径」的动画友好模式。

## [1.2.0-beta.13] — 2026-12-14 · beta

**The self-check stopped lying.** Two rows passed unconditionally, both printing `rc=1`.

`texdec` called `texdec_bc1` on an all-zero block and marked `PASS` no matter what came back — and `decode_bc1` in the bundled native lib has **no error exit at all**: it returns `1` on every path, including a null pointer. The `rc` carried zero information. It now decodes a known BC1 block (`c0=0xFFFF` white, `c1=0x0000` black, indices `E4` = 0,1,2,3) and compares the four output pixels byte-for-byte against white / black / 170 / 85. Verified on x86: pixels match exactly; the same call on a zeroed block still returns `1`, which is exactly why the assertion had to move off `rc`.

`vgmstream` ran the CLI with no arguments, got `rc=1 missing input file(s)`, and called that `PASS` — it only ever proved the binary launches. Split into two rows:

- `vgmstream CLI` — no-arg call, **expected** `rc≠0` plus `missing input` in the text. The expectation is now written into the row.
- `vgmstream 解码` — a 3,780-byte CRI ADX fixture is embedded in `selfcheck.py`; it must be identified (`ADX`, `22050 Hz`) and decoded to a real `RIFF/WAVE` file over 1 KB. Verified locally with vgmstream r2168 (the same build shipped in the APK): 3,780 B → 13,356 B WAV, 6,656 samples, 0.30 s.

Both new assertions fail when they should: a fake CLI that exits `0` gives `[FAIL] vgmstream CLI 期望rc≠0 实际rc=0`, and random bytes fed through the decode row give `[FAIL] vgmstream 解码 … rc_o=1 failed opening`.

Also in this version:

- **The report is exportable.** `selfcheck.py` writes `UnityAssetStudio-selfcheck.txt` and `.json` (per-item state/name/detail/ms, version, python, platform, totals) to `Download/`, falling back to the output root and app storage. The panel gained a `复制全部` button and shows the path. Paste either into a release note or an issue and the numbers are on the record.
- **Startup time is measured, not claimed.** The shell records `onCreate → onPageFinished`, passes it as `UAL_BOOT_MS`, and the self-check reports `启动耗时 1.34s Activity.onCreate → 首页可交互`. Outside the shell it reports `SKIP` instead of inventing a number.
- Self-check totals now carry elapsed time (`汇总: PASS=18 FAIL=0 SKIP=3 耗时 1.3s`), each row carries its own `ms` in the JSON.

## [1.2.0-beta.12] — 2026-12-14 · beta

**Regression, fixed: `APK 直解` was dead from beta.9 to beta.11.** Beta.9 added `do_merge` to `_worker` and passed it from both call sites — but `/api/apk` starts `_apk_worker`, a different function that never grew the parameter. `threading.Thread(target=_apk_worker, kwargs={...do_merge...})` raised `TypeError` at argument binding, before the body ran: no log line, no error, `STATE["phase"]` stayed `loading` forever. Two taps of 开始直解 produced nothing but a frozen `0/0`.

The dashboard's new clock made it visible (`加载序列化文件… 已 0:19`) while the log stayed empty — an empty log during `loading` is impossible if the worker actually started, because `引擎判定` is logged first.

- `_apk_worker` takes `do_merge` and forwards it to `_worker`
- every background thread now goes through `_safe_worker(fn, *args, **kwargs)`: an exception anywhere, **including argument binding**, is logged as `后台任务异常退出: TypeError(...)` and closes the task (`running=False`, `done=True`, `phase=idle`) instead of hanging
- self-check gained `线程参数绑定`: `inspect.signature().bind()` against the exact kwargs both call sites use, plus a deliberately mis-called `_safe_worker` to prove the fallback logs and closes

## [1.2.0-beta.11] — 2026-12-14 · beta

`APK 直解` on a real package sits at `加载序列化文件…(此阶段无逐条进度)` with `0/0` and a frozen bar for minutes. `UnityPy.load` is a single blocking call — there is genuinely nothing to count — but the UI gave no way to tell "working" from "hung".

The status line now carries a clock: `加载序列化文件… 已 1:23（此阶段无逐条进度，日志每 3 秒一行心跳）`. The elapsed time comes from `started`, set when `/api/run` flips into `loading`, so it keeps counting even though nothing else moves.

Stuck detection uses a heartbeat. `_log()` stamps `STATE["beat"]`, and `/api/status` returns both `beat` and `now`. `_beat()` already logs `Unity 正在解析数据… 已 N 秒` every 3 seconds while the blocking call runs, so any working load refreshes the beat. If 20 seconds pass with no beat while `running` is true, the line turns red: `⚠ 后端 25 秒没输出，可能卡住 · 本次已 1:23`. If the whole backend is gone, `/api/status` stops answering and the existing offline banner takes over instead.

## [1.2.0-beta.10] — 2026-12-14 · beta

Removing a project from the gallery used to only drop the entry from `~/.unity_projects.json`; the folder stayed on disk with no way to get rid of it from inside the app.

`移除` now opens a three-way sheet instead of acting immediately:

- **同时删除本地文件** — deletes the whole output folder, then reports `已删除本地文件，释放 12.4M`
- **仅从列表移除（文件保留）** — old behaviour, entry only
- **取消**

`POST /api/projects/remove` takes `del_files`, and refuses to touch anything that doesn't look like our own output: the path must exist, be at least three levels deep, not be `/`, `/sdcard`, `/storage/emulated/0` or the home directory, and contain one of `report.json` / `.progress.json` / `文件清单.txt` / `贴图` / `模型` / `音频` / `图片` / `视频` / `精灵`. A hand-edited `projects.json` therefore can't be turned into a delete-anything primitive. Freed bytes are summed before removal and returned so the toast can show them.

## [1.2.0-beta.9] — 2026-12-14 · beta

Three things the beta.8 model viewer got wrong on real data, plus the merge feature that was missing.

### Grey models — texture now falls back by name
`Material.m_SavedProperties.m_TexEnvs` is the right path only while the material and the texture live in the same serialized file. Character parts frequently don't: the renderer sits in one bundle, the `Texture2D` in another, so the `path_id` resolves to nothing and the mesh comes out as a grey shape.

The mapping now records `has_mat` per mesh and, when the material chain produces no texture, guesses from the mesh name: `AC_Shoes(Clone)` → `AC_Shoes_D`. Matching requires a shared prefix of at least 4 characters and **excludes** `normal / nrm / bump / mask / spec / metal / rough / height / gloss / emiss / occlusion / ao` — a wrong normal map looks far worse than no texture, so the fallback would rather give up. The name index is built from both the exported `贴图/` filenames and every `Texture2D` still in memory, so it works even with the texture checkbox off. The log line is now `网格 N 个 · 直接关联到贴图 M 个 · PNG 索引 K 张` followed by `贴图未关联 X 个(按名字猜中 Y 个)`.

### Merge parts into one model
A character is dozens of `Combined Mesh (root_scene) N` objects. Beta.8 wrote one GLB per mesh, so the gallery showed forty files and each one was a shoe or a sleeve floating at the origin.

`合并分件` (on by default, both the plain and the APK tab) collects meshes during the loop and writes **one GLB per root node**. Positions are transformed by the Transform chain `localToWorld` (`T·R·S` accumulated up `m_Father`, cached per node) and mirrored with `S·M·S`, `S = diag(-1,1,1)`, to stay consistent with the X flip UnityPy's OBJ exporter already applies. Normals are recomputed from the transformed triangles. Each part keeps its own texture as its own primitive/material. Groups above 160k vertices are chunked into `name_1.glb`, `name_2.glb`; if the scene GLB fails to build, the parts are written individually instead of being lost.

### Free camera + wall-friendly defaults
`enablePan`, `screenSpacePanning`, and `TOUCH.TWO = DOLLY_PAN`: one finger orbits, two fingers pan, pinch zooms, double-tap resets. A chip row (`Front / Side / Top / Iso / Wire`) snaps the camera to an axis or toggles wireframe.

### Fixes
- **Shared bufferView broke multi-primitive rendering.** Accessors pointing into one vertex buffer at different `byteOffset`s read as the whole range in three.js — every part drew the entire mesh, stacked at the origin. Each part now gets its own `bufferView`.
- **`renderer.outputEncoding` was left at linear**, which made every model look dark and washed out. Set to `sRGBEncoding`, hemisphere light raised, and a camera-parented fill light added so the back side isn't black.
- **A mesh that wrote 0 bytes was still counted as OK.** Empty writes are now deleted and reported as failures.
- Self-check gained `合并/世界变换`: two quads merged, position verified at 1.75 and 0.50, mirror math and name fallback asserted.

## [1.2.0-beta.8] — 2026-12-14 · beta

Models you can actually look at. Until now `Mesh` produced a `.obj` — geometry with no material, no texture, and nothing on a phone that opens `.obj`.

### `Mesh` → `.glb`, textured
`MeshRenderer / SkinnedMeshRenderer.m_Materials` → `Material.m_SavedProperties.m_TexEnvs` is resolved into a `mesh path_id → texture path_id` map before the export loop, with `_MainTex` / `_BaseMap` / `_BaseColorMap` / `_Albedo` preferred over whatever happens to be first. Each mesh is then written as a single-file GLB: positions + UVs + normals + indices + the PNG as a `bufferView`, `baseColorTexture` on a double-sided material.

The PNG comes from the already-exported `贴图/` file when present (zero decoding), otherwise the texture is decoded once. If GLB conversion fails for a mesh, that mesh falls back to `.obj` instead of being lost.

### In-app viewer
`Gallery → Models` lists `.glb` / `.gltf` / `.obj` / `.fbx` (only the first two are previewable, and the button says so). Tapping one opens a full-screen overlay: OrbitControls drag-rotate, pinch zoom, `Reset`, and a footer with `triangles · vertices · meshes · textured / no texture` plus the bounding-box size. three.js r140 + GLTFLoader + OrbitControls are bundled under `assets/www/vendor/` — 750 KB raw, ~180 KB in the APK — so the viewer never touches the network.

### Fixes found while testing against a real Unity OBJ
- **Triangulation used corner positions as vertex indices.** Fine on meshes with no repeated vertices (every synthetic test), `IndexError` the moment a real mesh reuses one. Fan triangulation now reads the expanded index array.
- **Missing normals.** Unity's OBJ export emits only `v` / `vt` / `f`. Smooth normals are now generated by accumulating face normals when `vn` is absent.
- **JSON chunk padded with `0x00`.** The spec says pad the JSON chunk with spaces and the BIN chunk with zeros. `pygltflib` tolerates the wrong one; three.js r140 throws `Unexpected non-whitespace character after JSON`. Now padded correctly.
- **`Shader.m_Script` as `str`.** `bytes(str)` raises `TypeError` in py3. Routed through a `_as_bytes()` helper.

### Receipt covers GLB
`integrity` now checks `.glb` too: `glTF` magic, version 2, and the declared total length matching the file size — a half-written GLB fails in three.js and Blender with a message that tells you nothing, so it fails here instead.

### Self-check upgraded to 12 checks + 6 feature probes
`自检` now runs the 1.2.0 features against built-in fixtures, no game package needed: the six per-class switches (`_kinds`, 4 assertion groups), TypeTree export (`_export_more`: material JSON / `.shader` / MonoBehaviour real class name / `.bytes` fallback), GLB generation (magic, length, vertex and index counts, texture attach, space padding), the export receipt (`_write_report` + integrity on a truncated GLB and an empty WAV), zip space pre-check (`_bundle_need`), and model classification + MIME.

### Verified
- synthetic quad / 561-vertex textured sphere / a real Unity-exported OBJ (724 verts, 362 tris, no normals) → all three parse in three.js r140 and render (83.8% lit pixels on the sphere; geometry confirmed independently with a flat-colour override)
- `_worker` end-to-end with a mocked env: `模型/body_100.glb`, `images` present, one material
- receipts: `checked 3, bad 2` on good / truncated / empty GLB
- `/api/media?cat=model` returns the `.glb`; `/api/file` serves it as `model/gltf-binary` with Range support
- self-check on the VM: 12 PASS / 0 FAIL / 5 SKIP (the five skips are the arm64 `.so` files, absent on x86)
- APK 67,784,346 B, versionCode 10200008, v2+v3 signed, zipalign verified, in-package backend md5 matches the repo

## [1.2.0-beta.7] — 2026-12-14 · beta

A receipt for every run. Until now the output was "完成: 成功 4231" and a folder you had to trust.

### `report.json` + `文件清单.txt`
Both land in the output folder when a run finishes:

- `report.json` — tool version, source path, elapsed seconds, the ok/skip/fail counters, **per-directory file and byte counts**, the last 100 log lines that mention a failure, and an `integrity` block
- `文件清单.txt` — one line per product, `bytes<TAB>relative/path`, so `sort`, `awk` and any diff tool can work on it without a JSON parser

### Header check (integrity)
Every `.png / .wav / .obj / .json / .otf / .ttf` gets its first 16 bytes looked at:

- PNG must start `89 50 4E 47 0D 0A 1A 0A`, WAV must start `RIFF`, fonts must be `OTTO` / `00010000` / `true` / `ttcf`
- `.json` is parsed if ≤256 KB, `.obj` must contain a vertex or face line
- zero-byte files count as bad regardless of extension

Silent corruption is exactly what a file-size column cannot show you: a 0-byte `foo.png` and a 2 MB `foo.png` look equally "there" in a folder listing, and only one of them is a texture. Failures are named with path and byte count, up to 200, and the log says `体检: N/M 个产物头部不对` so you do not have to open the JSON to notice.

### Verified
- clean fixture: 3 files across 2 dirs + root → `files 3, bytes 350`, `by_dir` split correctly, `.progress.json` excluded from both outputs, manifest line is `50<TAB>c.txt`
- broken fixture: real PNG + empty PNG + fake PNG + real WAV + bad WAV + good JSON + bad JSON → `checked 7, bad 4`, and the four named are exactly empty.png / fake.png / bad.wav / bad.json; the three good ones pass
- `ast.parse` clean

### Why this and not more features
I have four things here that were never tested against a real Unity bundle. Adding a fifth would make the pile taller, not the tool better. This release adds no new surface area — it makes the existing surface auditable.

## [1.2.0-beta.6] — 2026-12-14 · beta

Every asset class is its own checkbox. No more "components / materials / shaders / clips" as one lump.

### Ten toggles, nothing bundled
`贴图` `Sprite` `音频` `FSB5→WAV` `包内现成媒体` `文本` `字体` `组件` `材质` `着色器` `动画` `模型`

- `文本` and `字体` split out of `misc`; `组件` `材质` `着色器` `动画` split out of `more`
- the backend takes `text / font / mono / mat / shader / clip` per key, and `_worker` only creates the output folders for what was actually checked — verified: asking for texture + sprite + audio + text + mono creates exactly `贴图 Sprite 音频 文本 组件`, and `材质/着色器/动画/字体` are never created
- **backwards compatible**: no `text` key → falls back to `misc`; no `mono` key → falls back to `more`. A script written against beta.5 that posts `{"misc": false}` still turns off exactly text + font, nothing else
- a fine-grained key beats the coarse one: `{"more": false, "mono": true}` gives you MonoBehaviour only

### Verified
7 assertions: empty cfg → all on; `text:false` → only text off; `misc:false` → text+font off, the rest on; `more:false` → the four off; `more:false + mono:true` → mono wins; all off → the "至少勾选一项" guard fires; plus a real `_worker` run against an empty environment listing the created folders. `ast.parse` and `node --check` clean.

## [1.2.0-beta.5] — 2026-12-14 · beta

Four asset types that used to be invisible: MonoBehaviour, Material, Shader, AnimationClip. Asset coverage goes from 6 of 11 to 10 of 11.

### What comes out
- `组件/` — MonoBehaviour as JSON read through the TypeTree, **named after the real class**. `m_Script` is a PPtr to a `MonoScript`; reading its `m_ClassName` turns a file called `MonoBehaviour_101.json` into `PlayerData_101.json`. That is the difference between "a folder of noise" and "the config tables of the game"
- `材质/` — Material as JSON, `m_SavedProperties` intact (floats, colors, textures with their PPtr ids)
- `着色器/` — the shader body. Text (GLES / Metal / HLSL source) → `.shader`; DXBC container → `.dxbc`; anything else → `.bin`. No disassembly, no pretending
- `动画/` — AnimationClip as JSON, with a size guard: any array over 300 entries collapses to `{_len, _head}` holding the length and the first 3 items, so a 5000-curve clip writes ~200 bytes of skeleton instead of 40 MB

### No TypeTree, no lie
When the tree is stripped (common on il2cpp builds) the object falls back to `.bytes` raw data, named by type + `path_id`, and the log says "无类型树, 已落原始字节(不可读)" **once**, not 3000 times. A guessed JSON that means nothing would be worse than no file at all.

### Toggle
`more` checkbox, **on by default**, on both tabs — these are cheap to extract and they are the reason some people open the APK in the first place. Meshes stay off by default.

### Verified
- mock objects, 9 assertions, all pass: text shader → `.shader` content intact; DXBC → `.dxbc`; Material JSON field readable (`m_SavedProperties.m_Floats[0][0] == "_Gloss"`); MonoBehaviour named `PlayerData_101.json` via the PPtr; no-TypeTree → `.bytes` bytes identical + the one-time notice; 5000-element curve → `_len` 5000 / `_head` 3 and the file is 165 B; re-run → skip, no rewrite; empty tree → no crash
- `python3 -c "import ast"` clean; frontend `node --check` on both blocks

### Honest limit
I still have no real Unity bundle on hand, so what is verified is the branch logic against mock objects, not "opens a real game's `PlayerData`". TypeTree-present packages should work because `read_typetree()` is upstream code; TypeTree-stripped ones will land raw bytes until someone gives me a real sample to build the metadata reader against.

## [1.2.0-beta.4] — 2026-12-14 · beta

Startup, disk space, and the honest signing note. Three things a review of beta.2 called out, actually fixed.

### Startup: 1275 ms → 273 ms
- `/api/status` no longer calls `_boot_unitypy()`. It reports `warming: true` while the import thread works and `ok` once it lands, so the first status request stops being hostage to the 1.1 s UnityPy import
- new `tools/bench_start.py`: cold-start benchmark, 5 runs, basis = process start → first HTTP 200. Result on x86_64 / CPython 3.12.11: median **273 ms** (263–289), against 1275 ms on beta.3
- the shell stopped sleeping: `Thread.sleep(1500)` is replaced by a `portReady()` poll every 60 ms, overlay drops when the port accepts, 20 s ceiling. Fast devices no longer wait 1.5 s for nothing; slow ones no longer get the overlay pulled before the backend is actually up

### Disk space (from beta.3 review, kept here for the record)
- `_bundle_need()` reads only the zip central directory to get a real byte figure before expanding — no extraction to find out
- entry-side preflight returns `ok:false` in milliseconds when there isn't room; the worker re-checks and raises `BundleSpaceError`, which is caught and reported as "空间不够，已取消（不是崩溃）" with no traceback
- expansion moved off the request thread into `_apk_worker`; that is the actual fix for the "UI looks frozen" complaint, since a 10 GB XAPK unpacked synchronously blocks the HTTP response and the UI with it
- progress goes to `STATE` as `phase=unpack_bundle` with byte counts, 4 MB chunks, pause-aware; the frontend formats it through `fmtBytes()`

### Verified
- forced space failure (`BUNDLE_FREE_MARGIN=1e18`): Chinese error, zero output, zero temp dirs left, stderr length 0
- synthetic XAPK: `_bundle_need` 743 B, expands to base/split/obb with base first, `assets/res/bg.png` and `music.ogg` both extracted, staging cleaned
- `bench_start.py --runs 5`: 5/5 success, median 273 ms. One flake in an earlier run was a stale `$HOME/.ual_port` — the script now deletes it before each run
- frontend `node --check` on both script blocks

### Docs
- README (en + zh): new **Startup** section with both benchmark rows and the import breakdown; signing section now states that every `1.2.0-beta.x` is signed with the release key, not the debug key

### Not in this build
- UnityCN private encryption: still unsupported, UnityPy 1.25.4 has no code path for it. Needs a real Chinese-build APK to go further; not shipping a guess

## [1.2.0-beta.3] — 2026-12-14 · beta

Mesh → OBJ. The one asset class the desktop tools always had and this one did not.

### Mesh
- `模型/` gets a `.obj` per mesh, written through UnityPy's own exporter (`Mesh.export("obj")`) — the same path that produces vertices, UVs, normals and per-submesh faces with `f v/vt/vn`
- optional and **off by default**: meshes are the slowest thing in the pipeline (`MeshHandler.process()` has to decompress `m_CompressedMesh`), so it does not silently make every export three times slower
- a mesh that exports to nothing is a skip, not a failure; an exception is logged with the mesh name and counted separately
- `m_Name` + `path_id` in the filename, same convention as textures, so duplicates never collide

### Honest limit
I have no real Unity mesh on hand to verify geometry against — the tests below cover the branch (writes / skips / fails correctly) and the exporter itself is upstream code, but "the OBJ opens in Blender with correct winding" is not something this build can claim yet. First real-game report on that is what settles it.

### Verified
- `do_mesh=False` → nothing written, even when meshes are present
- a mesh returning OBJ text → `模型/body_lod0_101.obj`, bytes intact including the face line
- a mesh returning `False` → counted as skip
- a mesh raising → counted as fail, name in the log, run continues

## [1.2.0-beta.2] — 2026-12-14 · beta

Two gaps that decided whether a real store game could be opened at all, plus the asset class that outnumbers everything else.

### TextAsset and Font are exported now
The exporter only knew Texture2D / Sprite / AudioClip. TextAsset is the most numerous object type in most projects — dialogue, localisation tables, config JSON, embedded JS — and Font carries the actual `.ttf` / `.otf` bytes. Both are new folders: `文本/` and `字体/`.

- TextAsset text is read through `m_Script`, re-encoded with `surrogateescape` so binary payloads survive byte-for-byte
- extension is chosen from content, not guessed: `.json` / `.xml` / `.csv` / `.txt` / `.png` / `.ogg` / `.wav`, and `.bytes` for anything that is not valid text (hashes, packs) — no more `.txt` full of mojibake
- Font writes `m_FontData` straight out, `.otf` if it starts with `OTTO`, `.ttf` otherwise
- an optional checkbox in both tabs, on by default; turn it off if you only want images

### XAPK / APKS / AAB are unpacked instead of ignored
`assets` on most big Android games live in a split APK, not in `base.apk`. Before this build the README said "sub-packages are not merged" — which meant those games produced a handful of launcher icons and nothing else.

- pick a `.xapk` / `.apks` / `.aab` and its inner `.apk` / `.obb` / `.zip` entries are extracted to a temp dir and scanned together
- `base.apk` is ordered first so the Unity serialized files and the resource split line up
- `.obb` is a zip too, so its contents now come out through the generic pass — OBB-only games were previously a total miss
- the temp dir is removed when the job ends

### Verified
- extension classifier: 8/8 on json / xml / csv / txt / png / raw-bytes / UTF-8 Chinese
- TextAsset with a `bytes` payload and with a `str` payload both round-trip
- synthetic `.xapk` (base.apk + split_assets.apk + obb): all three unpacked, `base` ranked first, the split's `bg.png` and the obb's `music.ogg` both extracted, temp dir cleaned up

## [1.2.0-beta.1] — 2026-12-14 · beta

Three more engines, and an honest line about a fourth. `1.1.0` was the stable baseline; this is the first build on the beta channel, so it carries the `-beta.1` suffix, an orange `BETA` badge in the header, and `versionCode 10200001`.

### New: Cocos Creator / Cocos2d-x
`.jsc` / `.luac` / `.cconb`, a `libcocos*` engine library, a web-build marker, or any `.plist` containing `<key>frames</key>` is enough to identify it. The atlas work is the point:

- frames are cut by their plist rect, not the whole sheet left as one image
- `trimmed` frames are pasted back onto a `sourceSize` canvas at their `offset` — otherwise you get a pile of mismatched tiles
- `rotated` frames are transposed back
- output goes to `贴图/<subdir>__<atlas>/<frame>.png`, and the sheet itself is left to the generic pass so nothing is duplicated

Encrypted scripts are counted and named in the log. They are not decompiled.

### New: Ren'Py
`.rpa` archives, RPA-2.0 / 3.0 / 3.2, read straight out of the APK:

- index is zlib + pickle; it is read through a restricted unpickler that only admits basic containers, so a crafted archive cannot run code on your phone (verified: a `__reduce__` payload is rejected and never executes)
- 3.x entries are de-XORed with the header key, with a plain fallback if a packer skipped the XOR
- files land in `贴图` / `音频` / `其他` by extension, keeping their archive paths, so `images/cg/foo.png` stays recognisable
- loose `assets/game/` files next to the archive still come out through the generic pass

### New: Love2D
A `.love` file is a zip. It gets opened as one and its images / audio extracted, prefixed with the package name.

### Recognised, not unpacked: Unreal
`.pak` count and version are named in the engine readout so you know what you are looking at, but pak v8–v11 needs AES + Oodle, which is not in this build. Saying so beats pretending.

### Verified locally (synthetic fixtures, not real games)
- Cocos: 3-frame atlas, output sizes 16×16 / 16×16 / 20×12 — trimmed and rotated frames reconstruct correctly
- Ren'Py: 5 entries across png / ogg / rpyc / ttf, all extracted; RPA-3.2 path also checked
- Love2D: image + audio + lua out of a nested zip
- `_apk_scan_zip` names all three correctly; packages with no atlas texture fail cleanly instead of writing junk

## [1.1.0] — 2026-12-14 · first stable

The 1.0.x line bumped the third digit for every build, which made the version number a build counter and every release look equally provisional. 1.1.0 resets that: it is the accumulated 1.0.3 → 1.0.6 work, cut once as a stable baseline, with the ongoing work moving to a `-beta.N` line.

### Versioning, from here on
- `MAJOR.MINOR.PATCH` is semantic. Patch increments only carry fixes.
- `versionCode` is now **derived** from `versionName` in `build.sh` (see README → Release channels) — stable ends in `999`, pre-releases in their beta number. No hand-maintained counter can drift out of order again.
- Pre-releases are published as GitHub *Pre-release* and show an orange `BETA` in the header.

### Included from the 1.0.x line
- **1.0.4** — the language switch actually worked: one missing comma in the 136-entry English dictionary had killed the whole i18n `<script>` block, so `toggleLang()` had never existed. `build.sh` now runs `node --check` on every inline script and refuses to package a broken one.
- **1.0.5** — the three floating buttons (`授权写入公共存储` / `启动日志` / `自检`) were only present in the attribute dictionary, never the text-node one; strings glued around numbers and paths (`输出: …`, `出错: `) got `SUB` regex rules; the log viewer replaced the system `alert()` so no more WebView chrome in Chinese; backend and self-check log lines are English.
- **1.0.6** — AES-128 encrypted AssetBundles: a 16-byte key field in **APK 直解**, handed to UnityPy's long-existing `set_assetbundle_decrypt_key()`, plus error text that names the next step instead of one English line.

### Known gaps carried into the beta line
- UnityCN private obfuscation (not plain AES-128).
- Asset types are Texture2D / Sprite / AudioClip only — no TextAsset, Font, Mesh, AnimationClip.
- APK direct extraction does not resume; the export tab does.

## [1.0.6] — 2026-12-14

### Added
- **AES-128 AssetBundle decryption.** UnityPy has supported `set_assetbundle_decrypt_key()` for a while; the app never exposed it, so every encrypted bundle from a Chinese Unity title died on `The BundleFile is encrypted, but no key was provided!`. The **APK 直解** tab now takes a 16-byte key — 32 hex characters or 16 raw characters — and hands it to UnityPy before the run. Key parsing is tested for hex, ASCII, empty and wrong-length input.
- Encryption failures now say what to do: no key → "fill the 16-byte key above"; key present but the bundle still won't open → "the key is wrong, or this bundle uses UnityCN's private scheme rather than plain AES-128". The English UI gets its own line for the same error.

### Notes / 说明
- This covers **standard encrypted AssetBundles** only. UnityCN (Unity China's `UnityCN` obfuscation with its own header and index) is a different scheme and is still unsupported — that is the next compatibility target, not this release.
- `RT_STAMP` → `r21`.

## [1.0.5] — 2026-12-14

### Fixed
- **Three floating buttons stayed Chinese in English mode.** `授权写入公共存储` / `启动日志` / `自检` are injected by `MainActivity.injectHints()`, and their text existed only in the *attribute* dictionary (`ENA`, used for `placeholder`/`title`), never in the text-node dictionary (`EN`). The periodic `trDOM` pass therefore had no key to match. Added, plus `自检中…`, `取不到日志: `, `读取失败: ` and the no-log line.
- **Runtime strings glued around a number or path were never translated.** `tr()` matches whole strings, so `输出: /storage/...` and `输出: /storage/.../<任务名>_视频/...` fell through. Added `SUB` rules for `输出: `, `出错: `, `请求失败: `, `读取失败: `, `<任务名>`, `先点「选择 APK」`.
- **The frame-sheet description was untranslated.** A `<span id="ffmpegTip">` split the paragraph into two text nodes, so the paragraph's dictionary key never matched the first node.
- **The log viewer used a system `alert()`.** On a Chinese-locale device the WebView prepends its own chrome — `网址为"file://"的网页显示：` — which no page can control. Log output now goes through a self-drawn modal (`ualShowText`) with a title we own.

### Changed
- **Language source is unified.** `selfcheck_panel.js` read only `localStorage`; it now asks `AppBridge.lang()` first, same as the main page. A panel that disagreed with the page could write Chinese back over the `自检` button.
- **Backend log lines are English** — `Unity Asset Studio backend v1.0.5`, `Open in browser: …`, `API port: … (override with UAL_PORT)`, and `[PASS] write/read PNG` in the self-check. Runtime repacked, `RT_STAMP` → `r20`.

### Still Chinese on purpose
Folder names that exist on disk — `贴图`, `Sprite`, `音频`, `_替换`, `_视频` — stay as they are in paths and notes. Translating them would break copy-paste of a real path. In English mode they are annotated, e.g. `贴图 (textures)`.

## [1.0.4] — 2026-12-14

### Fixed
- **The language switch did nothing.** The English dictionary in `index.html` had a missing comma between `"搜索文件名…"` and the key that follows it, so the whole i18n `<script>` block failed to parse. Chinese users saw nothing wrong — the UI already reads Chinese — but `toggleLang()` had never been defined, so tapping **EN** was a dead click. Fixed, and the build now refuses to produce an APK when any inline script fails `node --check`.
- **The chosen language now survives a restart on its own.** `file://` pages cannot always write `localStorage`. `AppBridge.setLang()` / `lang()` keep the choice in `SharedPreferences`, and the page reads that first, then `localStorage`, then the system locale.
- Tapping the switch gives instant feedback: the button flips to `中文` / `EN` before the reload, so a slow reload no longer looks like a dead tap.

### Changed
- **31 runtime status strings got English.** Progress lines, tab labels, cleanup and error prefixes that the page builds at runtime (`导出中… 当前:`, `已删除`, `请求失败:` …) had no dictionary entry because this block had never executed. Static coverage of JS string literals is now roughly 90%; the rest is fragments glued around numbers and paths, where a per-word translation reads worse than the Chinese.
- **Version number has a single source again.** `build.sh` copies `versionName` from `AndroidManifest.xml` into the page's `APP_VER` fallback at build time, so no stale `1.0.x` can hide inside `index.html` (1.0.1 shipped exactly that bug).

## [1.0.3] — 2026-12-14

### Security
- **Releases are signed with a private key now.** 1.0.0–1.0.2 shipped with the public Android debug keystore (`androiddebugkey`, password `android`), which lives in every SDK installation — anyone could sign a `com.unityimg.tool` APK that installs over yours. From here on: 4096-bit RSA, alias `uas`, valid 10,000 days, DN `CN=Unity Asset Studio, O=lanternasset, C=CN`.

  Verify a download with `apksigner verify --print-certs`; the certificate SHA-256 must be
  `B3:7B:AA:99:6E:21:E7:FD:85:14:97:9C:A7:FE:9E:1A:84:A8:8F:05:1E:91:96:03:72:FA:8D:53:3F:42:89:71`.

- **This breaks in-place upgrades from 1.0.x** — different signing identity, so Android refuses the install. Uninstall the old build first; exports under `/storage/emulated/0/` are untouched, the project registry is not.
- `build.sh` reads `KS` / `KS_ALIAS` / `KS_PASS` / `KEY_PASS` and still falls back to the public debug key for self-builders who do not have a release key.

## [1.0.2] — 2026-12-14

### Added
- **Real launcher icon.** Five densities (48/72/96/144/192) of a dark tile with a green folder and three texture sheets. The old one was a 706-byte yellow folder that matched nothing.

### Fixed
- **The header version was hard-coded in the page.** `index.html` carried `const APP_VER = '0.9.35'`, so 1.0.x installs still printed `v0.9.35-test` no matter what the APK said. `AppBridge.versionName()` now hands the WebView the real `versionName`, and the `-test` suffix is gone.
- **Embedded installs were told to go use Termux.** The offline banner, its button ("唤醒 Termux 并启动"), the "copy start command" / "open Termux" buttons and the sprite-to-video tip (`pkg install ffmpeg`) all belong to the Termux era. In an embedded build the banner now reads "内置后端没起来" with a "重新拉起后端" button that calls `startBackend()` directly, and the Termux-only buttons are hidden.
- Another leftover name: an `alert()` still asked the user to let "素材导出解密" run Termux commands.

## [1.0.1] — 2026-12-14

### Fixed
- **The app called itself 素材导出解密.** `android:label` and the in-app `<h1>` now read **Unity Asset Studio**; the launcher icon no longer looks like a cracking tool.
- **Version numbers disagreed.** `MainActivity` hard-coded `UAL_VER = "0.9.35"` in two places, so a 1.0.x install still reported v0.9.35 in the header. The shell now reads its own `versionName` from `PackageInfo`, and the backend fallback is `1.0.1`.
- **No way to switch to English.** The language button was injected by JS only if `#hapBtn` was found, and it sat at the far edge of the header where it could be clipped. It is now a static `<button id="langBtn">` in the header with a `toggleLang()` handler, so EN / 中文 is always one tap away.
- **Stale copy:** "音频解码为 WAV（需 Termux 装 vgmstream）" told embedded users to install Termux software they already ship with. Now "音频解码为 WAV（FSB5 → WAV）".

### Removed
- `libpybridge.so` (66 KB) and `PyBridge.java` — leftovers from the abandoned `Py_Initialize` approach, referenced by nothing. 276 → 275 native libs.

## [1.0.0] — 2026-12-14

**One APK, no Termux.** Install a 64 MB APK and the whole pipeline — CPython, Pillow, UnityPy, ffmpeg, vgmstream and a native texture decoder — runs inside the app.

### Added
- **Embedded runtime.** CPython 3.14 + Pillow 13.0 + UnityPy 1.25.4 + ffmpeg 9.1 + vgmstream r2168 ship as `assets/runtime.zip` and unpack to the app's private dir on first launch. The interpreter starts by `exec`-ing `lib/arm64-v8a/libpy314.so`; `Py_Initialize` inside the app process crashes on device, so that route is retired for good.
- **Native texture decoder shipped prebuilt.** `libtexdec.so` is cross-compiled with NDK r27c and bundled, so ETC / ETC2 / ASTC / PVRTC / BC / ATC / Crunch decode in C. Single ASTC 1024×1024: 7.0 s → 0.077 s (90×); PVRTC: 7.1 s → 0.047 s (150×).
- **Speed presets** (fast / normal / small) on both the Export and APK-direct screens. They set PNG compression level, PNG save threads and audio threads, and each states its price in the UI (fast: 20–50 % larger PNGs for ~1.8–2.5× speed).
- **Lazy UnityPy import.** The HTTP port listens first, UnityPy warms up on a background thread, so the UI connects in ~0.3 s instead of waiting out the interpreter.
- **Runtime self-check**, 11 checks: interpreter, Pillow round-trip, UnityPy, native decoder plus a real BC1 block decode, dlopen of the three big libs, ffmpeg run and a real encode, vgmstream, output-dir writability.
- **Log pane**: auto-scroll follows only when you are already at the bottom, plus a "Jump to latest" pill and a **Copy log** button (native clipboard through the Java bridge, two JS fallbacks).
- **i18n pass 2**: the self-check panel is fully bilingual now (it was injected DOM that bypassed the translation layer), plus 27 missing strings and 9 regex rules for dynamically assembled decoder messages.

### Fixed
- **3,681 phantom "empty references".** `_apk_extract()` renamed duplicate names to `xxx_2.assets.resS` while flattening an APK into the staging dir. Unity finds external texture streams by the exact `m_StreamData.path`, so every renamed file silently broke its textures. Names are never rewritten now. Same game: 668 → 4,702 assets, 3,681 → 2 empty references (the 2 left are `Font Texture` placeholders with `size=0`).
- `_lzma` picked up the system's trimmed liblzma and failed with `cannot locate symbol "lzma_check_is_supported"`; the bundled copy is now `liblzma_ual.so` with `--replace-needed` applied.
- Added the `attr` compat shim that `attrs` 2.x no longer guarantees (`ModuleNotFoundError: No module named 'attr'`).
- Termux's brotli is two loose files rather than a directory, so it never matched the tar pattern; both are bundled now.
- `T_STAT` reported 0.0 s for decode/save when the thread pool was in use.
- Shell/backend version could disagree; `UAL_VER` is injected by the Java launcher.

### Changed
- The embedded build uses ports 18080–18085 so it never attaches to a leftover Termux backend; `/api/status` reports `env` (`embedded` / `termux`) and `prefix`.
- App is **arm64-v8a only**.

### Numbers (iQOO Neo11, one 4.7k-asset game)

| Run | Time | Assets |
|---|---|---|
| First Termux version | 30+ min | — |
| Termux, tuned | 618.3 s | 4,698 |
| Embedded, speed = fast | 93.4 s | 4,702 |

## 0.9.32

### Changed
- Backend picks a free port in 8080-8085 instead of hard-failing on 8080; the shell passes the chosen port to both backend and UI
- Output root falls back from `/storage/emulated/0` to `~/storage/shared` when the former is not writable (no more `PermissionError` on start)
- Audio worker count adapts to CPU cores; `UAL_PNG_COMPRESS` / `UAL_AUDIO_JOBS` / `UAL_ROOT` / `UAL_PORT` can override the defaults

### Added
- `install.sh`: one-command backend setup (deps, per-package pip install with failure summary, port pick, health check)
- Frontend probes 8080-8085 and follows the backend-reported output root

### Fixed
- Placeholders no longer reference a specific test project

## [0.9.31] — 2026-12-13

### Added
- **Bilingual UI (Chinese / English).** Language follows the system locale on first launch; a toggle sits in the header. All 88 interface strings and 12 placeholders are mapped, plus runtime status text, decoder-core messages, leftover checks and every `alert` / `confirm` dialog.
- `?lang=en` / `?lang=zh` URL parameter to force a language.

### Notes
- Real output folder names (`_替换`, `_视频`, `贴图`, `Sprite`, `音频`) stay Chinese on disk; the English UI explains them in a footnote instead of renaming them.

## [0.9.30] — 2026-12-12

### Added
- Three-stage timing report (`T_STAT`): object read / texture decode / PNG save, printed at the end of a run.
- `_SAVE_JOBS` saving thread pool, so PNG compression no longer blocks the decode loop.
- `peek_name()` fast path: on a resumed run, existing outputs are skipped by name without decoding.
- Front-end `busyBtn()` — "check leftovers" / "clean leftovers" now show a busy state.

### Fixed
- Progress could exceed 100% (`STATE["processed"] = idx + 1`).
- Disk writes on every object caused I/O storms; progress is now flushed on a timer (1.5 s state, 3 s log).

## [0.9.29] — 2026-12-12

### Added
- `faulthandler` now writes native crashes to `~/.unity_crash.log` instead of dying silently.

## [0.9.28] — 2026-12-12

### Added
- Memory guard: `RSS_LIMIT_MB = 1400` with `_drop_tex_cache()`, so long runs on large packages no longer get killed by the OS.

## [0.9.26] — 2026-12-11

### Added
- Texture decode pipeline uses the self-compiled `libtexdec.so` when available (ETC / ETC2 / ASTC / PVRTC / BC / ATC / Crunch), roughly 90–150× faster than pure Python.

### Fixed
- PNG compression level had no measurable effect (level 1 ≈ level 3, 20–21 ms); the real bottleneck was single-threaded texture decode.
