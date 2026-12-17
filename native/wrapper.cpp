// C 接口包装: 暴露 texture2ddecoder 的解码函数, 供 ctypes 调用
#include <stdint.h>
#include <stdlib.h>
#include "astc.h"
#include "etc.h"
#include "pvrtc.h"
#include "bcn.h"
#include "atc.h"
#include "crunch.h"
#include "unitycrunch.h"

extern "C" {

int texdec_astc(const uint8_t *d, long w, long h, int bw, int bh, uint32_t *out) {
    return decode_astc(d, w, h, bw, bh, out);
}
int texdec_etc1(const uint8_t *d, long w, long h, uint32_t *out) { return decode_etc1(d, w, h, out); }
int texdec_etc2(const uint8_t *d, long w, long h, uint32_t *out) { return decode_etc2(d, w, h, out); }
int texdec_etc2a1(const uint8_t *d, long w, long h, uint32_t *out) { return decode_etc2a1(d, w, h, out); }
int texdec_etc2a8(const uint8_t *d, long w, long h, uint32_t *out) { return decode_etc2a8(d, w, h, out); }
int texdec_pvrtc(const uint8_t *d, long w, long h, uint32_t *out, int two) {
    return decode_pvrtc(d, w, h, out, two);
}

int texdec_bc1(const uint8_t *d, uint32_t w, uint32_t h, uint32_t *out) { return decode_bc1(d, w, h, out); }
int texdec_bc3(const uint8_t *d, uint32_t w, uint32_t h, uint32_t *out) { return decode_bc3(d, w, h, out); }
int texdec_bc4(const uint8_t *d, uint32_t w, uint32_t h, uint32_t *out) { return decode_bc4(d, w, h, out); }
int texdec_bc5(const uint8_t *d, uint32_t w, uint32_t h, uint32_t *out) { return decode_bc5(d, w, h, out); }
int texdec_bc6(const uint8_t *d, uint32_t w, uint32_t h, uint32_t *out) { return decode_bc6(d, w, h, out); }
int texdec_bc7(const uint8_t *d, uint32_t w, uint32_t h, uint32_t *out) { return decode_bc7(d, w, h, out); }
int texdec_atc_rgb4(const uint8_t *d, uint32_t w, uint32_t h, uint32_t *out) { return decode_atc_rgb4(d, w, h, out); }
int texdec_atc_rgba8(const uint8_t *d, uint32_t w, uint32_t h, uint32_t *out) { return decode_atc_rgba8(d, w, h, out); }

// Unity Crunch / Crunch: 先解容器到 DXT/ETC 块, 再解成 RGBA。
// 返回 1 成功; fmt_out 回填容器内的块格式(0=DXT1, 1=DXT3, 2=DXT5, 3=ETC1)
int texdec_crunch(const uint8_t *d, uint32_t size, uint32_t w, uint32_t h,
                  uint32_t *out, int *fmt_out, int unity) {
    void *blk = 0;
    uint32_t blk_size = 0;
    bool ok = false;
    int fmt = 0;
    uint32_t cw = 0, ch = 0;
    if (unity) {
        if (!unity_crunch_info(d, size, &cw, &ch, &fmt)) return 0;
        ok = unity_crunch_unpack_level(d, size, 0, &blk, &blk_size);
    } else {
        if (!crunch_info(d, size, &cw, &ch, &fmt)) return 0;
        ok = crunch_unpack_level(d, size, 0, &blk, &blk_size);
    }
    if (fmt_out) *fmt_out = fmt;
    if (!ok || !blk) return 0;
    int rc = 0;
    if (fmt == 2 || fmt == 1) rc = decode_bc3((const uint8_t *)blk, w, h, out);
    else if (fmt == 0) rc = decode_bc1((const uint8_t *)blk, w, h, out);
    else if (fmt == 3) rc = decode_etc1((const uint8_t *)blk, (long)w, (long)h, out);
    delete[] (uint8_t *)blk;
    return rc;
}

// 给定 Crunch 数据, 只读容器头(不解包), 用于判断是不是 Crunch
int texdec_crunch_info(const uint8_t *d, uint32_t size, uint32_t *ow, uint32_t *oh, int *fmt_out) {
    if (unity_crunch_info(d, size, ow, oh, fmt_out)) return 1;
    if (crunch_info(d, size, ow, oh, fmt_out)) return 2;
    return 0;
}

}
