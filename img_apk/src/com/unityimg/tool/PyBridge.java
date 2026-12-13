package com.unityimg.tool;

/**
 * 进程内 Python 运行时桥。
 * libpybridge.so 负责 dlopen libpython3.14.so（Origin: Termux 构建的 CPython 3.14），
 * 设好 PYTHONHOME/PYTHONPATH 后直接 Py_Initialize + 跑脚本。
 * 不需要 Termux，不需要 exec，不写私有目录的可执行文件，规避 Android 10+ 的 W^X 限制。
 */
public final class PyBridge {
    static {
        System.loadLibrary("pybridge");
    }

    private PyBridge() {}

    /**
     * 阻塞直到脚本返回（我们的后端是 serve_forever，所以基本不会返回）。
     *
     * @param home    运行时根目录（里面有 lib/python3.14/...）
     * @param script  要执行的 .py 绝对路径
     * @param workdir 工作目录（同时作为 HOME）
     * @param logfile stdout/stderr 落盘位置
     * @param port    后端端口，写入 UAL_PORT
     * @param root    输出根目录，写入 UAL_ROOT
     * @return 0 表示进程内解释器已启动；负数表示失败码
     */
    public static native int start(String home, String script, String workdir,
                                   String logfile, int port, String root, String libdir);

    /** 仅检查 libpython 能否 dlopen（0 成功，-1 失败），用于界面自检。 */
    public static native int probe(String libdir);
}
