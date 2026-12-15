#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""文献下载看板：本地网页，点击打开原文，下载后勾选完成。

启动：
  python board_server.py [--port 8765] [--open]
访问：http://127.0.0.1:8765/

数据来源：reports/MANUAL_*.csv（自动排除已归档到 info_assistant 的）
状态持久化：reports/board_state.json
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import re
import sys
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

BASE = Path(__file__).resolve().parent
REPORTS = BASE / "reports"
STATE = REPORTS / "board_state.json"

TOPIC_ORDER = {
    "02_氮循环": 0, "03_磷素循环": 1, "06_抑制剂与脲酶": 2, "07_土壤微生物组": 3,
    "05_合成菌群": 4, "01_微生态制剂": 5, "04_脂肽与抗菌肽": 6,
    "09_宿主微生物互作": 7, "08_工业微生物与酶工程": 8,
}
SOIL_JOURNALS = ("Soil Biology", "Agriculture, Ecosystems", "Microbiome", "ISME", "Nature", "PNAS")


def norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", (s or "").lower())


def load_archived() -> tuple[set[str], list[str]]:
    """已归档判定：KB + 归档目录实际文件名（含 _offtopic）。"""
    dois, titles = set(), []
    kb = BASE / "kb" / "papers.jsonl"
    if kb.exists():
        for line in kb.read_text(encoding="utf-8").splitlines():
            try:
                r = json.loads(line)
            except json.JSONDecodeError:
                continue
            if r.get("doi"):
                dois.add(r["doi"].lower())
            if r.get("title"):
                titles.append(norm(r["title"])[:70])
    # 归档目录里的实际文件（_offtopic 不建索引，必须单独扫）
    root = Path(json.loads((BASE / "config.json").read_text(encoding="utf-8"))["archive_root"])
    coll = json.loads((BASE / "config.json").read_text(encoding="utf-8"))["collection"]
    for f in (root / coll).rglob("*.pdf"):
        titles.append(norm(f.stem)[:70])
    return dois, titles


_ARCH_CACHE: dict = {"key": None, "prefix": {}, "exact": set()}


def _arch_index(titles: list[str]):
    """把归档标题建成前缀索引，避免每条候选都线性扫 6000+ 条

    2026-12-13 修：原实现对每个看板条目遍历全部归档标题，
    254 条 × 6280 条 ≈ 160 万次字符串归一比较，单次加载 151 秒。
    """
    key = (len(titles), titles[0] if titles else "", titles[-1] if titles else "")
    if _ARCH_CACHE["key"] == key:
        return _ARCH_CACHE["prefix"], _ARCH_CACHE["exact"]
    prefix: dict = {}
    exact = set()
    for t in titles:
        if not t:
            continue
        exact.add(t)
        if len(t) >= 12:
            prefix.setdefault(t[:12], []).append(t)
        else:
            prefix.setdefault(t, []).append(t)
    _ARCH_CACHE.update(key=key, prefix=prefix, exact=exact)
    return prefix, exact


def is_archived(doi: str, title: str, dois: set[str], titles: list[str]) -> bool:
    if doi and doi.lower() in dois:
        return True
    nt = norm(title)[:70]
    if not nt:
        return False
    prefix, exact = _arch_index(titles)
    if nt in exact:
        return True
    if len(nt) < 12:
        cands = prefix.get(nt, [])
    else:
        cands = prefix.get(nt[:12], [])
        # 短的归档标题可能不是长标题的前缀，补查一次末段前缀
        cands = cands + prefix.get(nt[-12:], [])
    for t in cands:
        a, b = (nt, t) if len(nt) <= len(t) else (t, nt)
        # 短标题：要求整串相等，或足够长且两边长度接近（防"Radial oxygen loss"
        # 这类残缺文件名把整篇长标题判成已归档）
        if len(a) < 30:
            if a == b or (len(a) >= 22 and a in b and len(b) <= len(a) * 1.6):
                return True
            continue
        # 长标题要求「前缀 + 后段」同时命中，降低误判
        if a[:50] in b and a[-28:] in b:
            return True
    return False


URL_CACHE = REPORTS / "board_urls.json"
OA_FLAGS = REPORTS / "board_oa.json"


