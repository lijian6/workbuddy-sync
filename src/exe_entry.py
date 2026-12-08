#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""单文件 exe 的入口脚本（只给 PyInstaller 用）。

为什么不直接把 src/wb_sync/__main__.py 当入口：那个文件用的是包内相对
导入（`from . import ui`），被 PyInstaller 当作顶层脚本执行时没有包上下文，
导入会失败。这里显式从包导入，语义清楚，也便于在打包前单独试跑。
"""
import sys

# 控制台编码兜底，必须放在任何 print 之前。
# 打包后输出被重定向（管道/文件）时，Windows 会退回 ANSI 代码页（中文区是 cp936），
# 一旦打印 cp936 表示不了的字符（如对号、告警符、带 emoji 的路径）就抛
# UnicodeEncodeError 直接把进程打挂 —— 源码模式下 wb_sync.py 垫片已经这么做了，
# 但 exe 走的是本文件，少了这段就会出现"源码能跑、exe 崩"的差异。
# 策略：保留控制台原本的编码（cmd 里中文照旧），只把无法编码的字符降级成 ?；
# 只有在编码是 ascii 这种明显不可用时才换成 utf-8。
for _stream in (sys.stdout, sys.stderr):
    try:
        _enc = (_stream.encoding or "").lower()
        if _enc in ("", "ascii", "ansi_x3.4-1968"):
            _enc = "utf-8"
        _stream.reconfigure(encoding=_enc, errors="replace")
    except Exception:
        pass

from wb_sync.__main__ import main

if __name__ == "__main__":
    sys.exit(main())
