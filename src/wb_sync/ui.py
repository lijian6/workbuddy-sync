# -*- coding: utf-8 -*-
"""WorkBuddy 同步助手 —— 本地 Web 面板。

零第三方依赖，复用 wb_sync 引擎。启动后浏览器打开 localhost 面板，
可视化执行 doctor / status / push / pull 并查看输出。

用法：
    wb-sync ui                 # pip 安装后启动面板（默认端口 8765）
    python -m wb_sync.ui --port 9000
"""
import json
import os
import sys
import threading
import webbrowser
from contextlib import redirect_stdout
from http.server import BaseHTTPRequestHandler, HTTPServer
from io import StringIO
from pathlib import Path
from urllib.parse import urlsplit

from . import ENGINE_VERSION, config, core, setup, state

DEFAULT_PORT = 8765

#: 由 `wb-sync setup` / exe 的 setup 子命令置位：打开面板时直接进配置向导
FORCE_SETUP = False


def _init_env():
    """复刻 cli.main 的初始化，供 /api/info 读取当前状态。"""
    man, sources = config.load_manifest()
    config.apply_manifest(man)
    cfg = config.load_config()
    sync_root, root_src = config.resolve_sync_root(cfg, None)
    config.resolve_machine_id(cfg, sync_root)
    return cfg, sync_root, root_src, sources


def build_info() -> dict:
    cfg, sync_root, root_src, sources = _init_env()
    st = setup.status()
    ok = st["configured"]
    return {
        "engine": ENGINE_VERSION,
        "host": state.HOST,
        "name": state.MACHINE_NAME,
        "sync_root": str(sync_root) if (sync_root and ok) else None,
        "sync_src": root_src if ok else st["error"],
        "files": len(state.SYNC_FILES),
        "dirs": len(state.SYNC_DIRS),
        "tables": len(state.DB_TABLES),
        "manifest": " < ".join(sources),
        "configured": ok,
        "config_error": st["error"],
        "config_file": st["config_file"],
        "force_setup": FORCE_SETUP,
    }


def get_config() -> dict:
    return setup.status()


def set_sync_root(path: str) -> dict:
    """把同步目录写入 config.json（校验规则与向导完全一致）。"""
    return setup.save(path)


def setup_info() -> dict:
    st = setup.status()
    return {
        "status": st,
        "candidates": setup.candidates(),
        "hostname": st["hostname"],
        "config_dir": st["config_dir"],
    }


def save_setup(payload: dict) -> dict:
    global FORCE_SETUP
    res = setup.save(
        payload.get("sync_root", ""),
        payload.get("machine_name", ""),
        create=bool(payload.get("create")),
    )
    # --setup 只是「这一次进来先弹向导」，存好就作废。
    # 不清掉的话，页面保存后刷新 /api/info 又看到 force_setup=true，会把向导再弹一次，
    # 用户以为没保存成功，怎么关都会回来。
    if res.get("saved"):
        FORCE_SETUP = False
    return res


def run_action(action: str, selection: dict | None = None) -> dict:
    """执行一个动作，复用 cli.main 的完整逻辑，捕获 stdout。"""
    from . import cli
    buf = StringIO()
    code = 0
    argv = [action]
    if selection and action == "push":
        argv += ["--selection", json.dumps(selection, ensure_ascii=False)]
    try:
        with redirect_stdout(buf):
            code = cli.main(argv)
    except SystemExit as e:
        code = int(e.code or 0)
    except Exception as e:  # noqa: BLE001
        buf.write(f"[异常] {e}\n")
        code = 1
    return {"action": action, "code": code, "output": buf.getvalue()}


# ─────────────────────────── 前端页面 ───────────────────────────

