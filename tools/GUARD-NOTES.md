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
| 1 | `--strict` 且存在新增 FAIL / 新增 WARN(`--fail-on-warn`) / SKIP |
| 3 | `--update-baseline` 被棘轮拒绝（基线会变大） |

## 三条硬规矩

1. **SKIP 不等于通过。** `--strict` 下 SKIP 也算失败，`--allow-skip` 才放行。
   `DYN_SKIP_ARCH` 这类"跨架构没跑"必须是红的，否则等于检查不存在。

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

## 当前规则清单（新增部分）

| 规则 | 级别 | 拦什么 |
|------|------|--------|
| `PY_APK_ENTRY_ISFILE` | FAIL | 入口用 `isfile` 判死，解压后的 xapk 目录被拒 |
| `UI_XAPK_MISLEADING_COPY` | FAIL/WARN | 后端支持整包自动拆，前端却在教用户先解压 |
| `SELFCHECK_XAPK_COVERAGE` | FAIL | 自检缺关键项断言（被顺手删掉） |
| `VER_VERSIONCODE_FORMULA` | FAIL | versionCode 与 versionName 推导结果不符 |
| `APK_SIGNER_MISMATCH` | FAIL | 签名证书 SHA-256 与期望不符 |
| `APK_SIGNER_NO_TOOL` | SKIP | 找不到 apksigner（strict 下会拦） |
| `JS_DUP_DECL` | WARN | 每文件一条汇总，message 固定，明细在 evidence |
