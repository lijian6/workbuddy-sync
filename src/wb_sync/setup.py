# -*- coding: utf-8 -*-
"""首次配置：同步目录校验、配置持久化、候选目录探测。

为什么单独一层
    面板（ui）和命令行（cli）都要「确定同步目录」这件事。如果各写一套，
    就会出现「面板能保存、命令行不认」或者「面板校验了、命令行不校验」
    的分裂。所有校验规则集中在这里，两边共用同一个结果结构。

    exe 版在没有任何配置时会直接把用户带到这里（见 ui 的首次配置向导）。

返回结构约定（validate / save 共用）
    ok       是否通过
    path     规范化后的路径（通过时）
    error    给用户看的一句话，可直接显示
    warnings 不阻断、但应当提示的风险
    notes    中性信息（例如发现可拉取的包）
    can_create  目录不存在时为 True，前端据此给「创建并继续」按钮
"""
from __future__ import annotations

import ctypes
import json
import os
import shutil
import socket
import sys
from pathlib import Path

from . import config

# 云盘「仅在线」占位符的文件属性位（Win32）
_ATTR_OFFLINE = 0x1000
_ATTR_RECALL_ON_OPEN = 0x40000
_ATTR_RECALL_ON_DATA_ACCESS = 0x400000
_ATTR_MASK = _ATTR_OFFLINE | _ATTR_RECALL_ON_OPEN | _ATTR_RECALL_ON_DATA_ACCESS

#: 剩余空间低于此值给出提示（MB）
MIN_FREE_MB = 500

#: 超过此长度给出提示（MAX_PATH 相关工具可能处理不了）
MAX_PATH_LEN = 240


# ─────────────────────── 小工具 ───────────────────────

def config_path() -> Path:
    return config.CONFIG_DIR / "config.json"


def _expand(raw: str) -> str:
    """去引号、展开 %VAR% / ~，并去掉首尾空白。"""
    s = (raw or "").strip()
    if len(s) >= 2 and s[0] == s[-1] and s[0] in "\"'":
        s = s[1:-1]
    s = os.path.expandvars(s.strip())
    s = os.path.expanduser(s)
    return s.strip()


def _attrs(path: Path) -> int:
    if os.name != "nt":
        return 0
    try:
        v = ctypes.windll.kernel32.GetFileAttributesW(str(path))
    except Exception:  # noqa: BLE001
        return 0
    return 0 if v in (-1, 0xFFFFFFFF) else int(v)


def _looks_placeholder(p: Path) -> bool:
    """目录本身或其子项带「离线/按需召回」属性 → 云盘还没真正下载。"""
    if _attrs(p) & _ATTR_MASK:
        return True
    try:
        for i, child in enumerate(p.iterdir()):
            if i >= 8:
                break
            if _attrs(child) & _ATTR_MASK:
                return True
    except OSError:
        pass
    return False


def _result(**kw) -> dict:
    base = {"ok": False, "path": "", "error": "", "warnings": [], "notes": []}
    base.update(kw)
    return base


# ─────────────────────── 路径校验 ───────────────────────

