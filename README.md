# Unity Asset Studio

**One APK. Every texture, sprite and sound inside a Unity / Godot / Cocos / Ren'Py / RPG Maker game — pulled out on your phone. No root, no PC, no Termux.**

**English** | [简体中文](README.zh-CN.md)

[![License: AGPL v3](https://img.shields.io/badge/License-AGPL_v3-blue.svg)](LICENSE) ![Version](https://img.shields.io/badge/version-1.2.0--beta.27-orange) ![Arch](https://img.shields.io/badge/arm64--v8-only-blue)

![Overview](docs/screenshots/00-overview.png)

---

## Download

**Download the APK, install it, pick a package, get your assets. No PC, no environment to configure.**

`UnityAssetStudio-1.2.0-beta.27.apk` — 67.99 MB, arm64-v8a, Android 7.0+ — from [Releases](https://github.com/lanternasset/unity-asset-studio/releases).

First launch unpacks an 8.3 MB runtime to app storage (10–30 s on a phone, with its own progress overlay); after that the backend reaches HTTP in a few hundred ms — 273 ms on x86, see [Startup](#startup). No Termux, no pip, no clang, no root.

## Why a whole runtime in an APK

The desktop tools (AssetStudio, UABE) are fine — they just want the game package on a computer first, usually 2 GB and up. The phone options used to be root + Magisk, or a pile of scripts in Termux with `pkg install clang` and a 15-minute native build.

So the interpreter ships with the app:

```
┌─ APK · 67 MB · arm64-v8a ──────────────────────────────┐
│  WebView UI                6 tabs · 中文 / English      │
│  assets/runtime.zip  →  files/pyroot                   │
│      CPython 3.14 · Pillow 13.0 · UnityPy 1.25.4       │
│  lib/arm64-v8a/libpy314.so          the interpreter    │
│  lib/arm64-v8a/libffmpeg.so         video / audio      │
│  lib/arm64-v8a/libvgmstream_cli.so  FSB5 → WAV         │
│  lib/arm64-v8a/libtexdec.so         NDK C, textures    │
└────────────────────────────────────────────────────────┘
              ↓ exec + HTTP 127.0.0.1:18080
```

The interpreter is **not** embedded with `Py_Initialize` — that crashes on device every time. The app `exec`s `libpy314.so` as a real process. Android's W^X policy only locks writable `app_data_file`; the read-only install directory is still executable, so the interpreter runs straight out of `/data/app/`.

Pick a package → the engine is detected → only the needed data is unpacked into a temp dir → the normal export pipeline runs → output lands in `/storage/emulated/0/<task>/` and shows up in the asset browser. No full unpack: fast, and it doesn't eat your storage.

## Origin story

This began as a Python script that ran inside Termux: `pkg install clang`, compile a texture decoder on the phone, wait, then watch it chew through a 4.7k-asset game for thirty minutes. It worked, and it was miserable.

The decoder core got rewritten in C, vgmstream went behind a thread pool, and the same job dropped to 618 s. Still Termux in the background — `SIGSTOP`ped every ten seconds by the freezer, and a fresh `ModuleNotFoundError` every time a dependency moved.

So the dependencies moved into the APK. CPython, Pillow, UnityPy, ffmpeg, vgmstream and the C decoder now ship as 67 MB of app. Embedding the interpreter the documented way — `Py_Initialize` inside the app process — crashed on device three times before it was clear that route was dead. `exec`-ing the interpreter binary out of the read-only install directory worked on the first try.

Same game: 30 min → 618 s → 93 s. It isn't a script anymore.

## Numbers

| Run | Time | Assets |
|---|---|---|
| First Termux version (pure-Python decode) | 30+ min | — |
| Termux, tuned (native core + thread pools) | 618.3 s | 4,698 |
| **Embedded, speed = fast** | **93.4 s** | **4,702** |

Per-texture decode, single 1024×1024: **ASTC 7.0 s → 0.077 s (90×)**, **PVRTC 7.1 s → 0.047 s (150×)**, courtesy of the C core.

Honest caveat: the 93.4 s run reused an existing output folder and took the "skip what already exists" path — a clean cold run is slower.

Reproduce it yourself: `python3 tools/bench_apk.py --apk <path> --clean` prints `cold`; drop `--clean` to reuse the folder and get the `reuse` basis this table used. The script reads the number straight from `/api/status`, nothing is hand-timed.

## Startup

The UI doesn't wait for Python. `onCreate` calls `web.loadUrl()` first and only then starts the interpreter thread, so the WebView paints immediately and the backend comes up behind it. When it is up, the overlay goes away.

Measured on x86_64 Linux / CPython 3.12.11, 5 cold runs (`python3 tools/bench_start.py --runs 5`, basis = process start → first HTTP 200):

| | median | min | max |
|---|---|---|---|
| **1.2.0-beta.4** | **273 ms** | 263 ms | 289 ms |
| 1.2.0-beta.3 | 1275 ms | 1264 ms | 1306 ms |

The 1.0 s that came off was not magic. `/api/status` used to answer `"unitypy": bool(_boot_unitypy())`, which meant the first status request waited for the full UnityPy import — the single most expensive thing in the process. Now it reports `warming: true` and the import keeps going on its own thread. Import cost, for the record: bare interpreter 60 ms, `PIL.Image` 170 ms, the stdlib set (http.server / zipfile / plistlib / pickle) 94 ms, `PIL + UnityPy` 1269 ms.

In the app the unlock is now driven by the port, not by a sleep: the shell polls `127.0.0.1:<port>` every 60 ms and drops the overlay the moment it accepts a connection (20 s ceiling). Before this it was a flat `Thread.sleep(1500)` — a waste on fast devices and a lie on slow ones.

Two caveats, stated plainly: these are x86 numbers, an ARM phone will be slower; and this measures the backend reaching HTTP. The **first** launch also unpacks the 8.3 MB runtime to app storage, which is 10–30 s and shows its own progress overlay.

## Features

| Feature | Notes |
|---|---|
| **APK direct extraction** | Detects Unity / Godot / Cocos / Ren'Py / RPG Maker / Love2D / generic packages (Unreal `.pak` recognised, not unpacked), from an installed app or an on-disk APK |
| **Meshes** | `Mesh` → **`.glb` with its texture embedded**, not a bare `.obj`: the renderer's material chain (`MeshRenderer.m_Materials` → `Material.m_SavedProperties.m_TexEnvs`) is resolved against `Texture2D` first, so the exported model opens already textured. Vertex normals are generated when Unity's OBJ export omits them. Falls back to `.obj` if a mesh cannot be converted. Off by default because decompressing `m_CompressedMesh` is slow |
| **In-app 3D preview** | Tap a `.glb` in **Gallery → Models** and it opens in a full-screen viewer: drag to rotate, pinch to zoom, reset to the fitted camera, with face / vertex / mesh / texture counts and bounding-box size on screen. three.js r140 + GLTFLoader are bundled in the APK, so nothing is fetched at runtime and the viewer works offline |
| **Receipt per run** | `report.json` + `文件清单.txt` in the output folder: per-directory file and byte counts, elapsed time, the last 100 failure log lines, and a header check on every `.png/.wav/.obj/.json/.otf/.ttf` (empty files, fake PNGs and broken WAVs are named, up to 200). It is a receipt you can paste when asking for help, and the thing a benchmark can diff |
| **Every class, its own switch** | Eleven checkboxes, nothing bundled: textures, sprites, audio, FSB5→WAV, packaged media, TextAsset, Font, MonoBehaviour, Material, Shader, AnimationClip, Mesh. Old `misc` / `more` keys still expand the same way, so scripts written against beta.5 keep working |
| **Components** | `MonoBehaviour` → `.json` through the TypeTree, named after the real class (`m_Script` → `MonoScript.m_ClassName`, so you get `PlayerData_101.json`, not `MonoBehaviour_101.json`). No TypeTree → the raw bytes land as `.bytes` and the log says so |
| **Materials / shaders / clips** | `Material` and `AnimationClip` → TypeTree JSON (arrays over 300 entries collapse to `{_len, _head}` so a 5000-curve clip doesn't write a 40 MB file); `Shader` → the script body as `.shader` when it is text, `.dxbc` when it is DXBC, `.bin` otherwise |
| **Text & fonts** | `TextAsset` → `文本/` (extension picked from content: json / xml / csv / txt / png / bytes), `Font` → `字体/` as real `.ttf` / `.otf` |
| **Bundle containers** | Picking a `.xapk` / `.apks` / `.aab` unpacks its inner `base.apk`, `split_*.apk` and `.obb` and scans them together; OBB contents included |
| **Texture decoding** | ETC / ETC2 / ASTC / PVRTC / BC / ATC / Crunch in native C, 90–150× faster than pure Python |
| **Container formats** | PKM / PVR / KTX2 (Basis UASTC) |
| **Audio** | AudioClips dumped as-is; FSB5 containers decoded to WAV through vgmstream |
| **Speed presets** | Fast / normal / small — sets PNG compression, PNG save threads and audio threads, and says what each one costs (fast: 20–50 % bigger PNGs for ~1.8–2.5× speed) |
| **Texture replacement** | Scan the texture list, point at a new PNG, repackage — the original APK is never touched |
| **RPG Maker decryption** | Finds `encryptionKey` in `System.json` automatically, three fallback strategies |
| **Sprite sheet → video** | FFmpeg compositing, optional audio track |
| **Asset browser** | Pinch-zoom lightbox, audio player, type filters, filename search |
| **Resumable runs** | Interrupted? Existing outputs are skipped by name without decoding, so a re-run takes seconds |
| **Self-check** | 54 checks in six layers L0–L5: L0 runtime (interpreter, Pillow round-trip, UnityPy, native texture decoder — a real BC1 block compared pixel by pixel, because the library's return code carries no error signal — dlopen of the three big libs, ffmpeg run and real encode, vgmstream CLI plus an embedded CRI ADX decoded to WAV, output dir, startup time); L1 container and engine detection with negative cases; L2 export (components, materials, shaders, GLB structure, export receipt, space preflight, library MIME, texture linking, artifact integrity, texture downscale for phone preview, log folding, a static audit that every `%`-format has matching argument counts); L3 stream data and merging (`.resS` registration, merged vertex-table alignment, texture full chain mock→PNG→GLB, a hand-built UnityFS v6 fixture for external stream data, a real 4×4 BC1 block decoded through `texture2ddecoder`, texture hard-gate positive and negative cases, fallback injection when archspec is missing); L4 frontend and shell (i18n coverage, library category rules, path-traversal guard); L5 concurrency and cleanup (save pool reporting no false failures, 7 HTTP routes, 4-thread concurrent API, resume). Each check gets its own temp dir and cleans up; SKIPs are counted separately with a reason. 54 checks, PASS=51 and SKIP=3 on a real arm64 device in 4.2 s (the three SKIPs are x86-only native paths); progress is `k/N`, and the report lands in `Download/UnityAssetStudio-selfcheck.txt` and `.json` with expected/actual/error-type/stack per check, copyable in one tap |

## Screenshots

| Home | Asset browser |
|---|---|
| ![](docs/screenshots/01-home.png) | ![](docs/screenshots/02-gallery.png) |

| Package selection | Extraction result |
|---|---|
| ![](docs/screenshots/03-apk-select.png) | ![](docs/screenshots/04-apk-result.png) |

The gallery shot is a real run: 2,086 textures + 2,081 sprites + 563 audio clips in one pass.

### Supported engines

| Engine | What comes out | Depth |
|---|---|---|
| **Unity** (Mono / IL2CPP) | Texture2D, Sprite, AudioClip; AES-128 encrypted bundles with a key | full |
| **Godot 3 / 4** | `.stex` / `.ctex` payloads, audio streams, raw images | full |
| **Cocos Creator / Cocos2d-x** | `.plist` atlases cut into individual frames (trimmed and rotated frames reconstructed to source size), images, audio | atlases |
| **Ren'Py** | `.rpa` archives — RPA-2.0 / 3.0 / 3.2 — images, audio, scripts, fonts | archives |
| **RPG Maker MV / MZ** | asset copy plus `.rpgmvp` / `.png_` decryption, key auto-detected | full |
| **Love2D** | `.love` (a zip) images and audio | archives |
| **Unreal** (`.pak`) | recognised and named in the engine readout; **not unpacked yet** | detect |

Anything the engine table misses still falls through to a generic pass that pulls every ready-made png / jpg / webp / ogg / mp3 / m4a out of the package.

## Compatibility

Filled by users, one line per working (or failing) combination. If your device is not here, an issue with the two numbers is more useful than a star.

| Device | Android | Engine | Result |
|---|---|---|---|
| iQOO Neo11 | 15 (OriginOS 6) | Unity IL2CPP | 4,702 assets, 93.4 s |
| iQOO Neo11 | 15 (OriginOS 6) | RPG Maker MV | decrypt + audio decode ok |

To add a row: open the self-check panel (bottom-right `Self-check`), copy the summary line, and mention the engine — [new issue](https://github.com/lanternasset/unity-asset-studio/issues/new/choose). Known failures are listed under [Known limitations](#known-limitations).

## Usage

1. Open the app. The header turns green with `v1.1.0` once the backend is up (usually < 1 s).
2. **APK 直解** tab → pick a package → name the task → tick what you want → start.
3. Check progress in the log pane: it follows the tail only while you're at the bottom, so scrolling back to read something actually works. **Copy log** grabs the whole thing.
4. Browse results in **素材库**, or find them in your file manager.

If something's wrong, the bottom-right **自检** button runs the 51-check report and saves it to `Download/UnityAssetStudio-selfcheck.txt` — that's the first thing to read, and the first thing to attach to a bug report.

## Termux mode (optional)

Still supported, and it's how you'd run this on a non-arm64 device or hack on the code:

```bash
pkg install -y python clang lld llvm ffmpeg git unzip
git clone https://github.com/lanternasset/unity-asset-studio.git
cd unity-asset-studio
bash install.sh                       # deps + backend + port check
cp img_tool/unity_img_tool.py ~/unity_img_tool.py
bash unity_tool.sh start              # then leave Termux in the background
```

The APK probes 18080–18085 for the embedded backend and 8080–8085 for Termux, so both can coexist. `status` reports which one it found.

## Release channels

Versions are semantic, not a build counter. `1.2.3` means: major = incompatible change, minor = new capability, patch = bugfix only.

| Channel | Looks like | versionCode | Where |
|---|---|---|---|
| **Stable** | `1.1.0` | `10100999` | the release marked *Latest* |
| **Beta** | `1.2.0-beta.27` | `10200027` | releases marked *Pre-release* |
| Alpha | internal only | — | drafts, not published |

`versionCode` is derived from `versionName` by `build.sh`, so nobody can hand-maintain a counter that drifts:

```
versionCode = MAJOR*10,000,000 + MINOR*100,000 + PATCH*1,000 + pre
pre = 999 for stable, 1..998 for beta/alpha/rc
```

That makes `1.2.0-beta.27` install over `1.2.0-beta.7`, and `1.2.0` install over any `1.2.0-beta.*`, while `1.2.0-beta.27` can never overwrite `1.2.0`. The header shows an orange `BETA` next to the version whenever a pre-release suffix is present.

Stable builds are cut only when a beta line has been sitting without a new bug for a while. Bugfixes that must reach stable users go out as `1.1.x`; everything else accumulates on the next beta.

## Build from source

Needs JDK 17+, Android SDK build-tools 33, and `img_apk/libs/arm64-v8a/` — the 275 prebuilt `.so` files (CPython, ffmpeg, vgmstream, `libtexdec.so`) are **not** in git, ~144 MB is too much for a repo. Releases carry the built APK instead.

```bash
cd img_apk
cp build.env.example build.env        # point at your SDK
APP_VER=1.1.0 bash build.sh
```

The chain is `ecj + d8 + aapt2 + apksigner` by hand — no Gradle, no NDK project, no Android Studio. Toolchain versions, how those 275 objects are produced, the `runtime.zip` layout and the `RT_STAMP` rule are in **[BUILDING.md](BUILDING.md)**.

## Known limitations

- **arm64-v8a only.** Every phone sold since ~2018, but not emulators on x86 hosts.
- **Compressed textures can't be written back.** ASTC/ETC/DXT can't be re-encoded on device, so replacement supports uncompressed textures and PNG write-back only.
- **APK direct extraction doesn't resume.** Each run re-unpacks into a temp dir. The **导出素材** tab does resume.
- **Termux mode only: the Android 12+ app freezer.** In the background Termux gets `SIGSTOP`ped after ~10 s; set battery usage to "Unrestricted" for both apps. The embedded build has no such issue.
- **Some fonts have no pixels.** Unity's `Font Texture` placeholders report `size=0`; they show up as empty references and there is nothing to extract.

## Signing

From 1.0.3 on, releases are signed with a private 4096-bit RSA key — **not** the public Android debug key that 1.0.0–1.0.2 used. Check any download:

```bash
apksigner verify --print-certs UnityAssetStudio-1.1.0.apk
```

The certificate SHA-256 must be exactly:

```
B3:7B:AA:99:6E:21:E7:FD:85:14:97:9C:A7:FE:9E:1A:84:A8:8F:05:1E:91:96:03:72:FA:8D:53:3F:42:89:71
```

If it doesn't match, the file did not come from this project.

Every `1.2.0-beta.x` pre-release is signed with that same key as well — the debug key has not been used since 1.0.2, so there is no "debug build" floating around that could cover-install over the real one.

**1.0.3 changes the signing identity**, so Android refuses to install it over 1.0.x. Uninstall the old build first — files under `/storage/emulated/0/` survive, the project registry in app data does not.

Self-builders: `bash build.sh` alone still signs with the public `keystore/debug.keystore`. To make your build install over an official one, sign with the release key:

```bash
KS=/path/to/uas-release.jks KS_ALIAS=uas KS_PASS=... KEY_PASS=... bash build.sh
```

## Legal

This tool only parses file formats; it ships with no game assets. Use it on apps **you own or have purchased**, for personal backup, study or modding. No piracy, no redistribution, no commercial use. The repository and its releases contain no game assets.

## License

[AGPL-3.0](LICENSE). Derivatives — including one offered to others as a network service — must stay AGPL-3.0. **Closed-source commercial use needs written permission.**

## Third-party components

See [THIRD_PARTY.md](THIRD_PARTY.md). Key dependencies: [UnityPy](https://github.com/K0lb3/UnityPy) (MIT), [vgmstream](https://github.com/vgmstream/vgmstream), [FFmpeg](https://ffmpeg.org/) (LGPL), CPython (PSF).
