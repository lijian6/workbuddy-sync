# -*- coding: utf-8 -*-
"""开机自启：写 / 删当前用户注册表的 Run 键。

为什么用注册表而不是「启动」文件夹放快捷方式
    .lnk 要用 COM（pywin32 / WScript.Shell）才能生成，而本项目运行时零依赖，
    打包成 exe 后更不该为了一个快捷方式去调 PowerShell。HKCU 的 Run 键只用
    标准库 winreg，exe 与源码模式同一套代码。

为什么 exe 仍然是「控制台程序」而不是 windowed
    PyInstaller 的 windowed 模式会让 sys.stdout 变成 None，任何 print 都抛
    AttributeError，doctor / push 的输出也全部丢失。所以保留控制台子系统，
    自启时用 --hidden 在运行时把控制台窗口藏起来：从 cmd 手动跑仍有完整输出，
    登录自启则是静默的（窗口会闪一下，约 100ms）。

与源码模式自启动的关系
    源码模式用的是「启动」文件夹里的 `WorkBuddy 同步助手.lnk`（指向
    wb-ui-autostart.vbs）。两种方式同时存在会开两个面板，所以安装时会检测
    那个 .lnk 并提示先卸掉。
"""
from __future__ import annotations

import sys
from pathlib import Path

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"

#: 注册表值名。用英文以免在非中文系统上出现编码问题
VALUE_NAME = "WorkBuddySync"

#: 源码模式装的启动文件夹快捷方式，装 exe 自启时用来提示"别开两份"
LEGACY_LNK_NAME = "WorkBuddy 同步助手.lnk"


# ─────────────────────────── 环境判定 ───────────────────────────

def is_frozen() -> bool:
    """当前是否跑在 PyInstaller 打出来的 exe 里。"""
    return bool(getattr(sys, "frozen", False))


def _startup_dir() -> Path:
    import os
    appdata = os.environ.get("APPDATA")
    base = Path(appdata) if appdata else Path.home() / "AppData" / "Roaming"
    return base / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"


def current_command(no_browser: bool = False) -> str:
    """拼出「开机时要执行的命令行」。

    三种部署形态各走各的：
        exe           → "C:\\...\\WorkBuddySync.exe" ui --hidden
        便携（源码）  → "C:\\...\\pythonw.exe" "D:\\...\\wb_sync.py" ui --hidden
        pip 安装      → "C:\\...\\pythonw.exe" -m wb_sync ui --hidden
    一律用 pythonw.exe，避免开机时弹出黑窗。
    """
    extra = " --no-browser" if no_browser else ""

    if is_frozen():
        return f'"{Path(sys.executable)}" ui --hidden{extra}'

    py = Path(sys.executable)
    pyw = py.with_name("pythonw.exe")
    interp = pyw if pyw.is_file() else py

    argv0 = Path(sys.argv[0]) if sys.argv and sys.argv[0] else Path()
    if argv0.suffix.lower() == ".py" and argv0.is_file():
        return f'"{interp}" "{argv0.resolve()}" ui --hidden{extra}'
    return f'"{interp}" -m wb_sync ui --hidden{extra}'


# ─────────────────────────── 注册表读写 ───────────────────────────

def _open_run_key(write: bool = False):
    import winreg

    access = winreg.KEY_SET_VALUE | winreg.KEY_QUERY_VALUE if write else winreg.KEY_QUERY_VALUE
    return winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, access)


def registered_command() -> str:
    """已登记的自启命令；没登记返回空串。"""
    import winreg

    try:
        with _open_run_key() as k:
            value, _ = winreg.QueryValueEx(k, VALUE_NAME)
            return str(value or "")
    except FileNotFoundError:
        return ""
    except OSError:
        return ""


def legacy_lnk() -> Path | None:
    p = _startup_dir() / LEGACY_LNK_NAME
    return p if p.is_file() else None


def _exe_from_command(cmd: str) -> Path | None:
    """从登记的命令行里取出可执行文件路径（带引号的取第一段，否则取第一个空格前）。"""
    s = (cmd or "").strip()
    if not s:
        return None
    if s.startswith('"'):
        end = s.find('"', 1)
        return Path(s[1:end]) if end > 0 else None
    return Path(s.split(" ", 1)[0])


# ─────────────────────────── 三个动作 ───────────────────────────

def install(no_browser: bool = False) -> int:
    if sys.platform != "win32":
        print("[!] 开机自启只支持 Windows")
        return 1

    import winreg

    cmd = current_command(no_browser)
    with _open_run_key(write=True) as k:
        winreg.SetValueEx(k, VALUE_NAME, 0, winreg.REG_SZ, cmd)

    print("√ 已设置开机自启（登录当前用户时自动启动面板）")
    print(f"    注册表  HKCU\\{RUN_KEY}")
    print(f"    值名    {VALUE_NAME}")
    print(f"    命令    {cmd}")
    if no_browser:
        print("    模式    静默常驻（不自动打开浏览器，手动访问 http://127.0.0.1:8765）")
    else:
        print("    模式    启动面板并打开浏览器")

    lnk = legacy_lnk()
    if lnk:
        print()
        print(f"[!] 发现源码模式自启仍在：{lnk}")
        print("    两者同时生效会开两个面板、抢同一个端口。建议执行：")
        print("      uninstall-autostart.cmd     （或手动删除该快捷方式）")
    return 0


def uninstall() -> int:
    if sys.platform != "win32":
        print("[!] 开机自启只支持 Windows")
        return 1

    import winreg

    had = bool(registered_command())
    try:
        with _open_run_key(write=True) as k:
            winreg.DeleteValue(k, VALUE_NAME)
    except FileNotFoundError:
        pass
    except OSError as e:
        print(f"[!] 删除自启项失败：{e}")
        return 1

    print("√ 已取消开机自启" if had else "本机没有登记过开机自启（无需处理）")
    lnk = legacy_lnk()
    if lnk:
        print(f"    注意：源码模式自启仍在（{lnk}），需要的话照旧执行 uninstall-autostart.cmd")
    return 0


def show() -> int:
    print("── 开机自启状态 ──")
    cmd = registered_command()
    if cmd:
        print(f"  状态       已开启（当前用户）")
        print(f"  命令       {cmd}")
        exe = _exe_from_command(cmd)
        if exe and not exe.is_file():
            print(f"  [!] 登记的程序已不存在：{exe}")
            print("      程序可能被移动/重命名过，重跑 install-autostart 重新登记即可")
    else:
        print("  状态       未开启")
        print(f"  开启方式   install-autostart      （exe：WorkBuddySync.exe install-autostart）")
        print(f"  关闭方式   uninstall-autostart")
    lnk = legacy_lnk()
    print(f"  源码模式   {('仍在：' + str(lnk)) if lnk else '无'}")
    if cmd and lnk:
        print("  [!] 两种自启同时存在，会开两个面板抢端口，建议只留一种")
    return 0
