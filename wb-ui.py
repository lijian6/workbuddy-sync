# -*- coding: utf-8 -*-
"""便携模式的面板启动薄垫片。

真实实现在 src/wb_sync/ui.py；这里只把 src 挂到 sys.path 再转交，
好让双击 wb-ui.cmd / 开机自启 vbs 继续用同一个文件路径启动面板。
"""
import os
import sys
from pathlib import Path

# 与 wb_sync.py 保持一致：管道/重定向时输出编码不可控，先兜底再打印。
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

sys.dont_write_bytecode = True

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE / "src"))

# 便携模式：清单用本目录那份（可直接编辑）。少了这一步，双击 wb-ui.cmd 打开的面板
# 会读包内清单，而命令行走的是本目录清单 —— 同一个程序两套同步范围。
if (_HERE / "default-manifest.json").is_file():
    os.environ.setdefault("WB_SYNC_MANIFEST_DIR", str(_HERE))

from wb_sync.ui import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
