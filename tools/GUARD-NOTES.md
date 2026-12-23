# 门禁使用说明

## 跑法

```
python3 tools/code_guard.py --repo . --selfcheck-py img_tool/selfcheck.py \
    --baseline tools/guard_baseline.json --json build/guard_static.json
```

带 APK 的完整跑法（含签名指纹）：

```
ANDROID_HOME=/path/to/android-sdk \
python3 tools/code_guard.py --repo . --selfcheck-py img_tool/selfcheck.py \
    --baseline tools/guard_baseline.json \
    --apk img_apk/UnityAssetStudio-X.Y.Z.apk \
    --expected-md5 <md5> --expected-size <bytes> \
    --expected-signer-sha256 b37baa99...428971
```

## 退出码

| rc | 含义 |
|----|------|
| 0 | 通过（或没开 `--strict`） |
| 1 | `--strict` 且存在新增 FAIL / 新增 WARN(`--fail-on-warn`) / 非豁免 SKIP |
| 3 | `--update-baseline` 被棘轮拒绝（基线会变大） |

`build.sh` 接的是 `if ! python3 ... --strict; then` —— **任何非零退出都算失败**，
不只 rc=3。棘轮拒绝和严格失败都拦在打包之前，不会出现"基线拒写但包照出"。

## 三条硬规矩

1. **SKIP 不等于通过。** `--strict` 下 SKIP 也算失败，`--allow-skip` 才放行。
   `DYN_SKIP_ARCH` 这类"跨架构没跑"必须是红的，否则等于检查不存在。

   唯一例外写在代码里的 `SKIP_EXEMPT = {"APK_SIGNER_NO_TOOL"}`：本地/CI 没装
   apksigner 属于**环境缺工具**，不是代码问题。这类不拦 rc，但会在输出里打
   `[豁免] APK_SIGNER_NO_TOOL ... (环境缺工具, 不计入严格失败)`，不静默。
   要豁免新的 SKIP 必须改这个集合，改一次审计一次，不能靠 `--allow-skip` 一把梭。

2. **`--fail-on-warn` 只算新增。** 存量 WARN 已经在基线里认过账，
   再算一遍会让基线机制直接失效。

3. **基线只许降或持平。** `--update-baseline` 遇到某类问题比旧基线多就拒写(rc=3)，
   逐条列出增长项；确认是历史包袱再加 `--force`。

## 静默 except 的两个口径

`code_guard.py` 的 `PY_SILENT_EXCEPT` + `PY_SILENT_CONTINUE` 统计**整个仓库**，
按 severity 分两类（FAIL / WARN）；`selfcheck.py` 第 50 项只数
`unity_img_tool.py` 主文件里的静默点。两个数字天然不同，不是打架。

- 门禁：64 (EXCEPT) + 16 (CONTINUE) = 80，含 tools/ 与 selfcheck.py 全仓
- 自检：`SILENT_BASELINE = 72` 为上限（只许降不许升），实际值随源码浮动

两边不是同一个分母，别拿一个数去质疑另一个。

**以谁为准：`code_guard.py`。** 它扫全仓、每条带文件行列和 evidence，是唯一
可以当事实引用的数字；`selfcheck.py` 的 `SILENT_BASELINE = 72` 只是手机端跑
起来时的哨兵上限，故意只数 `unity_img_tool.py` 主文件（手机上没有 tools/ 的
可执行上下文）。所以自检写 71、门禁写 80 不是打架，是分母不同 —— 要核实数量
只认门禁的明细，自检那一项只负责"别涨"。

## 当前规则清单（新增部分）

| 规则 | 级别 | 拦什么 |
|------|------|--------|
| `PY_APK_ENTRY_ISFILE` | FAIL | 入口用 `isfile` 判死，解压后的 xapk 目录被拒 |
| `UI_XAPK_MISLEADING_COPY` | FAIL/WARN | 后端支持整包自动拆，前端却在教用户先解压 |
| `SELFCHECK_XAPK_COVERAGE` | FAIL | 自检缺关键项断言（被顺手删掉） |
| `VER_VERSIONCODE_FORMULA` | FAIL | versionCode 与 versionName 推导结果不符 |
| `APK_SIGNER_MISMATCH` | FAIL | 签名证书 SHA-256 与期望不符 |
| `APK_SIGNER_NO_TOOL` | SKIP | 找不到 apksigner（唯一豁免项，打印但不拦 rc） |
| `JS_DUP_DECL` | WARN | 每文件一条汇总，message 固定，明细在 evidence |

## 自检关键项清单（`scan_selfcheck` 的 `must`，13 项）

门禁会检查自检里这些断言是否还在，被顺手删掉就报 `SELFCHECK_XAPK_COVERAGE`：

`_apk_entry_ok` · `XAPK 容器展开` · `entry_bad` · `nope.apk` · `relative/` ·
`贴图硬门槛` · `兜底注入` · `依赖闭包` · `扫描白名单` · `_apk_find([_sc])` ·
`多分包探针` · `split_config.arm64_v8a.apk` · `_mod_fingerprint`

后 5 项是 beta.35 补的。只钉项名不够——PLAN 里留个名字、实现被删照样"有"，
所以同时钉住实测调用（`_apk_find([_sc])`）和夹具特征（`split_config.arm64_v8a.apk`
只在 split 里写字段、`_mod_fingerprint` 直接查函数对象）。

## 签名校验实测（beta.35 包，68,009,626 B / md5 fbbe39d8…）

| 场景 | rc | 结果 |
|------|----|------|
| 正常指纹 | 0 | FAIL=0 新增，存量 84 |
| 无 apksigner | 0 | `[SKIP]` + `[豁免]` 两行都打，不拦 |
| 指纹差 1 位 | 1 | `APK_SIGNER_MISMATCH`，`[严格] 1 条新增 FAIL` |
