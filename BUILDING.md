# Building

Two categories of things live in this repo, and only one of them is comfortably reproducible:

- **Source** — Java shell (`img_apk/src`), WebView frontend (`img_apk/assets/www`), Python backend (`img_tool/`). All in git, all rebuildable with one command.
- **Binaries** — 275 `.so` files, ~144 MB, plus the 8 MB `runtime.zip`. Not in git. See [Native libraries](#native-libraries) and [runtime.zip](#runtimezip) for what they are and how to get them.

There is no Gradle and no NDK project. The APK is built by hand-wiring `ecj + d8 + aapt2 + apksigner`.

## Toolchain

| Piece | Version used | Notes |
|---|---|---|
| JDK | 17 | `java -version` |
| Android build-tools | 33.0.3 | provides `aapt2`, `d8`, `apksigner`, `zipalign` |
| Android platform | android-33 | `platforms/android-33/android.jar` |
| Eclipse compiler | ECJ 3.33.0 | `build.sh` downloads it to `img_apk/build/ecj.jar` on first run |
| Python | 3.9+ | only for helper scripts, not for the app |
| Node | 18+ | optional; gates inline-script syntax before packaging |
| zip, curl, unzip | any | — |
| patchelf | 0.18 | only if you regenerate native libraries |

`ANDROID_HOME` (or `ANDROID_SDK_ROOT`) must point at the SDK.

## 1. Get the binaries

A clone has no `img_apk/libs/` and no `img_apk/assets/runtime.zip`, because `.gitignore` excludes them. The fastest way to fill both is to take them out of a release APK — that is the same artifact, byte for byte:

```bash
mkdir -p /tmp/uas && cd /tmp/uas
unzip -o ~/Download/UnityAssetStudio-1.1.0.apk 'lib/arm64-v8a/*' 'assets/runtime.zip'

cp -r /tmp/uas/lib                    <repo>/img_apk/          # → img_apk/lib/arm64-v8a/
cp /tmp/uas/assets/runtime.zip        <repo>/img_apk/assets/
```

If you want to regenerate them from scratch instead, see the two sections further down.

## 2. Build

```bash
cd img_apk
cp build.env.example build.env     # or export the variables below
```

| Variable | Default | Meaning |
|---|---|---|
| `ANDROID_HOME` | `$HOME/android-sdk` | SDK root |
| `APP_VER` | value in `AndroidManifest.xml` | also written into the page's `APP_VER` fallback |
| `OUT` | `UnityAssetStudio_v$APP_VER.apk` | output file |
| `KS` / `KS_ALIAS` / `KS_PASS` / `KEY_PASS` | `keystore/debug.keystore` / `androiddebugkey` / `android` | **the default is the public debug keystore**; pass your own key for anything you distribute |

```bash
export ANDROID_HOME=$HOME/android-sdk
KS=/path/to/release.jks KS_ALIAS=uas KS_PASS=... KEY_PASS=... \
  APP_VER=1.0.5 OUT=UnityAssetStudio-1.1.0.apk bash build.sh
```

The script runs seven stages:

| Stage | Command | Result |
|---|---|---|
| 1 | `ecj` | `*.class` from `src/` |
| 2 | `d8` | `classes.dex` |
| 3 | `aapt2 compile` + `aapt2 link` | resources + manifest (`--min-sdk-version 24 --target-sdk-version 33`) |
| 4 | link | base APK |
| 5 | zip inject | `classes.dex` + everything under `assets/` (including `runtime.zip`) |
| 6 | `zipalign -f 4` | aligned |
| 7 | `apksigner sign` | signed |

Before stage 1 it also copies `versionName` from `AndroidManifest.xml` into the frontend's `APP_VER` fallback, and runs `node --check` over every inline `<script>` — a missing comma in the 136-entry English dictionary once disabled the entire i18n block, and that class of bug now fails the build instead of shipping.

Verify a build:

```bash
BT=$ANDROID_HOME/build-tools/33.0.3
$BT/apksigner verify --print-certs UnityAssetStudio-1.1.0.apk
$BT/zipalign -c 4 UnityAssetStudio-1.1.0.apk && echo aligned
```

## Native libraries

`img_apk/lib/arm64-v8a/` holds 275 objects: CPython 3.14, ffmpeg, vgmstream and the texture decoder as shared objects. They were taken from **aarch64 Termux packages** (`python`, `ffmpeg`, `libjpeg-turbo`, and the wheels for Pillow / numpy / UnityPy), unpacked from the `.deb` files, then rewritten so they load from an APK:

1. Deduplicate by `SONAME`, not by filename — Termux ships versioned copies (`libffi.so.8.1.4`) that all resolve to one name.
2. `patchelf --set-rpath '$ORIGIN'` on every object, so the loader finds siblings in the same directory.
3. Rename the interpreter binary: `patchelf --set-soname libpy314.so python3.14` → `lib/arm64-v8a/libpy314.so`. It is still a `PT_EXEC` ELF; the `.so` name is only there so `aapt2` keeps it and marks it uncompressed in the APK.

Two traps, both hit for real:

- **Do not use `patchelf --force-rpath`.** It rewrites the dynamic section in a way that breaks `PT_GNU_PROPERTY`; the linker then prints `unused DT entry: DT_RPATH` on every start and some objects fail to map.
- **`libavcodec.so` needs `libx265`, `libaom`, `libSvtAv1Enc`** and ~10 more, whether or not you use those codecs. Trimming them produces a binary that aborts on the first video call. Slimming ffmpeg means recompiling it, nothing less.

The helper scripts used for this (`pack2.py`, `pack_libs.py`, `fix_ext.py`) live in `build_embed/` in the development tree and are **not** published: they operate on a Termux rootfs the repo does not carry. They are listed here so the procedure is reproducible, not so that it is one command.

## runtime.zip

The Python half that is *not* compiled: stdlib, `site-packages`, and the backend script.

```
assets/runtime.zip
├─ lib/python3.14/…          stdlib (~1100 files)
├─ lib/python3.14/site-packages/…   Pillow, numpy, UnityPy, astc_encoder, etcpak…
├─ unity_img_tool.py         the backend (single file, ~6000 lines)
└─ selfcheck.py              the 11-item runtime probe
```

It is unpacked on first launch to `files/pyroot` and executed there. To repack:

```bash
cd build_embed/pyroot
zip -qr9 ../runtime.zip lib unity_img_tool.py selfcheck.py
cp ../runtime.zip ../../repo/img_apk/assets/
```

**Bump `RT_STAMP` in `MainActivity.java`** (`py314-pillow13-ffmpeg-rNN`) whenever you do. It is the only thing that tells an existing install its unpacked copy is stale; without the bump the app keeps running the old `pyroot` forever.

`img_tool/unity_img_tool.py` and `build_embed/pyroot/unity_img_tool.py` must stay identical — the repo copy is the source of truth, the pyroot copy is what gets zipped.


## CI (optional, you have to add this file yourself)

A workflow that builds from source needs the 144 MB of native objects, which are not in git. The trick is to take them out of the previous release instead — the release APK *is* the binary artifact:

```yaml
name: build-apk
on:
  workflow_dispatch:
  push:
    tags: ['v*']

jobs:
  build:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-java@v4
        with: { distribution: temurin, java-version: '17' }
      - name: Install build-tools 33
        run: |
          yes | "$ANDROID_HOME/cmdline-tools/latest/bin/sdkmanager" \
            "build-tools;33.0.3" "platforms;android-33" > /dev/null
      - name: Borrow binaries from the previous release
        env: { GH_TOKEN: '${{ secrets.GITHUB_TOKEN }}' }
        run: |
          gh release download --pattern '*.apk' --dir /tmp/rel
          APK=$(ls /tmp/rel/*.apk | head -1)
          unzip -o "$APK" 'lib/arm64-v8a/*' 'assets/runtime.zip' -d /tmp/x
          cp -r /tmp/x/lib img_apk/          # → img_apk/lib/arm64-v8a
          cp /tmp/x/assets/runtime.zip img_apk/assets/
      - name: Build (debug key — CI artifacts only, never publish these)
        run: cd img_apk && ANDROID_HOME="$ANDROID_HOME" bash build.sh
      - uses: actions/upload-artifact@v4
        with: { name: apk, path: img_apk/*.apk }
```

This file cannot be pushed with a token that lacks the `workflow` scope. Add it through the GitHub web editor and it will work; that is how the repo currently has no workflow.

## Why exec, not Py_Initialize

Embedding CPython in the app process crashes on device — three attempts, three different faults, all inside `libpython` during interpreter startup. `Py_Initialize` in a WebView host process with Android's linker namespaces is not a supported configuration.

`MainActivity` instead `exec`s `libpy314.so` as a real process and talks to it over `127.0.0.1:18080`. That works because of one line in the platform SELinux policy: `app.te` grants `x_file_perms` (`execute_no_trans`) on the app's install directory. W^X locks writable `app_data_file`; the read-only install directory stays executable. The interpreter therefore runs from `/data/app/…/lib/arm64/` and needs no copy, no `chmod`, no root.

## Versioning

- `android:versionCode` / `versionName` in `AndroidManifest.xml` are the **only** source. `build.sh` copies `versionName` into the page, and `AppBridge.versionName()` reads it back from `PackageInfo` at runtime.
- `versionCode` increases by 1 per release so upgrades install over each other. Changing the signing key breaks that (see README → Signing).
- `CHANGELOG.md` gets an entry per version; release notes are written separately for the user-facing "what changed for you".

## What is verified before a release

- `apksigner verify --print-certs` → signer DN must be `CN=Unity Asset Studio, O=lanternasset, C=CN`
- `zipalign -c 4` → aligned
- every inline script passes `node --check` (done by `build.sh`)
- on device: self-check panel reports 11/11, header shows the new version
