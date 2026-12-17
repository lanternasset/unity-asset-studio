# 原生纹理解码库源码

`libtexdec.so` 的完整 C/C++ 源码。APK 里没有 `.so` 文件——后端在真机首次用到纹理解码时，把源码解到 `~/.unity_native/src`，用设备上的 `clang++` 现场编译：

```bash
clang++ -std=c++11 -O3 -fno-strict-aliasing -shared -fPIC -I. \
  astc.cpp pvrtc.cpp etc.cpp bcn.cpp atc.cpp crunch.cpp unitycrunch.cpp wrapper.cpp \
  -o libtexdec.so
```

这条命令就是 `img_tool/unity_img_tool.py` 里 `_native_build()` 实际执行的参数。产物落在 `~/.unity_native/libtexdec.so`，通过 ctypes 调用。

x86 实测（1024×1024）：ASTC 7.0 s → 0.077 s（90×），PVRTC 7.1 s → 0.047 s（150×）。`tools/bench_apk.py --clean` 可复现。

## 这些文件从哪来

| 目录 / 文件 | 来源 |
|---|---|
| `astc.cpp` `bcn.cpp` `etc.cpp` `pvrtc.cpp` `atc.cpp` | [texture2ddecoder](https://github.com/K0lb3/texture2ddecoder)（MIT），去注释后内联 |
| `crunch/` `unitycrunch/` | Unity Crunch 解压实现，随 texture2ddecoder 一起分发 |
| `fp16/` `color.h` `endianness.h` | texture2ddecoder 的依赖头 |
| `wrapper.cpp` | 本项目自写：把各解码器包成统一 `extern "C"` 入口，供 ctypes 调用 |

上游 MIT，本项目改动限于裁掉未使用的编码路径与加上 `wrapper.cpp`。

## 为什么单独放在这里

APK 里的源码是 base64 压缩串（`unity_img_tool.py` 的 `NATIVE_ZIP_B64`），运行时才解开。那是**分发形态**，不是修改时的形态——AGPL-3.0 §1 要求 "the preferred form of the work for making modifications to it"，所以这份可读、可 diff、可直接编译的目录必须留在仓库里。

两者内容必须一致。校验：

```bash
python3 - <<'EOF'
import re, base64, io, zipfile, hashlib, os
src = open('img_tool/unity_img_tool.py', encoding='utf-8').read()
m = re.search(r'NATIVE_ZIP_B64\s*=\s*\(?(.*?)\)?\n\n', src, re.S)
b64 = ''.join(re.findall(r'"([A-Za-z0-9+/=]+)"', m.group(1)))
z = zipfile.ZipFile(io.BytesIO(base64.b64decode(b64)))
bad = [n for n in z.namelist()
       if hashlib.sha256(z.read(n)).hexdigest()
       != hashlib.sha256(open(os.path.join('native', n), 'rb').read()).hexdigest()]
print('MISMATCH:', bad if bad else 'none', '/ files:', len(z.namelist()))
EOF
```

输出 `MISMATCH: none` 即为同步。改了解码器源码之后，两边都要更新。
