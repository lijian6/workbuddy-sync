# -*- coding: utf-8 -*-
"""通用工具：时间戳、文件摘要、体积格式化。

这里只放与程序状态无关的纯函数，任何模块都可以安全导入。
"""
from __future__ import annotations

import hashlib
import sys
from datetime import datetime
from pathlib import Path

#: 备份 / 冲突文件后缀里使用的时间戳格式
STAMP_FMT = "%Y%m%d-%H%M%S"


def tame_console() -> None:
    """让控制台输出永不因编码抛异常。

    中文区 Windows 的控制台/管道默认是 cp936，遇到表示不了的字符（对号、告警符、
    带 emoji 的路径）print 会抛 UnicodeEncodeError 把进程打挂 —— 这在冻结成 exe
    或从计划任务重定向输出时尤其容易踩到。这里保留原编码（cmd 里中文照旧正常），
    只把无法编码的字符降级成 ?；只有在编码明显不可用（ascii）时才换成 utf-8。
    """
    for stream in (sys.stdout, sys.stderr):
        try:
            enc = (getattr(stream, "encoding", "") or "").lower()
            if enc in ("", "ascii", "ansi_x3.4-1968"):
                enc = "utf-8"
            stream.reconfigure(encoding=enc, errors="replace")
        except Exception:
            pass


def ts() -> str:
    """本地时间戳，形如 20261003-181942。"""
    return datetime.now().strftime(STAMP_FMT)


def now_iso() -> str:
    """带时区的 ISO 时间，写进包的 manifest，供对端判断新旧。"""
    return datetime.now().astimezone().isoformat(timespec="seconds")


def sha256(path: Path) -> str:
    """文件内容摘要，分块读取以免大文件吃内存。"""
    h = hashlib.sha256()
    with path.open("rb") as f:
        while True:
            buf = f.read(1 << 20)
            if not buf:
                break
            h.update(buf)
    return h.hexdigest()


def human(n: int) -> str:
    """把字节数格式化成人读的形式。"""
    value = float(n)
    for unit in ("B", "KB", "MB", "GB"):
        if value < 1024 or unit == "GB":
            return f"{value:.0f}{unit}" if unit == "B" else f"{value:.1f}{unit}"
        value /= 1024.0
    return f"{value:.1f}GB"