PAGE = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>WorkBuddy 同步助手</title>
<style>
  :root {
    --bg: #f4f5f7; --card: #ffffff; --line: #e6e8eb;
    --text: #1f2329; --muted: #8a919c;
    --brand: #6c5ce7; --brand-soft: #eeecfb;
    --ok: #16a34a; --warn: #d97706; --err: #dc2626;
  }
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body {
    font-family: -apple-system, "Segoe UI", "Microsoft YaHei", sans-serif;
    background: var(--bg); color: var(--text);
    min-height: 100vh; padding: 32px 20px;
  }
  .wrap { max-width: 860px; margin: 0 auto; }
  header { display: flex; align-items: baseline; gap: 12px; margin-bottom: 20px; }
  header h1 { font-size: 24px; font-weight: 700; letter-spacing: -.3px; }
  header .ver {
    font-size: 12px; color: var(--brand); background: var(--brand-soft);
    padding: 2px 8px; border-radius: 999px; font-weight: 600;
  }
  .grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: 12px; }
  .card {
    background: var(--card); border: 1px solid var(--line); border-radius: 14px;
    padding: 16px 18px;
  }
  .card .k { font-size: 12px; color: var(--muted); margin-bottom: 6px; }
  .card .v { font-size: 15px; font-weight: 600; word-break: break-all; line-height: 1.4; }
  .edit-link { color: var(--brand); cursor: pointer; font-size: 12px; font-weight: 500; margin-left: 6px; }
  .edit-link:hover { text-decoration: underline; }
  .actions { display: grid; grid-template-columns: repeat(4, 1fr); gap: 12px; margin: 20px 0; }
  button {
    appearance: none; border: 1px solid var(--line); background: var(--card);
    border-radius: 14px; padding: 18px 12px; cursor: pointer; font-size: 14px;
    font-weight: 600; color: var(--text); transition: all .15s; font-family: inherit;
  }
  button:hover { border-color: var(--brand); background: var(--brand-soft); color: var(--brand); }
  button .ico { display: block; font-size: 24px; margin-bottom: 6px; }
  button .sub { display: block; font-size: 11px; color: var(--muted); font-weight: 400; margin-top: 3px; }
  button.busy { opacity: .5; pointer-events: none; }
  button.pull { border-color: #f0c7a0; }
  .log {
    background: #14161a; color: #d6dbe2; border-radius: 14px; padding: 16px 18px;
    font-family: "Cascadia Code", "JetBrains Mono", Consolas, monospace;
    font-size: 12.5px; line-height: 1.6; white-space: pre-wrap; min-height: 180px;
    overflow: auto; max-height: 420px;
  }
  .log .dim { color: #6b7280; }
  .log .ok { color: #4ade80; } .log .warn { color: #fbbf24; } .log .err { color: #f87171; }
  .badge { font-size: 12px; padding: 2px 8px; border-radius: 6px; font-weight: 600; }
  .badge.ok { background: #dcfce7; color: var(--ok); }
  .badge.err { background: #fee2e2; color: var(--err); }
  .select-card { margin: 16px 0; }
  .select-head { display: flex; justify-content: space-between; align-items: center; cursor: pointer; padding: 14px 18px; }
  .select-head .t { font-weight: 700; }
  .select-head .hint { font-size: 12px; color: var(--muted); }
  .select-body { padding: 0 18px 16px; }
  .select-toolbar { display: flex; gap: 8px; margin-bottom: 12px; }
  .select-toolbar input { flex: 1; padding: 8px 10px; border: 1px solid var(--line); border-radius: 8px; font-size: 13px; font-family: inherit; }
  .select-toolbar .mini { padding: 6px 12px; font-size: 12px; }
  .select-group { margin-bottom: 14px; }
  .select-group h3 { font-size: 13px; color: var(--muted); margin-bottom: 6px; font-weight: 600; }
  .check-list { display: grid; grid-template-columns: repeat(auto-fill, minmax(250px, 1fr)); gap: 4px; max-height: 240px; overflow: auto; border: 1px solid var(--line); border-radius: 8px; padding: 8px; background: #fafbfc; }
  .check-list label { display: flex; align-items: center; gap: 8px; font-size: 13px; padding: 4px 6px; border-radius: 6px; cursor: pointer; }
  .check-list label:hover { background: var(--brand-soft); }
  .check-list input { accent-color: var(--brand); }
  .check-list .cnt { color: var(--muted); font-size: 11px; margin-left: auto; }
  .check-list.sess { grid-template-columns: 1fr; max-height: 380px; }
  .check-list.sess label { gap: 6px; }
  .check-list.sess .sess-main { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .check-list .ws-tag { font-size: 10.5px; color: var(--brand); background: var(--brand-soft); padding: 1px 6px; border-radius: 999px; white-space: nowrap; flex: none; }
  .check-list .t-badge { font-size: 10.5px; color: #0e7490; background: #dbeafe; padding: 1px 6px; border-radius: 999px; white-space: nowrap; flex: none; }
  .check-list .time { color: var(--muted); font-size: 11px; white-space: nowrap; flex: none; }
  .sort-sel { font-size: 12px; padding: 4px 6px; border: 1px solid var(--line); border-radius: 6px; color: var(--text); background: #fff; font-family: inherit; }
  .grp-head { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
  .banner {
    display: flex; align-items: center; gap: 12px; margin-bottom: 16px;
    background: #fff7ed; border: 1px solid #fed7aa; color: #9a3412;
    border-radius: 12px; padding: 12px 16px; font-size: 13px; line-height: 1.5;
  }
  .banner .grow { flex: 1; }
  .overlay {
    position: absolute; inset: 0; background: rgba(20,22,26,.45);
    display: flex; align-items: flex-start; justify-content: center;
    padding: 48px 16px; z-index: 50;
  }
  .modal {
    background: var(--card); border-radius: 16px; width: 100%; max-width: 560px;
    padding: 24px 26px; border: 1px solid var(--line);
  }
  .modal h2 { font-size: 18px; margin-bottom: 8px; }
  .modal .lead { font-size: 13px; color: var(--muted); line-height: 1.7; margin-bottom: 18px; }
  .modal label { display: block; font-size: 12px; color: var(--muted); font-weight: 600; margin: 14px 0 6px; }
  .modal input[type=text] {
    width: 100%; padding: 10px 12px; border: 1px solid var(--line); border-radius: 10px;
    font-size: 13.5px; font-family: inherit; color: var(--text); background: #fff;
  }
  .modal input[type=text]:focus { outline: 2px solid var(--brand-soft); border-color: var(--brand); }
  .modal .row { display: flex; gap: 8px; }
  .modal .row input { flex: 1; }
  .mini {
    appearance: none; border: 1px solid var(--line); background: var(--card);
    border-radius: 10px; padding: 9px 16px; font-size: 13px; font-weight: 600;
    cursor: pointer; color: var(--text); font-family: inherit; white-space: nowrap;
  }
  .mini:hover { border-color: var(--brand); color: var(--brand); }
  .mini.primary { background: var(--brand); border-color: var(--brand); color: #fff; }
  .mini.primary:hover { opacity: .9; color: #fff; }
  .cands { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 8px; }
  .cands span {
    font-size: 12px; padding: 4px 10px; border-radius: 999px; cursor: pointer;
    background: var(--brand-soft); color: var(--brand); border: 1px solid transparent;
  }
  .cands span:hover { border-color: var(--brand); }
  .msg { font-size: 12.5px; line-height: 1.6; margin-top: 12px; }
  .msg.err { color: var(--err); }
  .msg.ok { color: var(--ok); }
  .warnbox { font-size: 12px; line-height: 1.6; color: #92400e; background: #fffbeb;
    border: 1px solid #fde68a; border-radius: 10px; padding: 10px 12px; margin-top: 10px; }
  .warnbox.hide { display: none; }
  .modal-actions { display: flex; justify-content: flex-end; gap: 8px; margin-top: 22px; }
  @media (max-width: 640px) { .actions { grid-template-columns: repeat(2, 1fr); } }
</style>
</head>
<body>
<div class="wrap">
  <header>
    <h1>WorkBuddy 同步助手</h1>
    <span class="ver" id="ver">加载中…</span>
  </header>

  <div class="banner" id="banner" style="display:none">
    <span class="grow" id="banner-msg"></span>
    <button class="mini" onclick="openSetup()">设置同步目录</button>
  </div>

  <div class="card help-card" style="margin-bottom:16px">
    <div class="select-head" onclick="toggleHelp()">
      <span class="t">📖 使用说明</span>
      <span class="hint">点开看步骤</span>
    </div>
    <div id="help-body" style="display:none;padding:4px 18px 14px">
      <ol style="font-size:13px;line-height:2.1;color:#3a3f47;margin:0;padding-left:20px">
        <li><b>自检</b>：第一次先用它确认环境正常。</li>
        <li><b>看差异</b>：对比本机和同步目录，只看不改。</li>
        <li><b>选择同步范围</b>：勾选要同步的空间/任务/对话（不勾 = 全量）。</li>
        <li><b>上传</b>：本机 → 同步目录，只传勾选的内容。</li>
        <li><b>拉取</b>：同步目录 → 本机，<b style="color:#dc2626">需先完全退出 WorkBuddy</b>。</li>
      </ol>
      <div style="font-size:12px;color:#8a919c;margin-top:6px">
        双机同步：数据源那台「勾选 + 上传」，目标那台「拉取」。
      </div>
    </div>
  </div>

  <div class="grid">
    <div class="card"><div class="k">本机标识</div><div class="v" id="host">—</div></div>
    <div class="card"><div class="k">同步目录 <span class="edit-link" onclick="openSetup()">✎ 修改</span></div><div class="v" id="sync">—</div></div>
    <div class="card"><div class="k">同步范围</div><div class="v" id="scope">—</div></div>
    <div class="card"><div class="k">清单来源</div><div class="v" id="manifest">—</div></div>
  </div>

  <div class="actions">
    <button data-action="doctor"><span class="ico">🔍</span>自检<span class="sub">环境与白名单</span></button>
    <button data-action="status"><span class="ico">📊</span>看差异<span class="sub">两侧对比，不动文件</span></button>
    <button data-action="push"><span class="ico">⬆️</span>上传<span class="sub">本机 → 同步目录</span></button>
    <button data-action="pull" class="pull"><span class="ico">⬇️</span>拉取<span class="sub">同步目录 → 本机</span></button>
  </div>

  <div class="card select-card">
    <div class="select-head" onclick="toggleSelect()">
      <span class="t">🎯 选择同步范围</span>
      <span class="hint" id="sel-hint">默认全量</span>
    </div>
    <div class="select-body" id="sel-body" style="display:none">
      <div class="select-toolbar">
        <input id="sel-search" placeholder="搜索空间 / 任务 / 对话…" oninput="renderItems()">
        <button class="mini" onclick="selAll(true)">全选</button>
        <button class="mini" onclick="selAll(false)">清空</button>
      </div>
      <div class="select-group">
        <h3>空间（<span id="ws-count">0</span>）</h3>
        <div class="check-list" id="ws-list"></div>
      </div>
      <div class="select-group">
        <h3>任务（<span id="task-count">0</span>）</h3>
        <div class="check-list" id="task-list"></div>
      </div>
      <div class="select-group">
        <div class="grp-head">
          <h3 style="margin:0">对话（<span id="sess-count">0</span>）</h3>
          <select id="sess-sort" class="sort-sel" onchange="renderItems()">
            <option value="created_desc">创建时间 ↓（新→旧）</option>
            <option value="created_asc">创建时间 ↑（旧→新）</option>
            <option value="updated_desc">更新时间 ↓</option>
            <option value="name">名称 A-Z</option>
          </select>
        </div>
        <div class="check-list sess" id="sess-list"></div>
      </div>
      <div class="dim" style="font-size:12px;color:var(--muted)">勾选「对话」会自动带上它所属的空间和关联任务；勾选后点「上传」只同步勾选的内容，不勾选 = 全量同步。</div>
    </div>
  </div>

  <div class="log" id="log"><span class="dim">点击上方按钮执行操作，输出会显示在这里。</span></div>

  <div class="overlay" id="overlay" style="display:none">
    <div class="modal">
      <h2 id="su-title">配置同步目录</h2>
      <p class="lead" id="su-lead">
        选一个「双向同步」目录做中转：OneDrive、坚果云、百度网盘、局域网共享都行。
        两台机器要指向同一个目录，路径按本机实际情况填。
      </p>

      <label for="su-root">同步目录</label>
      <div class="row">
        <input type="text" id="su-root" placeholder="例如 D:/Cloud/wb-sync" autocomplete="off"
               onkeydown="if(event.key==='Enter')checkPath(false)">
        <button class="mini" onclick="checkPath(false)">检测</button>
      </div>
      <div class="cands" id="su-cands"></div>

      <label for="su-name">本机名称（用于区分两台机器）</label>
      <input type="text" id="su-name" placeholder="例如 家里台式机" autocomplete="off">

      <div class="msg" id="su-msg"></div>
      <div class="warnbox hide" id="su-warn"></div>

      <div class="modal-actions">
        <button class="mini" onclick="closeSetup()" id="su-later">稍后</button>
        <button class="mini primary" id="su-create" style="display:none" onclick="checkPath(true)">创建并保存</button>
        <button class="mini primary" onclick="saveSetup()" id="su-save">保存</button>
      </div>
    </div>
  </div>
</div>

<script>
let CFG = { configured: false };
let SU = { status: {}, candidates: [] };

async function loadInfo() {
  try {
    const r = await fetch('/api/info'); const d = await r.json();
    CFG = d;
    document.getElementById('ver').textContent = 'v' + d.engine;
    document.getElementById('host').textContent = d.host + '（' + d.name + '）';
    document.getElementById('sync').textContent = d.sync_root || '(未配置)';
    document.getElementById('scope').textContent = d.files + ' 文件 · ' + d.dirs + ' 目录 · ' + d.tables + ' 表';
    document.getElementById('manifest').textContent = d.manifest;

    const banner = document.getElementById('banner');
    if (!d.configured) {
      document.getElementById('banner-msg').textContent =
        '尚未配置同步目录' + (d.config_error ? '（' + d.config_error + '）' : '') +
        '。配置完成前不能上传或拉取。';
      banner.style.display = 'flex';
    } else {
      banner.style.display = 'none';
    }
    if (!d.configured || d.force_setup) openSetup();
  } catch (e) { document.getElementById('ver').textContent = '连接失败'; }
}

async function openSetup() {
  document.getElementById('overlay').style.display = 'flex';
  try {
    const r = await fetch('/api/setup'); const d = await r.json();
    SU = d;
    const st = d.status || {};
    document.getElementById('su-root').value = st.sync_root || '';
    document.getElementById('su-name').value = st.machine_name || st.hostname || '';
    document.getElementById('su-title').textContent = st.configured ? '同步目录设置' : '首次配置';
    document.getElementById('su-later').style.display = st.configured ? '' : 'none';
    document.getElementById('su-cands').innerHTML = (d.candidates || []).map(c =>
      '<span onclick="pickCandidate(this.dataset.p)" data-p="' + escAttr(c.path) + '">' +
      esc(c.label || c.path) + '</span>').join('');
    setMsg(st.error ? 'err' : '', st.error || '');
    showWarn(st.warnings || []);
  } catch (e) { setMsg('err', '读取配置状态失败：' + e); }
}

function pickCandidate(p) { document.getElementById('su-root').value = p; checkPath(false); }
function closeSetup() { document.getElementById('overlay').style.display = 'none'; }

function setMsg(kind, text) {
  const el = document.getElementById('su-msg');
  el.className = 'msg ' + (kind || '');
  el.textContent = text || '';
}

function showWarn(list) {
  const el = document.getElementById('su-warn');
  if (!list || !list.length) { el.className = 'warnbox hide'; el.innerHTML = ''; return; }
  el.className = 'warnbox';
  el.innerHTML = list.map(t => '· ' + esc(t)).join('<br>');
}

async function checkPath(create) {
  const path = document.getElementById('su-root').value;
  const createBtn = document.getElementById('su-create');
  const r = await fetch('/api/setup/check', {
    method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({sync_root: path, create: !!create})
  });
  const d = await r.json();
  showWarn(d.warnings || []);
  if (d.ok) {
    setMsg('ok', '路径可用' + (d.created ? '（已创建目录）' : '') + '：' + d.path);
    createBtn.style.display = 'none';
    if (create) await saveSetup(true);
  } else {
    setMsg('err', d.error || '路径不可用');
    createBtn.style.display = d.can_create ? '' : 'none';
  }
  return d;
}

async function saveSetup(create) {
  const payload = {
    sync_root: document.getElementById('su-root').value,
    machine_name: document.getElementById('su-name').value,
    create: !!create
  };
  const r = await fetch('/api/setup', {
    method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify(payload)
  });
  const d = await r.json();
  showWarn(d.warnings || []);
  if (d.saved) {
    setMsg('ok', '已保存到 ' + d.config_file);
    closeSetup();
    await loadInfo();
    logLine('同步目录已配置：' + d.path + '　下一步点「自检」确认环境，或直接「拉取」。');
  } else {
    setMsg('err', d.error || '保存失败');
    document.getElementById('su-create').style.display = d.can_create ? '' : 'none';
  }
}

function logLine(text) {
  document.getElementById('log').innerHTML = '<span class="ok">' + esc(text) + '</span>';
}

function esc(s) { return s.replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;'); }

let items = { workspaces: [], tasks: [], sessions: [] };
let checked = { workspaces: new Set(), tasks: new Set(), sessions: new Set() };

function escAttr(s) { return String(s).replace(/"/g, '&quot;'); }

function fmtTime(ms) {
  if (!ms) return '';
  const d = new Date(ms);
  const p = n => String(n).padStart(2, '0');
  return d.getFullYear() + '-' + p(d.getMonth() + 1) + '-' + p(d.getDate()) + ' ' + p(d.getHours()) + ':' + p(d.getMinutes());
}

async function loadItems() {
  try {
    const r = await fetch('/api/items'); items = await r.json();
    renderItems();
  } catch (e) {}
}

function sortSessions(ss) {
  const mode = document.getElementById('sess-sort').value;
  if (mode === 'name') return ss.slice().sort((a, b) => (a.name || '').localeCompare(b.name || '', 'zh'));
  if (mode === 'created_asc') return ss.slice().sort((a, b) => (a.created || 0) - (b.created || 0));
  if (mode === 'updated_desc') return ss.slice().sort((a, b) => (b.updated || 0) - (a.updated || 0));
  return ss.slice().sort((a, b) => (b.created || 0) - (a.created || 0));
}

function renderItems() {
  const q = (document.getElementById('sel-search').value || '').toLowerCase();
  const ws = items.workspaces.filter(w => w.name.toLowerCase().includes(q));
  const ts = items.tasks.filter(t => (t.name || t.path).toLowerCase().includes(q));
  const ss = sortSessions((items.sessions || []).filter(s => s.name.toLowerCase().includes(q)));
  document.getElementById('ws-count').textContent = ws.length;
  document.getElementById('task-count').textContent = ts.length;
  document.getElementById('sess-count').textContent = ss.length;
  document.getElementById('ws-list').innerHTML = ws.map(w =>
    '<label><input type="checkbox" value="' + escAttr(w.path) + '"' + (checked.workspaces.has(w.path) ? ' checked' : '') + ' onchange="onWsChange(this)">' + esc(w.name) + '</label>').join('');
  document.getElementById('task-list').innerHTML = ts.map(t =>
    '<label><input type="checkbox" value="' + escAttr(t.path) + '"' + (checked.tasks.has(t.path) ? ' checked' : '') + ' onchange="onTaskChange(this)">' + esc(t.name) + '<span class="cnt">' + (t.count || '') + '</span></label>').join('');
  document.getElementById('sess-list').innerHTML = ss.map(s => {
    const wsTag = s.workspace ? '<span class="ws-tag" title="所属空间">📁 ' + esc(s.workspace) + '</span>' : '';
    const tBadge = s.has_tasks ? '<span class="t-badge">📋 有任务</span>' : '';
    return '<label><input type="checkbox" value="' + escAttr(s.id) + '"' + (checked.sessions.has(s.id) ? ' checked' : '') + ' onchange="onSessChange(this)">' +
      '<span class="sess-main" title="' + escAttr(s.name) + '">' + esc(s.name) + '</span>' + wsTag + tBadge +
      '<span class="time">' + fmtTime(s.created) + '</span></label>';
  }).join('');
  updateHint();
}

function onWsChange(cb) { if (cb.checked) checked.workspaces.add(cb.value); else checked.workspaces.delete(cb.value); updateHint(); }
function onTaskChange(cb) { if (cb.checked) checked.tasks.add(cb.value); else checked.tasks.delete(cb.value); updateHint(); }
function onSessChange(cb) {
  const cid = cb.value;
  if (cb.checked) {
    checked.sessions.add(cid);
    const s = (items.sessions || []).find(x => x.id === cid);
    if (s && s.workspace) checked.workspaces.add(s.workspace);   // 联动：所属空间
    if (s && s.has_tasks) checked.tasks.add(cid);                // 联动：关联任务目录
    renderItems();                                               // 联动后刷新空间/任务勾选
  } else {
    checked.sessions.delete(cid);                                // 取消对话不反向取消，避免误删手动勾选
  }
  updateHint();
}

function getSelection() {
  return { workspaces: [...checked.workspaces], tasks: [...checked.tasks], sessions: [...checked.sessions] };
}

function updateHint() {
  const n = checked.workspaces.size + checked.tasks.size + checked.sessions.size;
  document.getElementById('sel-hint').textContent = n ? ('已选 ' + n + ' 项') : '默认全量';
}

function toggleSelect() {
  const b = document.getElementById('sel-body');
  b.style.display = (b.style.display === 'none') ? 'block' : 'none';
}

function selAll(v) {
  if (v) {
    items.workspaces.forEach(w => checked.workspaces.add(w.path));
    items.tasks.forEach(t => checked.tasks.add(t.path));
    (items.sessions || []).forEach(s => checked.sessions.add(s.id));
  } else {
    checked.workspaces.clear(); checked.tasks.clear(); checked.sessions.clear();
  }
  renderItems();
  updateHint();
}

function toggleHelp() {
  const b = document.getElementById('help-body');
  b.style.display = (b.style.display === 'none') ? 'block' : 'none';
}

async function run(btn) {
  const action = btn.dataset.action;
  if (!CFG.configured) { openSetup(); return; }
  if (action === 'pull') {
    if (!confirm('拉取会写入数据库，需先完全退出 WorkBuddy。\n确认要拉取吗？')) return;
  }
  document.querySelectorAll('button').forEach(b => b.classList.add('busy'));
  const log = document.getElementById('log');
  log.innerHTML = '<span class="dim">执行 ' + action + ' 中…</span>';
  try {
    const body = {action: action};
    if (action === 'push') {
      const sel = getSelection();
      if (sel.workspaces.length || sel.tasks.length || sel.sessions.length) body.selection = sel;
    }
    const r = await fetch('/api/run', {
      method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify(body)
    });
    const d = await r.json();
    const ok = d.code === 0;
    const tag = ok ? '<span class="badge ok">完成</span>' : '<span class="badge err">退出码 ' + d.code + '</span>';
    log.innerHTML = '<span class="dim">$ wb-sync ' + action + '　' + tag + '</span>\n' + esc(d.output);
  } catch (e) {
    log.innerHTML = '<span class="err">请求失败：' + esc(String(e)) + '</span>';
  } finally {
    document.querySelectorAll('button').forEach(b => b.classList.remove('busy'));
  }
}

document.querySelectorAll('button').forEach(b => b.addEventListener('click', () => run(b)));
loadInfo();
loadItems();
</script>
</body>
</html>
"""


class Handler(BaseHTTPRequestHandler):
    def _send(self, code: int, body: bytes, ctype: str):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, fn):
        """接口出错时回 JSON 500；不然连接会被直接丢弃，页面只能一直转圈。"""
        try:
            payload = fn()
        except Exception as e:  # noqa: BLE001
            body = json.dumps({"error": f"{type(e).__name__}: {e}"},
                              ensure_ascii=False).encode("utf-8")
            self._send(500, body, "application/json; charset=utf-8")
            return
        self._send(200, json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                   "application/json; charset=utf-8")

    def do_GET(self):
        path = urlsplit(self.path).path or "/"      # 兼容 /?t=123 这类带查询串的请求
        if path in ("/", "/index.html"):
            self._send(200, PAGE.encode("utf-8"), "text/html; charset=utf-8")
        elif path == "/api/info":
            self._json(build_info)
        elif path == "/api/items":
            self._json(core.list_selectable)
        elif path == "/api/config":
            self._json(get_config)
        elif path == "/api/setup":
            self._json(setup_info)
        else:
            self._send(404, b"not found", "text/plain")

    def _local_origin_ok(self) -> bool:
        """只接受本机来源的写请求。

        Host 校验挡 DNS rebinding；Origin 校验挡「随便一个网页 POST /api/run
        就能在你机器上触发 push/pull」。curl 与本机脚本不带 Origin，照常放行。
        """
        host = (self.headers.get("Host") or "").split(":")[0].strip().lower()
        if host not in ("127.0.0.1", "localhost"):
            return False
        origin = self.headers.get("Origin")
        if origin and urlsplit(origin).hostname not in ("127.0.0.1", "localhost"):
            return False
        return True

    def do_POST(self):
        if not self._local_origin_ok():
            self._send(403, b'{"error":"forbidden"}',
                       "application/json; charset=utf-8")
            return
        try:
            length = int(self.headers.get("Content-Length", 0))
            payload = json.loads(self.rfile.read(length) or b"{}")
        except Exception:  # noqa: BLE001
            payload = {}

        if self.path == "/api/config":
            result = set_sync_root(payload.get("sync_root", ""))
            self._send(200, json.dumps(result, ensure_ascii=False).encode("utf-8"),
                       "application/json; charset=utf-8")
            return

        if self.path == "/api/setup/check":
            result = setup.validate_sync_root(payload.get("sync_root", ""),
                                              create=bool(payload.get("create")))
            self._send(200, json.dumps(result, ensure_ascii=False).encode("utf-8"),
                       "application/json; charset=utf-8")
            return

        if self.path == "/api/setup":
            result = save_setup(payload)
            self._send(200, json.dumps(result, ensure_ascii=False).encode("utf-8"),
                       "application/json; charset=utf-8")
            return

        if self.path != "/api/run":
            self._send(404, b"not found", "text/plain")
            return
        action = payload.get("action", "")
        selection = payload.get("selection")
        if action not in ("doctor", "status", "push", "pull", "where"):
            self._send(400, json.dumps({"error": "bad action"}).encode("utf-8"),
                       "application/json; charset=utf-8")
            return
        result = run_action(action, selection)
        self._send(200, json.dumps(result, ensure_ascii=False).encode("utf-8"),
                   "application/json; charset=utf-8")

    def log_message(self, *args):  # 静默，不打印每次请求
        pass


def _hide_console() -> None:
    """把本进程的控制台窗口藏起来（开机自启用）。

    exe 仍是控制台子系统（windowed 模式会让 sys.stdout 变 None，print 直接崩），
    所以自启时不靠子系统隐藏，而是运行时 ShowWindow(SW_HIDE)。
    手抖多点一次也没关系：没有控制台（pythonw）时 GetConsoleWindow 返回 0，直接跳过。
    """
    try:
        import ctypes

        hwnd = ctypes.windll.kernel32.GetConsoleWindow()
        if hwnd:
            ctypes.windll.user32.ShowWindow(hwnd, 0)  # 0 = SW_HIDE
    except Exception:  # noqa: BLE001 - 隐藏失败不影响面板本身
        pass


def main(argv=None) -> int:
    global FORCE_SETUP
    args = list(sys.argv[1:] if argv is None else argv)
    if "--setup" in args:
        FORCE_SETUP = True
        args = [a for a in args if a != "--setup"]

    # --hidden：开机自启场景，藏控制台、默认不弹浏览器
    # --no-browser：只禁浏览器（在可见控制台里跑也能用）
    hidden = "--hidden" in args
    if "--no-browser" in args:
        os.environ["WB_SYNC_NO_BROWSER"] = "1"
    if hidden:
        _hide_console()
        # 只在「已经配置好」时才静默：没配置时面板除了向导什么都没有，
        # 再藏起来用户就完全看不到它了 —— 这时仍然把浏览器打开。
        try:
            ready = bool(setup.status().get("configured"))
        except Exception:  # noqa: BLE001
            ready = False
        if ready:
            os.environ.setdefault("WB_SYNC_NO_BROWSER", "1")

    port = DEFAULT_PORT
    if "--port" in args:
        try:
            port = int(args[args.index("--port") + 1])
        except (ValueError, IndexError):
            pass
    # pythonw 后台启动（开机自启场景）时 stdout 为 None，print 会抛异常；
    # 统一兜底成静默，避免面板还没 serve 就挂掉。
    def _say(msg: str) -> None:
        try:
            print(msg)
        except Exception:  # noqa: BLE001
            pass

    try:
        server = HTTPServer(("127.0.0.1", port), Handler)
    except OSError as e:
        # 端口被占：多半是已经有一个面板在跑（自启 + 手动启动一起出现时常见）。
        # 隐藏模式下没有控制台可读，所以把原因同时落到文件里。
        text = (f"端口 {port} 无法监听：{e}\n"
                f"通常表示已经有一个面板在运行，直接访问 http://127.0.0.1:{port} 即可；\n"
                f"若是别占用了这个端口，可换一个：ui --port 8790")
        _say(text)
        try:
            config.CONFIG_DIR.mkdir(parents=True, exist_ok=True)
            (config.CONFIG_DIR / "ui-last-error.log").write_text(text, encoding="utf-8")
        except OSError:
            pass
        return 1
    url = f"http://127.0.0.1:{port}"

    _say(f"WorkBuddy 同步助手 面板已启动：{url}")
    _say("按 Ctrl+C 停止。")

    # webbrowser.open 在非交互会话（计划任务 / 开机自启）里可能长时间阻塞：
    # 端口已经 listen 但永远走不到 serve_forever，页面一直转圈。放到守护线程。
    def _open_browser() -> None:
        try:
            webbrowser.open(url)
        except Exception:  # noqa: BLE001
            pass

    if not os.environ.get("WB_SYNC_NO_BROWSER"):
        threading.Thread(target=_open_browser, daemon=True).start()

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        _say("\n已停止。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
