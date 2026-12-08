#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""单文件 exe 的入口脚本（只给 PyInstaller 用）。

为什么不直接把 src/wb_sync/__main__.py 当入口：那个文件用的是包内相对
导入（`from . import ui`），被 PyInstaller 当作顶层脚本执行时没有包上下文，
导入会失败。这里显式从包导入，语义清楚，也便于在打包前单独试跑。
"""
import sys

from wb_sync.__main__ import main

if __name__ == "__main__":
    sys.exit(main())
