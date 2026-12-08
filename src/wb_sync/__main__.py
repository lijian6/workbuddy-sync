# -*- coding: utf-8 -*-
"""统一启动入口：`python -m wb_sync`，也是打包成单文件 exe 的入口。

分发规则
    无参数            → 打开面板（首次运行会自动进入配置向导）
    ui / gui          → 打开面板（可带 --port）
    setup             → 打开面板并强制进入配置向导
    doctor/status/…   → 走命令行（供计划任务、脚本、自启动调用）
"""
from __future__ import annotations

import sys


def main(argv=None) -> int:
    from .utils import tame_console
    tame_console()          # 控制台编码兜底，必须早于任何 print
    args = list(sys.argv[1:] if argv is None else argv)

    if not args:
        from . import ui
        return ui.main([])

    head = args[0].lower()
    if head in ("ui", "gui"):
        from . import ui
        return ui.main(args[1:])
    if head in ("setup", "config", "configure"):
        from . import ui
        return ui.main(["--setup", *args[1:]])
    # 形如 `--port 9000` 的纯选项交给面板；-h/--version 仍归命令行
    if head.startswith("-") and head not in ("-h", "--help", "-v", "--version"):
        from . import ui
        return ui.main(args)

    from . import cli
    return cli.main(args)


if __name__ == "__main__":
    sys.exit(main())
