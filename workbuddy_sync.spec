# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller 打包配置：单文件 exe（自带 Python 运行时，目标机无需装任何依赖）。

    python -m PyInstaller --clean --noconfirm workbuddy_sync.spec

产物：dist/WorkBuddySync.exe

要点
    · datas 把 default-manifest.json 放进 `wb_sync/` 子目录 —— 与
      config.resource_dir() 在冻结模式下的查找位置一致。
    · 清单仍可被 exe 同级的 default-manifest.json 覆盖（改同步范围不用重打包）。
    · 排除 tkinter / unittest / pydoc 等纯开发期模块，只为减小体积；
      不要排除 email / html —— http.server 依赖它们。
"""
from pathlib import Path

import sys

ROOT = Path(SPECPATH)

#: 图标：assets/workbuddy-sync.ico，由 tools/make-icon.py 生成（6 个尺寸：16–256）。
#: Windows 会从中挑最合适的一档：任务栏 32、资源管理器 16/48、大图标 256。
ICON = ROOT / "assets" / "workbuddy-sync.ico"

# 关键：仓库根目录有个 wb_sync.py 垫片，与 src/wb_sync/ 包同名。PyInstaller 会把
# 「入口脚本所在目录」放在搜索路径最前面，所以入口脚本必须放在 src/ 里 —— 若放在
# 仓库根目录，`import wb_sync` 会解析到那个单文件垫片，hiddenimports 全部报
# "not found"，打出来的 exe 里根本没有引擎代码（能生成、但一跑就崩）。
ENTRY = ROOT / "src" / "exe_entry.py"
sys.path.insert(0, str(ROOT / "src"))

a = Analysis(
    [str(ENTRY)],
    pathex=[str(ROOT / "src")],
    binaries=[],
    datas=[(str(ROOT / "src" / "wb_sync" / "default-manifest.json"), "wb_sync")],
    hiddenimports=[
        "wb_sync.ui",
        "wb_sync.cli",
        "wb_sync.setup",
        "wb_sync.platform_win",
        "wb_sync.autostart",      # 开机自启（winreg，只在函数里 import）
    ],
    hookspath=[],
    runtime_hooks=[],
    excludes=[
        "tkinter",
        "unittest",
        "pydoc",
        "doctest",
        "pdb",
        "lib2to3",
        "test",
    ],
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="WorkBuddySync",
    icon=str(ICON) if ICON.is_file() else None,
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    runtime_tmpdir=None,
    console=True,
    disable_windowed_traceback=False,
)