def _oa() -> dict:
    try:
        return json.loads(OA_FLAGS.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {}


def _cache() -> dict:
    try:
        return json.loads(URL_CACHE.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {}


def build_url(doi: str) -> str:
    """Elsevier 走校园 WebVPN 文章页，其余用 DOI 落地页。"""
    if not doi:
        return ""
    cached = _cache().get(doi.lower())
    if cached:
        return cached
    if doi.lower().startswith("10.1016/"):
        try:
            sys.path.insert(0, str(BASE))
            from assist_download import build_url as _b, BASE as _BASE  # noqa
            import json as _json
            cfg = _json.loads((_BASE / "config.json").read_text(encoding="utf-8"))
            u = _b(doi, "", cfg)
            if u:
                return u
        except Exception:  # noqa: BLE001
            pass
    return f"https://doi.org/{doi}"


def _abandoned_prefixes() -> list[str]:
    """已放弃/已损坏的记录标题前缀，看板不再展示这些条目"""
    db = BASE / "kb" / "kb.sqlite"
    if not db.exists():
        return []
    import sqlite3
    try:
        conn = sqlite3.connect(str(db), timeout=20)
        rows = conn.execute(
            "SELECT title FROM lib WHERE key_points LIKE '【已放弃%'")
        out = [norm(t)[:24] for (t,) in rows if t]
        conn.close()
        return [x for x in out if len(x) >= 8]
    except Exception:
        return []


_ITEMS_CACHE: dict = {"stamp": None, "items": None}


def _items_stamp():
    """MANUAL 清单 / 归档索引 / 状态的最近修改时间，用于缓存失效"""
    paths = sorted(REPORTS.glob("MANUAL_*.csv"))
    paths += [BASE / "kb" / "papers.jsonl", STATE]
    return tuple((str(p), p.stat().st_mtime_ns if p.exists() else 0)
                 for p in paths)


def load_items() -> list[dict]:
    stamp = _items_stamp()
    if _ITEMS_CACHE["items"] is not None and _ITEMS_CACHE["stamp"] == stamp:
        return _ITEMS_CACHE["items"]
    items = _load_items_uncached()
    _ITEMS_CACHE["stamp"] = stamp
    _ITEMS_CACHE["items"] = items
    return items


def _load_items_uncached() -> list[dict]:
    arch_dois, arch_titles = load_archived()
    abandoned = _abandoned_prefixes()
    state = json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else {}
    seen: dict[str, dict] = {}
    for f in sorted(REPORTS.glob("MANUAL_*.csv")):
        try:
            rows = list(csv.DictReader(f.open(encoding="utf-8-sig")))
        except Exception:  # noqa: BLE001
            continue
        for r in rows:
            doi = (r.get("DOI") or "").strip()
            title = " ".join(re.sub(r"<[^>]+>", "", r.get("标题") or "").split())
            if not title:
                continue
            ntitle = norm(title)
            if any(ntitle.startswith(x) for x in abandoned):
                continue
            key = doi.lower() if doi else norm(title)[:60]
            if key in seen:
                continue
            # 以磁盘实际归档为准（不看用户点击）
            archived = is_archived(doi, title, arch_dois, arch_titles)
            if archived:
                continue
            seen[key] = {
                "key": key,
                "topic": r.get("主题", ""),
                "journal": " ".join((r.get("期刊") or "").split()),
                "title": title,
                "doi": doi,
                "year": (r.get("日期") or "")[:4],
                "url": build_url(doi),
                "done": archived,
                "skip": bool(state.get(key, {}).get("skip")),
                "delivery": state.get(key, {}).get("delivery", ""),
                "delivery_at": state.get(key, {}).get("delivery_at", ""),
                "clicked": bool(state.get(key, {}).get("clicked")),
                "clicked_at": state.get(key, {}).get("clicked_at", ""),
                "skip_at": state.get(key, {}).get("at", ""),
            }
    oa_map = _oa()
    for it in seen.values():
        flag = oa_map.get(it["key"]) or {}
        it["oa"] = bool(flag.get("oa"))
        it["oa_kind"] = flag.get("kind", "")
        it["oa_pdf"] = flag.get("pdf", "")
        it["oa_landing"] = flag.get("landing", "")
    items = list(seen.values())

    def rank(it: dict) -> tuple[int, int, int, int, int, int]:
        doi = (it.get("doi") or "").lower()
        is_elsevier = 0 if doi.startswith("10.1016/") else 1
        j = it["journal"]
        soil = 0 if any(k in j for k in SOIL_JOURNALS) else 1
        skipped = 1 if it.get("skip") else 0
        done = 1 if it.get("done") else 0
        oa_first = 0 if it.get("oa") else 1
        return (skipped, done, is_elsevier, oa_first, TOPIC_ORDER.get(it["topic"], 9), soil)

    items.sort(key=rank)
    return items


HTML = """<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<title>文献下载看板</title>
<style>
  :root { --bg:#f7f8fa; --card:#fff; --line:#e3e6ea; --text:#1f2328; --muted:#6b7280;
          --accent:#2563eb; --done:#16a34a; --donebg:#f0fdf4; }
  * { box-sizing: border-box; }
  body { margin:0; font:14px/1.6 -apple-system,"Segoe UI","Microsoft YaHei",sans-serif;
         background:var(--bg); color:var(--text); }
  header { position:sticky; top:0; z-index:5; background:var(--card);
           border-bottom:1px solid var(--line); padding:14px 20px; display:flex;
           align-items:center; gap:16px; flex-wrap:wrap; }
  h1 { font-size:16px; margin:0; font-weight:600; }
  .stats { color:var(--muted); font-size:13px; }
  .filters { margin-left:auto; display:flex; gap:8px; flex-wrap:wrap; }
  .bulk { display:flex; gap:8px; align-items:center; }
  .bulk button { border:1px solid var(--line); background:#fff; border-radius:6px;
                 padding:5px 12px; cursor:pointer; font-size:13px; color:var(--text); }
  .bulk button:hover { background:#eef2ff; border-color:var(--accent); color:var(--accent); }
  .tag-els { display:inline-block; padding:0 6px; border-radius:4px; background:#fff7ed;
             color:#c2410c; font-size:10px; margin-left:6px; }
  .filters button { border:1px solid var(--line); background:#fff; border-radius:6px;
                    padding:5px 12px; cursor:pointer; font-size:13px; color:var(--text); }
  .filters button.active { background:var(--accent); color:#fff; border-color:var(--accent); }
  main { padding:16px 20px 60px; }
  /* 注意：不要给 table 加 overflow:hidden —— 它会让 sticky 以 table 为滚动容器，
     导致表头粘不住、并把第一行压在表头下面（旧版的 bug）。圆角改由 td/th 继承。 */
  table { width:100%; border-collapse:separate; border-spacing:0; background:var(--card);
          border-radius:8px; box-shadow:0 1px 2px rgba(0,0,0,.04); }
  th, td { text-align:left; padding:10px 12px; border-bottom:1px solid var(--line); vertical-align:top; }
  th { background:#fafbfc; font-weight:600; font-size:12px; color:var(--muted);
       text-transform:uppercase; letter-spacing:.4px;
       /* top 由 JS 依 header 实际高度写入 --hdr-h，避免硬编码 57px 错位 */
       position:sticky; top:var(--hdr-h,0px); z-index:4;
       box-shadow:inset 0 -1px 0 var(--line); }
  tr:last-child td { border-bottom:none; }
  tr.done { background:var(--donebg); }
  tr.skip { background:#fff7ed; opacity:.85; }
  tr.skip.recv { background:#f0fdf4; opacity:.6; text-decoration:line-through; }
  tr.clicked { background:#eef2f6; }
  tr.clicked .title { color:#475569; }
  .tag-clicked { display:inline-block; padding:0 6px; border-radius:4px; background:#e2e8f0;
                 color:#475569; font-size:10px; margin-left:6px; }
  .tag-oa { display:inline-block; padding:0 6px; border-radius:4px; background:#dcfce7;
            color:#15803d; font-size:10px; margin-left:6px; }
  .tag-nooa { display:inline-block; padding:0 6px; border-radius:4px; background:#f1f5f9;
              color:#64748b; font-size:10px; margin-left:6px; }
  .status-done { color:#15803d; font-size:12px; font-weight:500; }
  .status-skip { color:#b91c1c; font-size:12px; }
  .tag-req { display:inline-block; padding:1px 7px; border-radius:10px; background:#dbeafe;
             color:#1d4ed8; font-size:10px; margin-left:6px; }
  .tag-rec { display:inline-block; padding:1px 7px; border-radius:10px; background:#dcfce7;
             color:#15803d; font-size:10px; margin-left:6px; }
  button.dlv { border:1px solid #c7d2fe; color:#3730a3; background:#fff; border-radius:6px;
               padding:3px 8px; cursor:pointer; font-size:11px; }
  button.dlv:hover { background:#eef2ff; }
  .tag-skip { display:inline-block; padding:0 6px; border-radius:4px; background:#fee2e2;
              color:#b91c1c; font-size:10px; margin-left:6px; }
  button.skipbtn { border:1px solid #fca5a5; color:#b91c1c; background:#fff;
                   border-radius:6px; padding:4px 10px; cursor:pointer; font-size:12px; }
  tr.done .title { color:var(--muted); text-decoration:line-through; }
  .idx { color:var(--muted); font-variant-numeric:tabular-nums; width:40px; }
  .title { font-weight:500; }
  .meta { color:var(--muted); font-size:12px; margin-top:2px; }
  .topic { display:inline-block; padding:1px 8px; border-radius:10px; background:#eef2ff;
           color:#3730a3; font-size:11px; white-space:nowrap; }
  .actions { display:flex; gap:8px; align-items:center; white-space:nowrap; }
  .open { border:1px solid var(--accent); color:var(--accent); background:#fff;
          border-radius:6px; padding:4px 12px; cursor:pointer; font-size:12px; }
  .open:hover { background:var(--accent); color:#fff; }
  label.chk { display:inline-flex; align-items:center; gap:5px; cursor:pointer;
              font-size:12px; color:var(--muted); }
  input[type=checkbox] { width:16px; height:16px; accent-color:var(--done); cursor:pointer; }
  .doi { color:var(--muted); font-size:11px; font-family:ui-monospace,Consolas,monospace; }
  .empty { text-align:center; color:var(--muted); padding:60px 0; }
</style>
</head>
<body>
<header>
  <h1>📥 文献下载看板</h1>
  <span class="stats" id="stats"></span>
  <span class="stats" style="color:#b45309">⚠ 请用系统浏览器（Edge）打开本页，内嵌窗口无法下载</span>
  <div class="bulk" id="bulk"></div>
  <div class="filters" id="filters"></div>
</header>
<main>
  <table>
    <thead><tr><th class="idx">#</th><th>文献</th><th>操作</th></tr></thead>
    <tbody id="rows"></tbody>
  </table>
</main>
<script>
let ITEMS = [];
let FILTER = 'all';

function link(it) {
  return it.url || ('https://doi.org/' + it.doi);
}
function render() {
  const rows = document.getElementById('rows');
  const list = ITEMS.filter(it => {
    if (FILTER === 'todo') return !it.done;
    if (FILTER === 'done') return it.done;
    if (FILTER === 'skip') return it.skip;
    if (FILTER === 'req') return it.skip && it.delivery === 'requested';
    if (FILTER === 'rec') return it.skip && it.delivery === 'received';
    if (FILTER === 'oa') return it.oa && !it.done && !it.skip;
    if (FILTER === 'nooa') return !it.oa && !it.done && !it.skip;
    return true;
  });
  document.getElementById('stats').textContent =
    `共 ${ITEMS.length} 篇 · 待下载 ${ITEMS.filter(i=>!i.done && !i.skip).length} · 已完成 ${ITEMS.filter(i=>i.done).length} · 需传递 ${ITEMS.filter(i=>i.skip).length}（已申请 ${ITEMS.filter(i=>i.delivery==='requested').length} · 已收到 ${ITEMS.filter(i=>i.delivery==='received').length}） · OA 可下 ${ITEMS.filter(i=>i.oa && !i.skip).length} · 已打开 ${ITEMS.filter(i=>i.clicked && !i.skip).length}`;
  if (!list.length) { rows.innerHTML = '<tr><td colspan="3" class="empty">没有条目</td></tr>'; return; }
  rows.innerHTML = list.map((it, i) => `
    <tr class="${it.skip ? ('skip' + (it.delivery === 'received' ? ' recv' : '')) : (it.clicked ? 'clicked' : '')}">
      <td class="idx">${i + 1}</td>
      <td>
        <div class="title">${escapeHtml(it.title)}</div>
        <div class="meta"><span class="topic">${escapeHtml(it.topic)}</span>${(it.doi||'').toLowerCase().startsWith('10.1016/') ? '<span class="tag-els">Elsevier·WebVPN</span>' : ''}${it.skip ? '<span class="tag-skip">需文献传递</span>' : (it.oa ? `<span class="tag-oa">OA 可下·${escapeHtml(it.oa_kind)}</span>` : '<span class="tag-nooa">无 OA</span>')}${it.clicked ? '<span class="tag-clicked">已打开</span>' : ''}
          ${escapeHtml(it.journal)} · ${escapeHtml(it.year)}
          <span class="doi">${escapeHtml(it.doi)}</span></div>
      </td>
      <td><div class="actions">
        ${it.oa_pdf ? `<button class="open" onclick="openUrl('${it.key}','pdf')">打开 PDF</button>` : ''}
        <button class="open" onclick="openItem('${it.key}')">打开原文</button>
        ${it.done ? '<span class="status-done">✓ 已归档</span>'
          : (it.skip
              ? `<span class="status-skip">📚 待文献传递</span>`
                + (it.delivery === 'requested' ? `<span class="tag-req">已申请 ${escapeHtml((it.delivery_at||'').slice(5,10))}</span>` : '')
                + (it.delivery === 'received' ? '<span class="tag-rec">已收到</span>' : '')
                + `<button class="dlv" onclick="setDelivery('${it.key}','requested')">已申请</button>`
                + `<button class="dlv" onclick="setDelivery('${it.key}','received')">已收到</button>`
              : `<button class="skipbtn" onclick="markSkip('${it.key}')">找不到 → 转传递</button>`)}
      </div></td>
    </tr>`).join('');
}
function escapeHtml(s) {
  return (s||'').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
}
async function refreshOnly() {
  toast('正在检查 Downloads 与 inbox…');
  try {
    const r = await fetch('/api/refresh', {method:'POST', headers:{'content-type':'application/json'},
      body: '{}'});
    const d = await r.json();
    const items = await fetch('/api/items');
    ITEMS = await items.json();
    render();
    toast(d.archived || d.moved
      ? `已扫描 ${d.pending} 个文件：归档 ${d.archived}，移出 ${d.moved}`
      : d.note || '已刷新');
  } catch (e) {
    toast('刷新失败');
  }
}
async function doArchive() {
  toast('正在扫描 Downloads 与 inbox 并归档…');
  try {
    const r = await fetch('/api/archive', {method:'POST', headers:{'content-type':'application/json'},
      body: '{}'});
    const d = await r.json();
    if (!d.ok) { toast('归档失败：' + (d.error || '')); return; }
    const items = await fetch('/api/items');
    ITEMS = await items.json();
    render();
    toast(`归档完成：新增 ${d.archived} 篇，移出 ${d.moved} 篇`);
  } catch (e) {
    toast('归档请求失败');
  }
}
function toast(msg) {
  let el = document.getElementById('toast');
  if (!el) {
    el = document.createElement('div');
    el.id = 'toast';
    el.style.cssText = 'position:fixed;left:50%;bottom:28px;transform:translateX(-50%);' +
      'background:#1f2328;color:#fff;padding:10px 18px;border-radius:8px;font-size:13px;' +
      'z-index:99;opacity:0;transition:opacity .2s;box-shadow:0 4px 16px rgba(0,0,0,.2)';
    document.body.appendChild(el);
  }
  el.textContent = msg;
  el.style.opacity = '1';
  clearTimeout(el._t);
  el._t = setTimeout(() => { el.style.opacity = '0'; }, 2600);
}
async function setDelivery(key, status) {
  const it = ITEMS.find(x => x.key === key);
  if (it) { it.delivery = status; it.skip = true; render(); }
  try {
    await fetch('/api/delivery', {method:'POST', headers:{'content-type':'application/json'},
      body: JSON.stringify({key, status})});
    toast(status === 'requested' ? '已标记：已申请传递' : '已标记：已收到文献');
  } catch (e) { toast('保存失败'); }
}
async function markSkip(key) {
  const it = ITEMS.find(x => x.key === key);
  if (!it) return;
  it.skip = true; render();
  const r = await fetch('/api/skip', {method:'POST', headers:{'content-type':'application/json'},
    body: JSON.stringify({key})});
  const d = await r.json();
  toast(d.added ? '已加入图书馆文献传递清单' : '已标记为待传递');
}
async function bulkOpen(n) {
  const pend = ITEMS.filter(i => !i.done && !i.skip).slice(0, n);
  if (!pend.length) return;
  const r = await fetch('/api/open', {method:'POST', headers:{'content-type':'application/json'},
    body: JSON.stringify({keys: pend.map(i => i.key)})});
  const d = await r.json();
  toast(`已在系统浏览器打开 ${d.opened || 0} 个页面`);
}
async function bulkOpenElsevier() {
  const els = ITEMS.filter(i => !i.done && !i.skip && (i.doi || '').toLowerCase().startsWith('10.1016/'));
  if (!els.length) { alert('没有待下载的 Elsevier 文献'); return; }
  const r2 = await fetch('/api/open', {method:'POST', headers:{'content-type':'application/json'},
    body: JSON.stringify({keys: els.slice(0, 12).map(i => i.key)})});
  const d2 = await r2.json();
  toast(`已在系统浏览器打开 ${d2.opened || 0} 个 Elsevier 页面`);
}
async function openUrl(key, which) {
  const it = ITEMS.find(x => x.key === key);
  if (!it) return;
  markClick(key);
  const url = which === 'pdf' ? it.oa_pdf : (it.oa_landing || link(it));
  if (!url) return;
  try {
    const r = await fetch('/api/open_url', {method:'POST', headers:{'content-type':'application/json'},
      body: JSON.stringify({url})});
    const d = await r.json();
    if (!d.opened) fallbackOpen(url);
  } catch (e) { fallbackOpen(url); }
}
async function markClick(key) {
  const it = ITEMS.find(x => x.key === key);
  if (it) { it.clicked = true; render(); }
  try {
    await fetch('/api/click', {method:'POST', headers:{'content-type':'application/json'},
      body: JSON.stringify({key})});
  } catch (e) {}
}
async function openItem(key) {
  const it = ITEMS.find(x => x.key === key);
  if (!it) return;
  markClick(key);
  // 交给服务端用系统浏览器打开，避免内嵌 webview 无法下载/加载失败
  try {
    const r = await fetch('/api/open', {method:'POST', headers:{'content-type':'application/json'},
      body: JSON.stringify({keys:[key]})});
    const d = await r.json();
    if (!d.opened) fallbackOpen(link(it));
  } catch (e) { fallbackOpen(link(it)); }
}
function fallbackOpen(url) {
  const a = document.createElement('a');
  a.href = url; a.target = '_blank'; a.rel = 'noopener';
  document.body.appendChild(a); a.click(); a.remove();
}
async function toggle(key, done) {
  const it = ITEMS.find(x => x.key === key);
  if (it) it.done = done;
  render();
  try {
    await fetch('/api/toggle', {method:'POST', headers:{'content-type':'application/json'},
      body: JSON.stringify({key, done})});
  } catch (e) { console.error(e); }
}
function setFilter(f) {
  FILTER = f;
  document.querySelectorAll('.filters button').forEach(b =>
    b.classList.toggle('active', b.dataset.f === f));
  render();
}
async function boot() {
  const r = await fetch('/api/items');
  ITEMS = await r.json();
  const box = document.getElementById('filters');
  box.innerHTML = `
    <button data-f="all" class="active" onclick="setFilter('all')">全部</button>
    <button data-f="todo" onclick="setFilter('todo')">待下载</button>
    <button data-f="done" onclick="setFilter('done')">已完成</button>
    <button data-f="skip" onclick="setFilter('skip')">需传递</button>
    <button data-f="req" onclick="setFilter('req')">已申请</button>
    <button data-f="rec" onclick="setFilter('rec')">已收到</button>
    <button data-f="oa" onclick="setFilter('oa')">OA 可下</button>
    <button data-f="nooa" onclick="setFilter('nooa')">无 OA</button>`;
  document.getElementById('bulk').innerHTML = `
    <button onclick="bulkOpen(3)">批量打开前 3 篇</button>
    <button onclick="bulkOpen(5)">前 5 篇</button>
    <button onclick="bulkOpenElsevier()">打开全部 Elsevier</button>
    <button onclick="refreshOnly()">↻ 刷新（含扫盘）</button>
    <button onclick="doArchive()">📥 强制归档</button>`;
  render();
}
boot();
</script>
<script>
/* 修正表头粘性定位：按 header 实际高度设置 --hdr-h，
   取代旧版硬编码的 top:57px（header 换行时会错位，把第一行文献盖住）。 */
(function () {
  var hdr = document.querySelector('header');
  if (!hdr) return;
  function sync() {
    var h = Math.ceil(hdr.getBoundingClientRect().height);
    if (h > 0) document.documentElement.style.setProperty('--hdr-h', h + 'px');
  }
  sync();
  window.addEventListener('resize', sync);
  window.addEventListener('load', sync);
  if (window.ResizeObserver) new ResizeObserver(sync).observe(hdr);
  /* 首行兜底：万一仍被遮挡，滚动时给首行留出与表头等高的上边距 */
  var m = document.querySelector('main');
  if (m) m.style.scrollMarginTop = '0px';
})();
</script>
</body>
</html>
"""


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):  # noqa: D102
        pass

    def _send(self, code: int, body: bytes, ctype: str = "application/json; charset=utf-8") -> None:
        self.send_response(code)
        self.send_header("content-type", ctype)
        self.send_header("content-length", str(len(body)))
        self.send_header("cache-control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:  # noqa: N802
        path = urlparse(self.path).path
        if path in ("/", "/index.html"):
            self._send(200, HTML.encode("utf-8"), "text/html; charset=utf-8")
            return
        if path == "/api/items":
            try:
                items = load_items()
            except Exception as exc:  # noqa: BLE001
                self._send(500, json.dumps({"error": str(exc)}).encode())
                return
            self._send(200, json.dumps(items, ensure_ascii=False).encode("utf-8"))
            return
        self._send(404, b'{"error":"not found"}')

    def do_POST(self) -> None:  # noqa: N802
        if urlparse(self.path).path == "/api/refresh":
            # 先做廉价的目录扫描：只看文件名，不解析 PDF
            import autoarchive as _aa
            pending = []
            for d0 in _aa.SCAN_DIRS:
                if d0.is_dir():
                    pending += [f for f in d0.glob("*.pdf") if not f.name.startswith("_")]
            archived_n, moved_n, note = 0, 0, ""
            if pending:
                try:
                    s = _aa.run_archive(verbose=False)
                    archived_n = s["archived"]
                    moved_n = s.get("moved_out", 0)
                    import subprocess
                    subprocess.run([sys.executable, str(BASE / "build_kb.py")],
                                   cwd=str(BASE), capture_output=True, timeout=900)
                    note = f"扫描到 {len(pending)} 个待处理文件"
                except Exception as exc:  # noqa: BLE001
                    note = f"归档出错: {exc}"
            else:
                note = "Downloads/inbox 无新文件"
            body = json.dumps({"ok": True, "archived": archived_n, "moved": moved_n,
                               "pending": len(pending), "note": note},
                              ensure_ascii=False).encode("utf-8")
            self._send(200, body)
            return
        if urlparse(self.path).path == "/api/archive":
            try:
                import autoarchive
                s = autoarchive.run_archive(verbose=False)
                import subprocess
                subprocess.run([sys.executable, str(BASE / "build_kb.py")],
                               cwd=str(BASE), capture_output=True, timeout=900)
                body = json.dumps({"ok": True, "archived": s["archived"],
                                   "moved": s.get("moved_out", 0),
                                   "errors": s.get("move_errors", [])}, ensure_ascii=False).encode("utf-8")
                self._send(200, body)
            except Exception as exc:  # noqa: BLE001
                self._send(500, json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False).encode("utf-8"))
            return
        if urlparse(self.path).path == "/api/click":
            try:
                length = int(self.headers.get("content-length") or 0)
                payload = json.loads(self.rfile.read(length) or b"{}")
                key = (payload.get("key") or "").strip()
            except Exception:  # noqa: BLE001
                self._send(400, b'{"error":"bad json"}')
                return
            import datetime as dt
            state = json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else {}
            rec = state.get(key) or {}
            rec["clicked"] = True
            rec["clicked_at"] = dt.datetime.now().isoformat(timespec="seconds")
            state[key] = rec
            STATE.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")
            self._send(200, b'{"ok":true}')
            return
        if urlparse(self.path).path == "/api/delivery":
            try:
                length = int(self.headers.get("content-length") or 0)
                payload = json.loads(self.rfile.read(length) or b"{}")
                key = (payload.get("key") or "").strip()
                status = (payload.get("status") or "").strip()
            except Exception:  # noqa: BLE001
                self._send(400, b'{"error":"bad json"}')
                return
            if not key:
                self._send(400, b'{"error":"no key"}')
                return
            import datetime as dt
            now = dt.datetime.now().isoformat(timespec="seconds")
            st = json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else {}
            rec = st.get(key) or {}
            rec["skip"] = True
            if status:
                rec["delivery"] = status
                rec["delivery_at"] = now
            else:
                rec.pop("delivery", None)
                rec.pop("delivery_at", None)
            st[key] = rec
            STATE.write_text(json.dumps(st, ensure_ascii=False, indent=1), encoding="utf-8")
            # 同步到清单 CSV
            import csv as _csv
            req_csv = REPORTS / "LIBRARY_REQUEST.csv"
            if req_csv.exists():
                rows = list(_csv.DictReader(req_csv.open(encoding="utf-8-sig")))
                if rows:
                    fields = list(rows[0].keys())
                    if "传递状态" not in fields:
                        fields.append("传递状态")
                    if "申请日期" not in fields:
                        fields.append("申请日期")
                    it = next((i for i in load_items() if i["key"] == key), None)
                    doi = (it.get("doi") if it else "") or ""
                    changed = False
                    for r in rows:
                        if doi and (r.get("DOI") or "").strip().lower() == doi.lower():
                            label = {"requested": "已申请", "received": "已收到"}.get(status, "未申请")
                            r["传递状态"] = label
                            if status in ("requested", "received"):
                                r["申请日期"] = r.get("申请日期") or now[:10]
                            changed = True
                            break
                    if changed:
                        with req_csv.open("w", newline="", encoding="utf-8-sig") as fh:
                            w = _csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore")
                            w.writeheader()
                            w.writerows(rows)
            self._send(200, json.dumps({"ok": True, "status": status}, ensure_ascii=False).encode())
            return
        if urlparse(self.path).path == "/api/skip":
            try:
                length = int(self.headers.get("content-length") or 0)
                payload = json.loads(self.rfile.read(length) or b"{}")
                key = (payload.get("key") or "").strip()
            except Exception:  # noqa: BLE001
                self._send(400, b'{"error":"bad json"}')
                return
            if not key:
                self._send(400, b'{"error":"no key"}')
                return
            import datetime as dt
            state = json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else {}
            state[key] = {"skip": True, "at": dt.datetime.now().isoformat(timespec="seconds")}
            STATE.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")
            # 追加到文献传递清单
            added = False
            by_key = {it["key"]: it for it in load_items()}
            it = by_key.get(key)
            if it:
                req_csv = REPORTS / "LIBRARY_REQUEST.csv"
                new = not req_csv.exists()
                import csv as _csv
                with req_csv.open("a", newline="", encoding="utf-8-sig") as fh:
                    w = _csv.writer(fh)
                    if new:
                        w.writerow(["标题", "期刊", "年份", "DOI", "主题", "备注"])
                    w.writerow([it["title"], it["journal"], it["year"], it["doi"],
                                it["topic"], "本地无 OA，需文献传递"])
                added = True
            self._send(200, json.dumps({"ok": True, "added": added}).encode())
            return
        if urlparse(self.path).path == "/api/open_url":
            try:
                length = int(self.headers.get("content-length") or 0)
                payload = json.loads(self.rfile.read(length) or b"{}")
                url = (payload.get("url") or "").strip()
            except Exception:  # noqa: BLE001
                self._send(400, b'{"error":"bad json"}')
                return
            if not url:
                self._send(400, b'{"error":"no url"}')
                return
            exe = Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe")
            if not exe.exists():
                exe = Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe")
            import subprocess
            if exe.exists():
                # 必须开新窗口：Edge 在只剩一个标签时会复用并替换该标签，把看板顶掉
                subprocess.Popen([str(exe), "--new-window", url], close_fds=True)
            else:
                os.startfile(url)  # type: ignore[attr-defined]
            self._send(200, json.dumps({"ok": True, "opened": 1}).encode())
            return
        if urlparse(self.path).path == "/api/open":
            try:
                length = int(self.headers.get("content-length") or 0)
                payload = json.loads(self.rfile.read(length) or b"{}")
                keys = payload.get("keys") or []
            except Exception:  # noqa: BLE001
                self._send(400, b'{"error":"bad json"}')
                return
            urls = []
            by_key = {it["key"]: it for it in load_items()}
            for k in keys[:12]:
                it = by_key.get(k)
                if it and it.get("url"):
                    urls.append(it["url"])
            if not urls:
                self._send(400, b'{"error":"no urls"}')
                return
            exe = Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe")
            if not exe.exists():
                exe = Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe")
            import subprocess
            if exe.exists():
                subprocess.Popen([str(exe), "--new-window", *urls], close_fds=True)
            else:
                for u in urls:
                    os.startfile(u)  # type: ignore[attr-defined]
            self._send(200, json.dumps({"ok": True, "opened": len(urls)}).encode())
            return
        if urlparse(self.path).path != "/api/toggle":
            self._send(404, b'{"error":"not found"}')
            return
        try:
            length = int(self.headers.get("content-length") or 0)
            payload = json.loads(self.rfile.read(length) or b"{}")
        except Exception:  # noqa: BLE001
            self._send(400, b'{"error":"bad json"}')
            return
        key = (payload.get("key") or "").strip()
        done = bool(payload.get("done"))
        skip = bool(payload.get("skip"))
        state = json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else {}
        import datetime as dt
        if skip:
            state[key] = {"skip": True, "at": dt.datetime.now().isoformat(timespec="seconds")}
        elif done:
            state[key] = {"done": True, "at": dt.datetime.now().isoformat(timespec="seconds")}
        else:
            state.pop(key, None)
        STATE.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")
        self._send(200, json.dumps({"ok": True, "done": done}).encode())


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--no-archive", action="store_true", help="跳过启动归档")
    ap.add_argument("--open", action="store_true")
    args = ap.parse_args()

    if not args.no_archive:
        print("== 启动归档：扫描 Downloads 与 inbox ==")
        try:
            import autoarchive
            s = autoarchive.run_archive(verbose=True)
            print(f"   新增归档 {s['archived']} 篇 · 已在库移出 {s['skipped']} 篇")
            if s["archived"]:
                print("   重建知识库...")
                import subprocess
                subprocess.run([sys.executable, str(BASE / "build_kb.py")],
                               cwd=str(BASE), capture_output=True, timeout=600)
        except Exception as exc:  # noqa: BLE001
            print(f"   启动归档失败（继续启动）: {exc}")

    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    pid_file = REPORTS / "board.pid"
    pid_file.parent.mkdir(parents=True, exist_ok=True)
    pid_file.write_text(str(os.getpid()), encoding="utf-8")
    url = f"http://127.0.0.1:{args.port}/"
    print(f"看板已启动: {url}")
    items = load_items()
    print(f"条目: {len(items)} 篇（待下载 {sum(1 for i in items if not i['done'])}）")
    if args.open:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止")
    finally:
        try:
            (REPORTS / "board.pid").unlink(missing_ok=True)
        except Exception:  # noqa: BLE001
            pass


if __name__ == "__main__":
    main()