def validate_sync_root(raw: str, create: bool = False, write_probe: bool = True) -> dict:
    """校验同步目录。create=True 时允许自动创建缺失的目录。

    write_probe=False 用于「只看状态」的场景（面板每次刷新都会调 status）：
    探针文件是往同步盘里真写一个文件，云盘客户端会把它当成新增内容上传/刷新，
    每次打开页面都来一遍既没必要也会打扰同步盘。
    """
    s = _expand(raw)
    if not s:
        return _result(error="请输入同步目录的完整路径（例如 D:\\Cloud\\wb-sync）")

    p = Path(s)
    if not p.is_absolute():
        return _result(error=f"必须是绝对路径，当前填的是：{s}")

    res = _result(path=str(p))
    if len(str(p)) > MAX_PATH_LEN:
        res["warnings"].append(
            f"路径长度 {len(str(p))} 字符，超过 {MAX_PATH_LEN} 后部分工具会失败，建议缩短")

    if p.exists() and not p.is_dir():
        return _result(error=f"这个路径是一个文件，不是目录：{p}")

    if not p.exists():
        if not create:
            res["error"] = f"目录不存在：{p}"
            res["can_create"] = True
            return res
        try:
            p.mkdir(parents=True, exist_ok=True)
            res["created"] = True
            res["notes"].append(f"已创建目录：{p}")
        except OSError as e:
            return _result(error=f"无法创建目录：{e}")

    if write_probe:
        probe = p / ".wb-sync-write-test"
        try:
            probe.write_bytes(b"ok")
            probe.unlink()
        except OSError as e:
            return _result(error=f"目录没有写入权限：{e}")

    try:
        if p.resolve() == Path(p.anchor).resolve():
            res["warnings"].append("这是盘符根目录，建议建成子目录（例如 D:\\Cloud\\wb-sync）")
    except OSError:
        pass
    try:
        if p.resolve() == Path.home().resolve():
            res["warnings"].append("这是用户主目录，同步范围会异常大，建议用子目录")
    except OSError:
        pass

    if _looks_placeholder(p):
        res["warnings"].append(
            "目录里有「仅在线」占位文件，云盘可能还没下载完；"
            "请右键该文件夹选「始终保留在此设备上」，否则拉取会读到空包")

    try:
        free_mb = shutil.disk_usage(p).free // (1024 * 1024)
        if free_mb < MIN_FREE_MB:
            res["warnings"].append(f"所在磁盘只剩 {free_mb} MB，低于 {MIN_FREE_MB} MB 建议值")
    except OSError:
        pass

    state_dir = p / "state"
    if state_dir.is_dir():
        peers = sorted(state_dir.glob("from-*.zip"))
        if peers:
            res["notes"].append(
                f"发现 {len(peers)} 个其他机器的同步包，配置后可直接点「拉取」")

    if getattr(sys, "frozen", False):
        exe_dir = Path(sys.executable).resolve().parent
        try:
            if p.resolve() == exe_dir:
                res["notes"].append("同步目录就是程序所在目录（便携模式），代码与数据共用一份")
        except OSError:
            pass

    res["ok"] = True
    res["error"] = ""
    return res


# ─────────────────────── 首次状态 ───────────────────────

def status() -> dict:
    """当前配置状态，供面板判断是否需要弹首次配置向导。"""
    path = config_path()
    cfg = {}
    err = ""
    if path.is_file():
        try:
            cfg = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(cfg, dict):
                raise ValueError("顶层必须是 JSON 对象")
        except (OSError, ValueError) as e:
            cfg = {}
            err = f"配置文件无法解析：{e}"

    root = (cfg.get("sync_root") or "").strip() if isinstance(cfg, dict) else ""
    # 只读校验：面板刷新频繁，不能每次都往同步盘里写探针文件
    detail = validate_sync_root(root, write_probe=False) if root else _result()

    configured = bool(root) and bool(detail.get("ok"))
    if root and not configured and not err:
        err = detail.get("error") or "同步目录不可用"

    return {
        "configured": configured,
        "sync_root": root,
        "normalized": detail.get("path") or "",
        "machine_name": (cfg.get("machine_name") or "").strip() if isinstance(cfg, dict) else "",
        "config_file": str(path),
        "config_exists": path.is_file(),
        "config_dir": str(config.CONFIG_DIR),
        "error": err,
        "warnings": detail.get("warnings", []),
        "notes": detail.get("notes", []),
        "hostname": socket.gethostname(),
        "frozen": bool(getattr(sys, "frozen", False)),
    }


def candidates() -> list:
    """建议的同步目录：已探测到的云盘根 + 其下的 wb-sync 子目录。"""
    out = []
    od = config.find_onedrive()
    if od:
        out.append({"path": str(od / "wb-sync"), "label": "自动探测到的同步盘"})
    return out


# ─────────────────────── 保存 ───────────────────────

def save(raw_root: str, machine_name: str = "", create: bool = False) -> dict:
    """校验并写入 config.json（原子替换，保留其他键）。"""
    v = validate_sync_root(raw_root, create=create)
    if not v.get("ok"):
        return dict(v, saved=False)

    path = config_path()
    cfg = {}
    if path.is_file():
        try:
            old = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(old, dict):
                cfg = old
            else:
                v["warnings"].append("原配置不是 JSON 对象，已按新配置重写")
        except (OSError, ValueError):
            v["warnings"].append("原配置无法解析，已按新配置重写")

    cfg["sync_root"] = v["path"]
    name = (machine_name or "").strip()
    if name:
        cfg["machine_name"] = name
    elif not (cfg.get("machine_name") or "").strip():
        cfg["machine_name"] = socket.gethostname()

    try:
        config.CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name("config.json.tmp")
        tmp.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        os.replace(tmp, path)
    except OSError as e:
        return dict(v, saved=False, ok=False, error=f"写入配置失败：{e}")

    v["saved"] = True
    v["config_file"] = str(path)
    v["machine_name"] = cfg.get("machine_name", "")
    return v
