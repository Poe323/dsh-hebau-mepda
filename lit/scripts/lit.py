# -*- coding: utf-8 -*-
"""lit — 文献分层结构化整理策略 命令行内核

三层：L1 机器字段 / L2 判断字段 / L3 精读产物
设计要点：页码锚点贯穿、门禁可交互选择、写库幂等、认领+链锁防并发重复。

用法（由 dsh-lit-layers 插件的工具调用，也可单独跑）：
  python lit.py init                 建表 + 写默认配置
  python lit.py index                扫描文献根，增量入库
  python lit.py l1 [--limit N]       抽取 L1 字段（numbers/method/anchor）
  python lit.py dossier --n 8        生成 L2 依据包（落 reports/dossier_<ts>.md）
  python lit.py commit-l2 <json>     回写 L2 三栏（校验后写）
  python lit.py gate-presets         列出门禁候选
  python lit.py gate-set --preset X [--script P] [--on-fail block|warn|record]
  python lit.py commit-l3 <ids...>   按选定门禁验收 docx → 写标注 + 台账
  python lit.py status               三层覆盖与质量分布
"""
from __future__ import annotations

import argparse
import glob
import html as _html
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_CONFIG = os.path.join(
    os.environ.get("DSH_HOME", os.path.expanduser("~/.dsh")),
    "literature-workbench", "lit.config.json")


# ---------------------------------------------------------------- 配置与库

def load_config(path: str | None = None) -> dict:
    p = path or os.environ.get("LIT_CONFIG") or DEFAULT_CONFIG
    if not os.path.isfile(p):
        raise SystemExit(f"缺少配置：{p}（先跑 lit.py init --root <文献根>）")
    cfg = json.load(open(p, encoding="utf-8"))
    cfg.setdefault("db", os.path.join(os.path.dirname(os.path.abspath(p)), "kb", "kb.sqlite"))
    return cfg


def reports_dir(cfg: dict) -> str:
    """精读产物目录：优先 cfg['reportsDir']，否则配置目录下 reports。"""
    d = cfg.get("reportsDir") or os.path.join(os.path.dirname(os.path.abspath(cfg["db"])),
                                               "..", "reports")
    d = os.path.abspath(d)
    os.makedirs(d, exist_ok=True)
    return d


def connect(cfg: dict) -> sqlite3.Connection:
    db = cfg["db"]
    os.makedirs(os.path.dirname(db), exist_ok=True)
    c = sqlite3.connect(db, timeout=120)
    c.execute("PRAGMA journal_mode=WAL")
    c.executescript(SCHEMA)
    return c


def ensure_fitz(cfg: dict):
    """确保能 import fitz（PyMuPDF）。

    插件目录本身不含三方库，按以下顺序找：
      1) 已在环境里
      2) cfg["pylib"]
      3) 文献根同级的 pylib
      4) 配置目录同级的 pylib
    都失败则返回 None，调用方必须显式告警而不是静默产出 0。
    """
    try:
        import fitz  # noqa
        return fitz
    except Exception:
        pass
    cands = []
    if cfg.get("pylib"):
        cands.append(cfg["pylib"])
    base = os.path.dirname(os.path.abspath(cfg.get("root", ".")))
    cands += [os.path.join(base, "pylib"),
              os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(cfg["db"]))), "pylib")]
    for p in cands:
        if p and os.path.isdir(p) and p not in sys.path:
            sys.path.insert(0, p)
            try:
                import fitz  # noqa
                return fitz
            except Exception:
                continue
    return None


SCHEMA = """
CREATE TABLE IF NOT EXISTS docs(
  id INTEGER PRIMARY KEY, rel TEXT UNIQUE, title TEXT, year TEXT, year_src TEXT,
  doi TEXT, pages INTEGER, chars INTEGER, topic TEXT, flags TEXT);
CREATE TABLE IF NOT EXISTS l1(
  id INTEGER PRIMARY KEY, numbers TEXT, method TEXT, anchor TEXT, filled_by TEXT);
CREATE TABLE IF NOT EXISTS l2(
  id INTEGER PRIMARY KEY, strength TEXT, limits TEXT, utility TEXT, at TEXT);
CREATE TABLE IF NOT EXISTS l3(
  id INTEGER PRIMARY KEY, digest TEXT, level TEXT, gate TEXT, at TEXT);
CREATE TABLE IF NOT EXISTS excluded(id INTEGER PRIMARY KEY, reason TEXT, at TEXT);
CREATE TABLE IF NOT EXISTS duplicates(
  grp INTEGER, id INTEGER, role TEXT, note TEXT, at TEXT, PRIMARY KEY(grp,id));
CREATE TABLE IF NOT EXISTS mismatch(id INTEGER PRIMARY KEY, reason TEXT, at TEXT);
CREATE TABLE IF NOT EXISTS claims(
  id INTEGER PRIMARY KEY, claim TEXT, evidence_type TEXT, evidence_level TEXT,
  usable_for TEXT, not_for TEXT, source TEXT, at TEXT);
CREATE TABLE IF NOT EXISTS ledger(id INTEGER, level TEXT, gate TEXT, at TEXT);
CREATE TABLE IF NOT EXISTS l3_legacy(
  id INTEGER PRIMARY KEY, digest TEXT, gate TEXT, moved_at TEXT);
CREATE TABLE IF NOT EXISTS cost(id INTEGER, layer TEXT, est_in INTEGER, est_out INTEGER,
  est_cny REAL, at TEXT);
CREATE TABLE IF NOT EXISTS recommend_history(
  id INTEGER PRIMARY KEY, status TEXT, first_seen TEXT, last_seen TEXT, note TEXT);
-- 兼容旧门禁/OCR/结构化脚本：lib 作为真实表保留，并由 docs 自动同步。
CREATE TABLE IF NOT EXISTS lib(
  id INTEGER PRIMARY KEY, rel TEXT, title TEXT, year TEXT, doi TEXT,
  collection TEXT, topic1 TEXT, topic2 TEXT, pages TEXT, chars TEXT,
  topic TEXT, topic_hit TEXT, abstract TEXT, key_points TEXT,
  year_src TEXT, year_old TEXT);
CREATE TRIGGER IF NOT EXISTS docs_lib_ai AFTER INSERT ON docs BEGIN
  INSERT OR REPLACE INTO lib(id,rel,title,year,doi,collection,topic1,topic2,
    pages,chars,topic,topic_hit,abstract,key_points,year_src,year_old)
  VALUES(new.id,new.rel,new.title,new.year,new.doi,'',new.topic,'',
    new.pages,new.chars,new.topic,'','','',new.year_src,'');
END;
CREATE TRIGGER IF NOT EXISTS docs_lib_au AFTER UPDATE OF rel,title,year,doi,topic,year_src ON docs BEGIN
  UPDATE lib SET rel=new.rel,title=new.title,year=new.year,doi=new.doi,
    topic=new.topic,topic1=new.topic,year_src=new.year_src WHERE id=new.id;
END;
CREATE TRIGGER IF NOT EXISTS docs_lib_ad AFTER DELETE ON docs BEGIN
  DELETE FROM lib WHERE id=old.id;
END;
CREATE TABLE IF NOT EXISTS read_struct(
  lib_id INTEGER PRIMARY KEY, question TEXT, system TEXT, method TEXT,
  numbers TEXT, strength TEXT, limits TEXT, utility TEXT,
  anchor TEXT, snippet TEXT, level TEXT, filled_by TEXT, checked_at TEXT);
CREATE TABLE IF NOT EXISTS ocr_text(
  rel TEXT PRIMARY KEY, pages INT, chars INT, conf REAL, text TEXT, ts TEXT);
CREATE TABLE IF NOT EXISTS meta(
  id TEXT PRIMARY KEY, path TEXT, title TEXT, cn_title TEXT, doi TEXT,
  topic TEXT, journal TEXT, year TEXT, abstract TEXT, cn_abs TEXT, key_points TEXT);
CREATE TABLE IF NOT EXISTS paper_tags(
  paper_id INTEGER, source TEXT, tag TEXT, PRIMARY KEY(paper_id, source, tag));
CREATE TABLE IF NOT EXISTS insights(
  id INTEGER PRIMARY KEY AUTOINCREMENT, scope TEXT, topic TEXT, kind TEXT,
  priority INTEGER, statement TEXT, evidence TEXT, created TEXT);
"""


def cmd_init(a):
    root = os.path.abspath(a.root or os.getcwd())
    p = os.path.abspath(a.config or DEFAULT_CONFIG)
    cfg = {"root": root, "db": os.path.join(os.path.dirname(p), "kb", "kb.sqlite"),
           "topics": a.topics or [], "gate": "kb/lit.gate.json",
           "budget": {"l3PerRound": 6, "maxParallel": 8}}
    # 自动探测含 PyMuPDF 的 pylib（环境变量优先，其次向上找）
    cands = [os.environ.get("LIT_PYLIB", "")]
    d0 = os.path.dirname(p)
    for _ in range(5):
        cands.append(os.path.join(d0, "pylib"))
        d0 = os.path.dirname(d0)
    for c in cands:
        if c and os.path.isdir(c) and os.path.isfile(os.path.join(c, "fitz", "__init__.py")):
            cfg["pylib"] = c
            break
    if not os.path.isfile(p):
        os.makedirs(os.path.dirname(p), exist_ok=True)
        json.dump(cfg, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    cfg = load_config(p)
    c = connect(cfg)
    c.executescript(SCHEMA)
    c.commit()
    n = c.execute("SELECT COUNT(*) FROM docs").fetchone()[0]
    c.close()
    print(f"初始化完成\n  配置 {p}\n  文献根 {cfg['root']}\n  库 {cfg['db']}\n  现有 {n} 条")


def cmd_index(a):
    cfg = load_config(a.config)
    c = connect(cfg)
    has = {r[0] for r in c.execute("SELECT rel FROM docs")}
    fitz = ensure_fitz(cfg)
    if fitz is None:
        print("警告：找不到 PyMuPDF，页数与字数将记为 0；l1 会因此抽不到正文。")
    added = 0
    for dirpath, _, files in os.walk(cfg["root"]):
        for f in files:
            if not f.lower().endswith(".pdf"):
                continue
            p = os.path.join(dirpath, f)
            rel = os.path.relpath(p, cfg["root"])
            if rel in has:
                continue
            pages = chars = 0
            try:
                d = fitz.open(p)
                pages = d.page_count
                txt = "".join(d.load_page(i).get_text("text") or ""
                              for i in range(min(pages, 40)))
                chars = len(re.sub(r"\s+", "", txt))
                d.close()
            except Exception:
                pass
            title = re.sub(r"\.pdf$", "", f, flags=re.I)[:200]
            y = re.search(r"(19|20)\d{2}", title)
            c.execute("INSERT OR IGNORE INTO docs(rel,title,year,pages,chars) "
                      "VALUES(?,?,?,?,?)", (rel, title, y.group(0) if y else "", pages, chars))
            added += 1
    c.commit()
    n = c.execute("SELECT COUNT(*) FROM docs").fetchone()[0]
    c.close()
    print(f"新增入库 {added} 篇，共 {n} 篇")


def cmd_ingest(a):
    """检索→整理桥：把搜索下载的 PDF 复制到文献根 inbox，归档并同步 docs/KB。"""
    cfg = load_config(a.config)
    root = cfg.get("root", "")
    project = os.path.dirname(os.path.dirname(os.path.abspath(cfg["db"])))
    inbox = os.path.join(root, "inbox")
    if a.from_dir:
        srcs = [a.from_dir]
    else:
        home = os.environ.get("DSH_HOME") or os.path.join(os.path.expanduser("~"), ".dsh")
        srcs = [os.path.join(home, "free-literature", "pdfs")]
    copied = 0
    for src in srcs:
        if not src or not os.path.isdir(src):
            continue
        for dirpath, _, files in os.walk(src):
            for f in files:
                if not f.lower().endswith(".pdf"):
                    continue
                s = os.path.join(dirpath, f)
                os.makedirs(inbox, exist_ok=True)
                d = os.path.join(inbox, f)
                if os.path.abspath(s).lower() == os.path.abspath(d).lower():
                    continue
                if not os.path.exists(d):
                    shutil.copy2(s, d)
                    copied += 1
    if copied:
        print(f"复制 {copied} 个 PDF 到 {inbox}")
    else:
        print("没有新的搜索下载 PDF 可复制")
    if not a.no_archive and os.path.isfile(os.path.join(project, "autoarchive.py")):
        r = subprocess.run([sys.executable, os.path.join(project, "autoarchive.py")],
                           cwd=project, capture_output=True, text=True, encoding="utf-8",
                           errors="replace", env=dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1"))
        out = (r.stdout or "") + (r.stderr or "")
        print("归档: " + " | ".join(out.strip().splitlines()[-3:]))
    if not a.no_kb and os.path.isfile(os.path.join(project, "build_kb.py")):
        r = subprocess.run([sys.executable, os.path.join(project, "build_kb.py")],
                           cwd=project, capture_output=True, text=True, encoding="utf-8",
                           errors="replace", env=dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1"))
        out = (r.stdout or "") + (r.stderr or "")
        print("知识库: " + " | ".join(out.strip().splitlines()[-3:]))
    if not a.no_index:
        cmd_index(argparse.Namespace(config=a.config))
        print("docs 索引: 已更新")
    return 0


# L1 词表：默认按生物/农学口径，可被 cfg["l1"] 覆盖（见 vocab 子命令）
DEFAULT_NUM_WORDS = ["提高", "降低", "增加", "减少", "抑制率", "降解率", "产率",
                     "酶活", "IC50", "Km", "Vmax", "回收率", "转化率"]
DEFAULT_UNITS = ["%", "％", "U/mL", "U/g", "mg/L", "μg/mL", "μmol/L", "mmol/L",
                 "mg/kg", "倍", "d", "h"]
DEFAULT_METH_WORDS = ["pH", "温度", "转速", "接种量", "培养", "发酵", "时间", "含水率"]
DEFAULT_METH_UNITS = ["℃", "%", "h", "d", "r/min", "rpm"]



_FW = {ord("０") + i: str(i) for i in range(10)}
_FW.update({ord("．"): ".", ord("％"): "%", ord("－"): "-", ord("　"): " "})


def normalize_cn(t: str) -> str:
    """全角数字与符号转半角，减少中文 PDF 的漏抽"""
    return t.translate(_FW)


def vocab_of(cfg):
    """返回 (num_re, meth_re, 词表dict)；词表来自配置，缺省用内置口径"""
    v = dict(cfg.get("l1") or {})
    nw = v.get("num_words") or DEFAULT_NUM_WORDS
    nu = v.get("num_units") or DEFAULT_UNITS
    mw = v.get("meth_words") or DEFAULT_METH_WORDS
    mu = v.get("meth_units") or DEFAULT_METH_UNITS
    esc = lambda xs: "|".join(re.escape(x) for x in xs)
    num = re.compile(r"(?:" + esc(nw) + r")[^。；;]{0,40}?(\d+(?:\.\d+)?\s*(?:" + esc(nu) + r"))")
    meth = re.compile(r"(?:" + esc(mw) + r")[^。；;]{0,30}?(\d+(?:\.\d+)?\s*(?:" + esc(mu) + r"))")
    return num, meth, {"num_words": nw, "num_units": nu, "meth_words": mw, "meth_units": mu}


def cmd_adopt(a):
    """沿用既有库的文献目录（保留原 id，使旧 DIGEST 仍能对上）"""
    cfg = load_config(a.config)
    src = a.source
    if not os.path.isfile(src):
        raise SystemExit(f"源库不存在：{src}")
    s = sqlite3.connect(src, timeout=60)
    cols = {r[1] for r in s.execute("PRAGMA table_info(lib)")}
    if not cols:
        raise SystemExit("源库没有 lib 表，无法沿用")
    sel = "SELECT id,rel,title,COALESCE(year,''),COALESCE(doi,''),COALESCE(pages,0),COALESCE(chars,0),COALESCE(topic,'') FROM lib"
    rows = [r for r in s.execute(sel)]
    s.close()
    c = connect(cfg)
    n = 0
    for rid, rel, title, year, doi, pages, chars, topic in rows:
        c.execute("INSERT OR REPLACE INTO docs(id,rel,title,year,doi,pages,chars,topic,flags) "
                  "VALUES(?,?,?,?,?,?,?,?,COALESCE((SELECT flags FROM docs WHERE id=?),''))",
                  (rid, rel, title, year, doi, pages, chars, topic, rid))
        n += 1
    # 顺带并入既有的 L1/L2 判断（若源库有 read_struct）
    l1n = l2n = 0
    try:
        s2 = sqlite3.connect(src, timeout=60)
        cols = {r[1] for r in s2.execute("PRAGMA table_info(read_struct)")}
        if cols:
            for rid, nums, meth, anch, fb in s2.execute(
                    "SELECT lib_id,COALESCE(numbers,''),COALESCE(method,''),"
                    "COALESCE(anchor,''),COALESCE(filled_by,'') FROM read_struct"):
                c.execute("INSERT OR REPLACE INTO l1(id,numbers,method,anchor,filled_by) "
                          "VALUES(?,?,?,?,?)", (rid, nums, meth, anch, fb))
                l1n += 1
            libcols = {r[1] for r in s2.execute("PRAGMA table_info(lib)")}
            if "key_points" in libcols:
                for rid, kp in s2.execute(
                        "SELECT id,COALESCE(key_points,'') FROM lib WHERE key_points LIKE '【已精读%'"):
                    c.execute("UPDATE docs SET flags=COALESCE(flags,'')||? WHERE id=?",
                              ("【已精读·沿用】", rid))
            if "strength" in cols:
                for rid, st, li, ut, fb in s2.execute(
                        "SELECT lib_id,COALESCE(strength,''),COALESCE(limits,''),"
                        "COALESCE(utility,''),COALESCE(filled_by,'') FROM read_struct "
                        "WHERE COALESCE(strength,'')<>''"):
                    c.execute("INSERT OR REPLACE INTO l2(id,strength,limits,utility,at) "
                              "VALUES(?,?,?,?,?)", (rid, st, li, ut, fb or "adopted"))
                    l2n += 1
        s2.close()
    except Exception as e:
        print(f"  提示：源库没有可沿用的 read_struct（{e}）")
    c.commit()
    tot = c.execute("SELECT COUNT(*) FROM docs").fetchone()[0]
    c.close()
    print(f"已沿用 {n} 条文献目录（保留原 id），本库现有 {tot} 条")
    if l1n or l2n:
        print(f"  同时并入 L1 {l1n} 条、L2 {l2n} 条既有字段")


def cmd_l1(a):
    cfg = load_config(a.config)
    c = connect(cfg)
    # 已登记为排除件/冗余件的，不再重抽（否则每次 lit_l1 都会重试同一批坏文件）
    dead = "SELECT id FROM excluded UNION SELECT id FROM duplicates WHERE role='dup'"
    rows = c.execute(
        "SELECT d.id, d.rel FROM docs d LEFT JOIN l1 ON l1.id=d.id "
        f"WHERE l1.id IS NULL AND d.id NOT IN ({dead})"
        + (" LIMIT %d" % a.limit if a.limit else "")
    ).fetchall()
    skipped = c.execute(
        f"SELECT COUNT(*) FROM docs d LEFT JOIN l1 ON l1.id=d.id "
        f"WHERE l1.id IS NULL AND d.id IN ({dead})"
    ).fetchone()[0]
    fitz = ensure_fitz(cfg)
    if fitz is None:
        raise SystemExit("找不到 PyMuPDF：请在 lit.config.json 里配 pylib，或装 pymupdf")
    NUM_RE, METH_RE, _v = vocab_of(cfg)
    ok = bad = 0
    for rid, rel in rows:
        p = os.path.join(cfg["root"], rel.replace("/", os.sep))
        nums, meth, anchor = [], [], ""
        try:
            d = fitz.open(p)
            txt = ""
            for i in range(min(40, d.page_count)):
                t = normalize_cn(d.load_page(i).get_text("text") or "")
                txt += t
                if not anchor and (NUM_RE.search(t) or METH_RE.search(t)):
                    anchor = f"{os.path.basename(p)}#p{i + 1}"
            d.close()
            for m in NUM_RE.finditer(txt):
                s = re.sub(r"\s+", " ", m.group(0)).strip()
                if s not in nums:
                    nums.append(s)
                if len(nums) >= 6:
                    break
            for m in METH_RE.finditer(txt):
                s = re.sub(r"\s+", " ", m.group(0)).strip()
                if s not in meth:
                    meth.append(s)
                if len(meth) >= 6:
                    break
        except Exception:
            bad += 1
        c.execute("INSERT OR REPLACE INTO l1(id,numbers,method,anchor,filled_by) VALUES(?,?,?,?,?)",
                  (rid, "；".join(nums)[:400], "；".join(meth)[:400], anchor,
                   "auto" if (nums or meth) else "skipped:no_quant"))
        ok += 1
    c.commit()
    done = c.execute("SELECT COUNT(*) FROM l1").fetchone()[0]
    c.close()
    tail = f"，跳过已排除/冗余 {skipped} 篇" if skipped else ""
    print(f"L1 处理 {ok} 篇（失败 {bad}），累计 {done} 篇{tail}")


def _doc_excerpt(cfg, rel, limit=900):
    """优先用 OCR 旁挂文本（<root>/_OCR文本/<rel>.txt），否则取 PDF 前 3 页文字层。"""
    txt = ""
    try:
        side = os.path.join(cfg["root"], "_OCR文本",
                            os.path.splitext(rel.replace("/", os.sep))[0] + ".txt")
        if os.path.isfile(side):
            t = open(side, encoding="utf-8", errors="replace").read()
            if t.startswith("#meta:"):
                t = t.split("\n", 1)[-1]
            txt = t
    except Exception:
        txt = ""
    if not txt:
        try:
            fitz = ensure_fitz(cfg)
            if fitz is None:
                return ""
            d = fitz.open(os.path.join(cfg["root"], rel.replace("/", os.sep)))
            for i in range(min(3, d.page_count)):
                txt += d.load_page(i).get_text("text") or ""
            d.close()
        except Exception:
            txt = ""
    txt = re.sub(r"\s+", " ", txt or "")
    # 学位论文首页常是封面与「目录」，目录里也有「摘要」字样。
    # 取所有「摘要/Abstract」候选，按其后 400 字里“汉字多、点线少”打分，选真正正文的那处。
    cands = [m.start() for m in re.finditer(r"(摘\s*要|Abstract|ABSTRACT)", txt)]
    if cands:
        def score(pos):
            seg = txt[pos:pos + 400]
            return len(re.findall(r"[\u4e00-\u9fff]", seg)) - 3 * seg.count("…") - 2 * seg.count("..")
        best = max(cands, key=score)
        if best > 120 and score(best) > 100:
            txt = txt[best:]
        else:
            # 找不到合格「摘要」：跳过封面与目录，从全文约 12% 处起取
            txt = txt[int(len(txt) * 0.12):]
    return txt[:limit]


def cmd_dossier(a):
    cfg = load_config(a.config)
    c = connect(cfg)
    base = ("SELECT d.id,d.title,d.topic,d.rel,l1.numbers,l1.method,l1.anchor "
            "FROM docs d JOIN l1 ON l1.id=d.id LEFT JOIN l2 ON l2.id=d.id ")
    if getattr(a, "ids", ""):
        ids = [int(x) for x in a.ids.replace(" ", "").split(",") if x]
        rows = c.execute(base + "WHERE d.id IN (%s) ORDER BY d.id"
                         % ",".join("?" * len(ids)), ids).fetchall()
    else:
        # --redo：把「证据不足」的也纳入（否则它们永远进不了依据包）
        cond = ("(COALESCE(l2.strength,'')='' OR l2.strength LIKE '%证据不足%')"
                if getattr(a, "redo", False) else "COALESCE(l2.strength,'')=''")
        rows = c.execute(base + "WHERE " + cond +
                         " AND d.id NOT IN (SELECT id FROM excluded)"
                         " AND d.id NOT IN (SELECT id FROM duplicates WHERE role='dup')"
                         " ORDER BY d.id LIMIT ?", (a.n,)).fetchall()
    c.close()
    if not rows:
        print("没有待做 L2 的条目"); return
    out_dir = reports_dir(cfg)
    p = os.path.join(out_dir, f"dossier_{time.strftime('%Y%m%d_%H%M%S')}.md")
    L = [f"# L2 依据包（{len(rows)} 篇）", "",
         "> 只依据本包文字判断；缺证据写「证据不足」，禁止编造数值。", ""]
    need = int(getattr(a, "with_text", 0) or 0)
    for i, (rid, title, topic, rel, nums, meth, anchor) in enumerate(rows, 1):
        L += [f"## {i}. id={rid}", f"- 标题：{title or '（无）'}",
              f"- 主题：{topic or '（未标）'}",
              f"- 锚点：{anchor or '（无）'}",
              f"- 机器提取数值：{nums or '（无）'}",
              f"- 机器提取方法：{meth or '（无）'}"]
        if need:
            L += [f"- 正文摘录：{_doc_excerpt(cfg, rel, need) or '（取不到正文）'}"]
        L += [""]
    open(p, "w", encoding="utf-8").write("\n".join(L))
    print(json.dumps({"dossier": p, "ids": [r[0] for r in rows]}, ensure_ascii=False))


def cmd_commit_l2(a):
    cfg = load_config(a.config)
    c = connect(cfg)
    items = json.load(open(a.json, encoding="utf-8"))
    ok = skip = 0
    for it in items:
        rid = it.get("id")
        if not rid or not c.execute("SELECT 1 FROM docs WHERE id=?", (rid,)).fetchone():
            skip += 1; continue
        vals = [str(it.get(k) or "").strip() for k in ("strength", "limits", "utility")]
        if not any(vals):
            skip += 1; continue
        c.execute("INSERT OR REPLACE INTO l2(id,strength,limits,utility,at) VALUES(?,?,?,?,?)",
                  (rid, *vals, time.strftime("%Y-%m-%d %H:%M")))
        ok += 1
    if ok:
        record_cost(c, cfg, "l2", ok)
    c.commit()
    n = c.execute("SELECT COUNT(*) FROM l2 WHERE COALESCE(strength,'')<>''").fetchone()[0]
    c.close()
    print(f"L2 写入 {ok} 条（跳过 {skip}），累计 {n} 条")



# ---------------------------------------------------------------- 成本估算

def cost_cfg(cfg):
    c = dict(DEFAULT_COST)
    c.update({k: v for k, v in (cfg.get("cost") or {}).items() if v is not None})
    return c


def price_of(in_tok, out_tok, c):
    """按单价折算人民币（输入按命中比例打折）"""
    pin = c["price_in_cny_per_m"] * (1 - c["cache_hit_ratio"] * 0.5)
    return (in_tok / 1e6) * pin + (out_tok / 1e6) * c["price_out_cny_per_m"]


def estimate(cfg, l3=0, l2=0, agents=None):
    c = cost_cfg(cfg)
    agents = agents if agents is not None else (l3 + l2)
    i = l3 * c["l3_in"] + l2 * c["l2_in"] + agents * c["agent_overhead_in"]
    o = l3 * c["l3_out"] + l2 * c["l2_out"] + agents * c["agent_overhead_out"]
    scale = float(c.get("scale") or 1.0)
    return int(i), int(o), round(price_of(i, o, c) * scale, 3)


def record_cost(conn, cfg, layer, n=1):
    c = cost_cfg(cfg)
    if layer == "l3":
        i, o, y = estimate(cfg, l3=n)
    else:
        i, o, y = estimate(cfg, l2=n)
    conn.execute("INSERT INTO cost(id,layer,est_in,est_out,est_cny,at) VALUES(?,?,?,?,?,?)",
                 (0, layer, i, o, y, time.strftime("%Y-%m-%d %H:%M")))
    return y




def cmd_vocab(a):
    """L1 词表：show 查看 / set 设定 / try 试抽预览 / reset 恢复默认"""
    cfg = load_config(a.config)
    cp = os.path.abspath(a.config or DEFAULT_CONFIG)
    if a.op == "show" or a.op is None:
        _n, _m, v = vocab_of(cfg)
        print("L1 词表（可用 vocab set 修改，改后务必 vocab try 验证）")
        for k in ("num_words", "num_units", "meth_words", "meth_units"):
            print(f"  {k:<11} " + "、".join(v[k]))
        src = "配置" if (cfg.get("l1") or {}) else "内置默认"
        print(f"  来源         {src}")
        return
    if a.op == "reset":
        cfg.pop("l1", None)
        json.dump(cfg, open(cp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print("已恢复默认词表")
        return
    if a.op == "set":
        l1 = dict(cfg.get("l1") or {})
        for key, val in (("num_words", a.num_words), ("num_units", a.num_units),
                         ("meth_words", a.meth_words), ("meth_units", a.meth_units)):
            if val:
                l1[key] = [x.strip() for x in re.split(r"[,，|]", val) if x.strip()]
        cfg["l1"] = l1
        json.dump(cfg, open(cp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        _n, _m, v = vocab_of(cfg)
        print("词表已保存：")
        for k in ("num_words", "num_units", "meth_words", "meth_units"):
            print(f"  {k:<11} " + "、".join(v[k]))
        print("下一步：python lit.py vocab try --limit 5 看试抽结果是否合理")
        return
    if a.op == "try":
        fitz = ensure_fitz(cfg)
        if fitz is None:
            raise SystemExit("找不到 PyMuPDF：先配 pylib")
        NUM_RE, METH_RE, _v = vocab_of(cfg)
        c = connect(cfg)
        rows = c.execute("SELECT id,rel,title FROM docs WHERE chars>=300 ORDER BY RANDOM() LIMIT ?",
                         (a.limit,)).fetchall()
        c.close()
        if not rows:
            print("库里没有可试抽的文献（先 index）")
            return
        hit = miss = 0
        for rid, rel, title in rows:
            p = os.path.join(cfg["root"], rel.replace("/", os.sep))
            try:
                d = fitz.open(p)
                txt = "".join(normalize_cn(d.load_page(i).get_text("text") or "")
                               for i in range(min(20, d.page_count)))
                d.close()
            except Exception:
                print(f"  id={rid} 打不开"); miss += 1; continue
            nums = [m.group(0).strip() for m in NUM_RE.finditer(txt)][:3]
            meths = [m.group(0).strip() for m in METH_RE.finditer(txt)][:2]
            if nums or meths:
                hit += 1
            else:
                miss += 1
            print(f"  id={rid} 「{(title or '')[:30]}」")
            print(f"     数值：{'；'.join(nums) if nums else '（无）'}")
            print(f"     方法：{'；'.join(meths) if meths else '（无）'}")
        print(f"\n试抽 {len(rows)} 篇：有命中 {hit}，无命中 {miss}")
        if hit == 0:
            print("  ⚠ 全部无命中——词表与这批文献的表述不匹配，按指南换词后重试")
        elif hit < len(rows) * 0.5:
            print("  ⚠ 命中率偏低（<50%），建议扩充指标词或单位")
        else:
            print("  命中率可以，可执行 lit_l1 批量抽取")
        return

def cmd_config(a):
    """查看/修改配置（移植到新机器时最常用）"""
    cfg = load_config(a.config)
    if a.set:
        for kv in a.set:
            k, _, v = kv.partition("=")
            k, v = k.strip(), v.strip()
            if not k:
                continue
            if v.lower() in ("true", "false"):
                cfg[k] = v.lower() == "true"
            elif __import__("re").fullmatch(r"-?\d+", v):
                cfg[k] = int(v)
            elif __import__("re").fullmatch(r"-?\d*\.\d+", v):
                cfg[k] = float(v)
            else:
                cfg[k] = v
        js = json.dumps(cfg, ensure_ascii=False, indent=1)
        open(os.path.abspath(a.config or DEFAULT_CONFIG), "w", encoding="utf-8").write(js)
        print("已更新配置")
    keys = ["root", "db", "pylib", "reportsDir", "gate", "topics"]
    print("配置（" + os.path.abspath(a.config or DEFAULT_CONFIG) + "）")
    for k in keys:
        v = cfg.get(k)
        if k == "topics":
            v = ", ".join(f"{t.get('code')}={t.get('name')}" for t in (v or [])) or "（未设）"
        print(f"  {k:<12} {v}")
    miss = []
    for k in ("root", "db"):
        if not cfg.get(k):
            miss.append(k)
    if cfg.get("root") and not os.path.isdir(cfg["root"]):
        miss.append("root 目录不存在")
    if cfg.get("pylib") and not os.path.isdir(cfg["pylib"]):
        miss.append("pylib 目录不存在")
    if miss:
        print("  待修：" + "、".join(miss))

def cmd_cost(a):
    cfg = load_config(a.config)
    c = connect(cfg)
    if a.plan:
        l3 = l2 = 0
        for part in a.plan.split(","):
            k, _, v = part.partition(":")
            k, v = k.strip().lower(), int(float(v or 0))
            if k == "l3": l3 += v
            elif k == "l2": l2 += v
        rounds = max(int(a.rounds or 1), 1)
        i, o, y = estimate(cfg, l3=l3 * rounds, l2=l2 * rounds)
        print(f"计划 {rounds} 轮：L3 {l3*rounds} 篇、L2 {l2*rounds} 篇")
        print(f"  预计输入 {i:,} tokens｜输出 {o:,} tokens")
        print(f"  预计费用 ￥{y:.2f}（单价：输入 {cost_cfg(cfg)['price_in_cny_per_m']} 元/M、"
              f"输出 {cost_cfg(cfg)['price_out_cny_per_m']} 元/M）")
        print("  ⚠ 这是量级估计：PDF 页数、返工次数、主会话上下文都会显著影响实际值")
    if getattr(a, "actual", None):
        import datetime as _dt
        t0 = a.time_from or "2026-01-01 00:00"; t1 = a.time_to or "2099-01-01 00:00"
        rep = reports_dir(cfg)
        n_l3 = 0
        for f in os.listdir(os.path.join(rep, "formatted")) if os.path.isdir(os.path.join(rep, "formatted")) else []:
            if not f.startswith("DIGEST_"):
                continue
            ts = time.strftime("%Y-%m-%d %H:%M", time.localtime(os.path.getmtime(os.path.join(rep, "formatted", f))))
            if t0 <= ts <= t1:
                n_l3 += 1
        n_l2 = c.execute("SELECT COUNT(*) FROM l2 WHERE COALESCE(at,'') BETWEEN ? AND ?", (t0, t1)).fetchone()[0]
        if getattr(a, "l3", None) is not None:
            n_l3 = int(a.l3)
        if getattr(a, "l2", None) is not None:
            n_l2 = int(a.l2)
        i, o, est = estimate(cfg, l3=n_l3, l2=n_l2)
        if est > 0:
            scale = round(float(a.actual) / est, 3)
            cp = os.path.abspath(a.config or DEFAULT_CONFIG)
            cc = json.load(open(cp, encoding="utf-8"))
            cc.setdefault("cost", {})["scale"] = scale
            json.dump(cc, open(cp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
            print(f"校准：窗口内 L3 {n_l3} 篇、L2 {n_l2} 篇，原估计 ￥{est:.2f}，实际 ￥{a.actual}")
            print(f"  校准系数 scale = {scale}（今后所有预估按此缩放）")
        else:
            print("窗口内没有可计的工作量，无法校准")
    if a.calibrate:
        # 用已有产物反推系数：按当前系数分摊到历史记录
        rows = c.execute("SELECT layer,COUNT(*),SUM(est_cny) FROM cost GROUP BY layer").fetchall()
        if not rows:
            print("尚无成本记录，先跑 commit_l2/commit_l3 或 --plan 估算")
        else:
            tot = 0.0
            for layer, n, y in rows:
                print(f"  {layer}：{n} 条，估计 ￥{y:.2f}")
                tot += y or 0
            print(f"  累计估计 ￥{tot:.2f}")
    if not a.plan and not a.calibrate:
        rows = c.execute("SELECT layer,COUNT(*),SUM(est_in),SUM(est_out),SUM(est_cny) "
                         "FROM cost GROUP BY layer").fetchall()
        if not rows:
            print("尚无成本记录（跑 commit-l2/commit-l3 后自动记账），可用 --plan 预估")
        for layer, n, i, o, y in rows:
            print(f"  {layer}：{n} 条｜输入 {i:,}｜输出 {o:,}｜估计 ￥{y:.2f}")
    c.close()


# ---------------------------------------------------------------- 门禁策略

# 单价与单位工作量系数（可被 cfg[cost] 覆盖）
DEFAULT_COST = {
    "price_in_cny_per_m": 2.0,      # 输入（缓存未命中）
    "price_out_cny_per_m": 8.0,     # 输出
    "cache_hit_ratio": 0.4,         # 估计有多少输入命中缓存（半价）
    "l3_in": 150_000, "l3_out": 12_000,    # 单篇精读：读 PDF + 写 1.5k 字 + 门禁
    "l2_in": 18_000, "l2_out": 1_200,      # 单篇 L2（14 篇一包的摊分）
    "agent_overhead_in": 6_000, "agent_overhead_out": 600,  # 每个子代理会话固定开销
}

PRESETS = {
    "none": "只记录产物，不做质量判定",
    "structural": "跑结构化笔记门禁脚本，未通过必须 0（可设允许警告数）",
    "script": "调用户自己的检查脚本，约定输出含「未通过 n」或退出码 0",
    "checklist": "无脚本时按勾选要素逐条检查（批次表/篇目清单/证据等级/核查节）",
}


def gate_path(cfg):
    return os.path.join(os.path.dirname(cfg["db"]), "lit.gate.json")


def cmd_gate_presets(a):
    cfg = load_config(a.config)
    cur = {}
    p = gate_path(cfg)
    if os.path.isfile(p):
        cur = json.load(open(p, encoding="utf-8"))
    scripts = []
    # 1) 随插件打包的门禁（优先）
    bundled = os.path.join(HERE, "..", "resources", "gate", "check_digest.py")
    if os.path.isfile(bundled):
        scripts.append(os.path.abspath(bundled))
    # 2) 项目自带 / 当前目录下的检查脚本
    for d in (os.path.dirname(cfg["db"]), os.getcwd()):
        for f in ("check_digest.py", "check_l3.py"):
            q = os.path.abspath(os.path.join(d, f))
            if os.path.isfile(q) and q not in scripts:
                scripts.append(q)
    print(json.dumps({"presets": PRESETS, "current": cur, "scripts": scripts},
                     ensure_ascii=False, indent=1))


def cmd_gate_set(a):
    cfg = load_config(a.config)
    p = gate_path(cfg)
    old = json.load(open(p, encoding="utf-8")) if os.path.isfile(p) else {}
    pol = dict(old)
    pol.setdefault("l3", {})
    if a.preset:
        if a.preset not in PRESETS:
            raise SystemExit(f"未知预设：{a.preset}")
        pol["l3"]["preset"] = a.preset
    if a.script:
        pol["l3"]["script"] = a.script
    if a.on_fail:
        pol["onFail"] = a.on_fail
    if a.allow_warn is not None:
        pol["l3"]["allowWarn"] = a.allow_warn
    pol["version"] = int(old.get("version", 0)) + 1
    pol["chosen_at"] = time.strftime("%Y-%m-%d %H:%M")
    json.dump(pol, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    with open(os.path.join(os.path.dirname(p), "lit.gate.audit.jsonl"), "a",
              encoding="utf-8") as f:
        f.write(json.dumps(dict(old=old, new=pol, at=pol["chosen_at"]),
                           ensure_ascii=False) + "\n")
    print(f"门禁策略已保存 v{pol['version']}：{json.dumps(pol, ensure_ascii=False)}")


def run_gate(cfg, docx_path):
    """按已选策略验收，返回 (通过?, 说明)"""
    p = gate_path(cfg)
    if not os.path.isfile(p):
        return True, "未设置门禁（按 none 处理）"
    pol = json.load(open(p, encoding="utf-8"))
    l3 = pol.get("l3", {})
    preset = l3.get("preset", "none")
    if preset == "none":
        return True, "none：不判定"
    import subprocess
    script = l3.get("script") or ""
    if not script:
        return False, "策略要求脚本验收，但未配置 script"
    if not os.path.isfile(script):
        return False, f"门禁脚本不存在：{script}"
    env = dict(os.environ)
    env["LIT_KB_DB"] = cfg["db"]          # 门禁脚本按此路径回库核对篇目清单
    env["PYTHONIOENCODING"] = "utf-8"     # 否则中文输出被 GBK 截断，无法解析「未通过 n」
    env["PYTHONUTF8"] = "1"
    try:
        r = subprocess.run([sys.executable, script, docx_path], capture_output=True,
                           text=True, encoding="utf-8", errors="replace", timeout=300,
                           env=env)
    except Exception as e:
        return False, f"门禁执行失败：{e}"
    out = (r.stdout or "") + (r.stderr or "")
    m = re.search(r"(?:未通过|FAIL)\s*[:：]?\s*(\d+)", out)
    if m:
        fails = int(m.group(1))
    else:
        # 中文被截断时退化为「退出码 0 视为通过、否则不通过」
        fails = 0 if r.returncode == 0 else 1
    allow = int(l3.get("allowWarn", 0) or 0)
    ok = (r.returncode == 0) and (fails == 0 or (fails > 0 and allow >= fails))
    return ok, f"{preset}: 未通过 {fails}（允许 {allow}）"


def digest_level_of(ddir, rid):
    """从 DIGEST_<id>.md 读取证据等级 A/B/C；读不到返回空串。"""
    p = os.path.join(ddir, f"DIGEST_{rid}.md")
    if not os.path.isfile(p):
        return ""
    try:
        raw = open(p, "rb").read()
        try:
            s = raw.decode("utf-8")
        except UnicodeDecodeError:
            try:
                s = raw.decode("gb18030")
            except Exception:
                s = raw.decode("utf-8", "replace")
    except Exception:
        return ""
    m = re.search(r"^level\s*[:：]\s*\**([ABC])\b", s, re.M)
    if not m:
        m = re.search(r"证据等级\s*\**\s*[:：]?\s*\**\s*([ABC])", s)
    if not m:
        m = re.search(r"判\s*([ABC])\s*级", s)
    return m.group(1) if m else ""


def _boundary_text(ddir, rid):
    """读 DIGEST_<id>.md 的 四、对本组的判断 节和 front-matter。"""
    p = os.path.join(ddir, f"DIGEST_{rid}.md")
    if not os.path.isfile(p):
        return "", "", "", ""
    raw = open(p, "rb").read()
    try:
        s = raw.decode("utf-8")
    except UnicodeDecodeError:
        try:
            s = raw.decode("gb18030")
        except Exception:
            s = raw.decode("utf-8", "replace")
    tm = re.search(r"^title:\s*(.+)", s, re.M)
    cm = re.search(r"^caveats:\s*(.+)", s, re.M)
    title = tm.group(1).strip() if tm else ""
    caveat = cm.group(1).strip() if cm else ""
    m = re.search(r"^##\s*四、[^\n]*对本组[^\n]*\n(.*?)(?=^##\s*五、|\Z)", s, re.S | re.M)
    judge = m.group(1).strip() if m else ""
    return title, caveat, judge, s


def digest_boundary_of(ddir, rid):
    """返回 (evidence_type, usable_for, not_for, citation_boundary)。

    usable_for/not_for 是从 DIGEST 第四节的『可用/不可用』句自动摘录；
    citation_boundary 保留整个第四节原文，便于复核。"""
    title, caveat, judge, full = _boundary_text(ddir, rid)
    if not judge:
        return "未标注", "", caveat[:300], ""
    t = (title or "") + " " + (caveat or "") + " " + full[:1500]
    if re.search(r"学位论文|硕士论文|博士论文", t):
        etype = "学位论文"
    elif re.search(r"专利|申请号|授权公告", t):
        etype = "专利"
    elif re.search(r"GB\s*/?\s*T?\s*\d|国家标准|行业标准|标准号", t):
        etype = "方法/标准"
    elif re.search(r"综述|review|Advances|进展|perspective|primer|观点|评论|commentary|"
                   r"meta-analysis|meta 分析|定量综合|milestones", title or "", re.I):
        etype = "综述/观点"
    elif re.search(r"纯计算|无任何实测|没有实测|in silico|只做.{0,6}对接",
                   (caveat or "") + " " + judge[:1200], re.I):
        etype = "计算研究"
    else:
        etype = "原始研究"

    POS = re.compile(r"可用|可借|可照做|可采用|可作为|可用于|最该|值得|能借|可直接|"
                     r"可引|适合|定位成|定位为|应取")
    NEG = re.compile(r"不可用|不能|不可作为|不作为|不要|勿|慎|不宜|不得|只可|仅可|"
                     r"不能引|不能作为|不能定位|不是.{0,6}证据|风险|局限|避免")
    clean = re.sub(r"\*\*|★+", "", judge)
    clean = re.sub(r"[ \t]+", " ", clean)
    pos, neg = [], []
    for sent in re.split(r"(?<=[。；;！？!?])|\n", clean):
        sent = sent.strip()
        if not sent:
            continue
        sp, sn = POS.search(sent), NEG.search(sent)
        if sp and sn:
            for part in re.split(r"[，,]", sent):
                part = part.strip()
                if not part:
                    continue
                if NEG.search(part) and not POS.search(part):
                    neg.append(part)
                elif POS.search(part) and not NEG.search(part):
                    pos.append(part)
        elif sp:
            pos.append(sent)
        elif sn:
            neg.append(sent)
    usable = "；".join(pos[:2])[:500] or clean[:300]
    not_for = "；".join(neg[:2])[:500] or caveat[:300]
    return etype, usable, not_for, judge[:12000]


def ensure_boundary_columns(conn):
    """旧库缺列时补上，保证 commit-l3 写引用边界不报错。"""
    cols = {r[1] for r in conn.execute("PRAGMA table_info(l3)")}
    for name in ("evidence_type", "usable_for", "not_for",
                 "citation_boundary", "boundary_at", "boundary_method"):
        if name not in cols:
            conn.execute(f"ALTER TABLE l3 ADD COLUMN {name} TEXT")


def ensure_claims_columns(conn):
    """claims 旧表只有 id/at；补上结构化 claim 字段。"""
    cols = {r[1] for r in conn.execute("PRAGMA table_info(claims)")}
    for name in ("claim", "evidence_type", "evidence_level",
                 "usable_for", "not_for", "source"):
        if name not in cols:
            conn.execute(f"ALTER TABLE claims ADD COLUMN {name} TEXT")


def cmd_commit_l3(a):
    cfg = load_config(a.config)
    c = connect(cfg)
    ensure_boundary_columns(c)
    pol_p = gate_path(cfg)
    on_fail = "block"
    if os.path.isfile(pol_p):
        on_fail = json.load(open(pol_p, encoding="utf-8")).get("onFail", "block")
    if getattr(a, "scan", False):
        ids = [r[0] for r in c.execute(
            "SELECT id FROM docs WHERE COALESCE(flags,'') LIKE '%已精读%' "
            "AND id NOT IN (SELECT id FROM l3) ORDER BY id")]
        if not ids:
            print("没有待补登记的条目"); c.close(); return
        print(f"待补登记 {len(ids)} 篇（逐篇跑门禁，可能需要几分钟）")
    else:
        ids = list(a.ids)
    done, blocked = [], []
    for rid in ids:
        ddir = reports_dir(cfg)
        docx = os.path.join(ddir, "formatted", f"DIGEST_{rid}.docx")
        if not os.path.isfile(docx):
            if getattr(a, "allow_no_artifact", False):
                why = "历史标注（无可核产物，未跑门禁）"
                c.execute("INSERT OR REPLACE INTO l3(id,digest,level,gate,at) VALUES(?,?,?,?,?)",
                          (rid, "", "", why, time.strftime("%Y-%m-%d %H:%M")))
                c.execute("INSERT INTO ledger(id,level,gate,at) VALUES(?,?,?,?)",
                          (rid, "", why, time.strftime("%Y-%m-%d %H:%M")))
                done.append(rid)
                continue
            blocked.append((rid, "缺 docx")); continue
        ok, why = run_gate(cfg, docx)
        if not ok and on_fail == "block":
            blocked.append((rid, why)); continue
        mark = "【已精读·%s】" % time.strftime("%Y%m%d")
        lvl = digest_level_of(ddir, rid)
        now = time.strftime("%Y-%m-%d %H:%M")
        prev = c.execute("SELECT boundary_method,evidence_type,usable_for,not_for,"
                         "citation_boundary,boundary_at FROM l3 WHERE id=?", (rid,)).fetchone()
        if prev and prev[0] == "manual":
            bmethod = "manual"
            etype, usable, not_for, boundary, bat = (prev[1], prev[2], prev[3],
                                                     prev[4], prev[5] or now)
        else:
            bmethod = "auto"
            etype, usable, not_for, boundary = digest_boundary_of(ddir, rid)
            bat = now
        c.execute("INSERT OR REPLACE INTO l3(id,digest,level,gate,at,"
                  "evidence_type,usable_for,not_for,citation_boundary,boundary_at,"
                  "boundary_method) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                  (rid, docx, lvl, why, now, etype, usable, not_for, boundary,
                   bat, bmethod))
        c.execute("INSERT INTO ledger(id,level,gate,at) VALUES(?,?,?,?)",
                  (rid, lvl, why, now))
        c.execute("UPDATE docs SET flags=COALESCE(flags,'')||? WHERE id=?", (mark, rid))
        done.append(rid)
    if done:
        record_cost(c, cfg, "l3", len(done))
    c.commit()
    c.close()
    print(f"L3 入库 {len(done)} 篇：{done}")
    if blocked:
        print(f"未通过 {len(blocked)} 篇（onFail={on_fail}）：")
        for rid, why in blocked:
            print(f"  id={rid}  {why}")




def _docx_text(path, limit=4000):
    try:
        from docx import Document
        d = Document(path)
        t = [p.text.strip() for p in d.paragraphs if p.text.strip()]
        return "\n".join(t)[:limit]
    except Exception:
        return ""


def _grams(t, n=2):
    t = re.sub(r"[\s\W_]+", "", t or "")
    return {t[i:i + n] for i in range(max(len(t) - n + 1, 0))}


def _score(title, fname, text):
    """文件名/正文与库内标题的相似度（0-1）"""
    g1 = _grams(title)
    if not g1:
        return 0.0
    best = 0.0
    for cand in (fname, text):
        g2 = _grams(cand)
        if not g2:
            continue
        inter = len(g1 & g2)
        # 以标题为基准的覆盖率，避免长文本稀释
        best = max(best, inter / len(g1))
    return round(best, 3)


def cmd_match_legacy(a):
    """把旧命名产物按标题匹配回 id（默认只出候选表，--apply 才改名并验门禁）"""
    cfg = load_config(a.config)
    c = connect(cfg)
    legacy = {r[0] for r in c.execute("SELECT id FROM l3_legacy")}
    if not legacy:
        print("l3_legacy 为空，无需匹配"); c.close(); return
    titles = {r[0]: (r[1] or "") for r in c.execute(f"SELECT id,title FROM docs WHERE id IN ({','.join('?'*len(legacy))})", list(legacy))}
    rep = reports_dir(cfg)
    fmt = os.path.join(rep, "formatted")
    files = [f for f in glob.glob(os.path.join(fmt, "DIGEST_*.docx"))] if os.path.isdir(fmt) else []
    used = {r[0] for r in c.execute("SELECT id FROM l3")} | set(c.execute("SELECT id FROM l3_legacy").fetchall() and [])
    # 只用“文件名不带已有 id”的旧件
    idfiles = {rid for rid in used if os.path.isfile(os.path.join(fmt, f"DIGEST_{rid}.docx"))}
    cand_files = [f for f in files if os.path.basename(f) not in
                  {f"DIGEST_{i}.docx" for i in range(1, 20000)}]
    cand_files = [f for f in files if not re.fullmatch(r"DIGEST_\d+\.docx", os.path.basename(f))]
    pairs = []
    for f in cand_files:
        base = os.path.basename(f)
        fname = re.sub(r"^DIGEST_|\.docx$", "", base)
        text = _docx_text(f, 3000)
        for rid in legacy:
            sc = _score(titles.get(rid, ""), fname, text)
            if sc >= a.min_score:
                pairs.append((sc, rid, base))
    pairs.sort(reverse=True)
    # 贪心一对一
    picked, seen_ids, seen_files = [], set(), set()
    for sc, rid, base in pairs:
        if rid in seen_ids or base in seen_files:
            continue
        seen_ids.add(rid); seen_files.add(base); picked.append((sc, rid, base))
    print(f"候选 {len(picked)} 对（阈值 {a.min_score}；旧件 {len(cand_files)} 个 / 待找回 {len(legacy)} 条）")
    for sc, rid, base in picked[:a.limit]:
        print(f"  {sc:.3f}  id={rid:<5} ← {base[:58]}")
        print(f"         库里标题：{titles.get(rid,'')[:50]}")
    if not a.apply:
        print("\\n（未写入。确认无误后加 --apply 改名并跑门禁登记）")
        c.close(); return
    ok = blocked = 0
    for sc, rid, base in picked:
        src = os.path.join(fmt, base)
        dst = os.path.join(fmt, f"DIGEST_{rid}.docx")
        try:
            if not os.path.isfile(dst):
                __import__("shutil").copyfile(src, dst)
        except Exception as e:
            blocked += 1; print(f"  id={rid} 复制失败：{e}"); continue
        good, why = run_gate(cfg, dst)
        if not good:
            blocked += 1; print(f"  id={rid} 门禁未过：{why}"); continue
        c.execute("INSERT OR REPLACE INTO l3(id,digest,level,gate,at) VALUES(?,?,?,?,?)",
                  (rid, dst, "", why, time.strftime("%Y-%m-%d %H:%M")))
        c.execute("INSERT INTO ledger(id,level,gate,at) VALUES(?,?,?,?)",
                  (rid, "", why, time.strftime("%Y-%m-%d %H:%M")))
        c.execute("DELETE FROM l3_legacy WHERE id=?", (rid,))
        c.execute("UPDATE docs SET flags=REPLACE(COALESCE(flags,''),'【历史笔记·未验门禁】','【已精读·%s】') WHERE id=?" % time.strftime("%Y%m%d"), (rid,))
        ok += 1
    c.commit()
    rest = c.execute("SELECT COUNT(*) FROM l3_legacy").fetchone()[0]
    c.close()
    print(f"\\n已找回并登记 {ok} 条；门禁未过 {blocked} 条；l3_legacy 余 {rest} 条")

def cmd_l3_prune(a):
    """把不满足新标准的“历史标注”从 l3 移出到 l3_legacy，只保留可核验的"""
    cfg = load_config(a.config)
    c = connect(cfg)
    rows = c.execute("SELECT id,COALESCE(digest,''),COALESCE(gate,'') FROM l3 "
                     "WHERE gate LIKE '历史标注%'").fetchall()
    if not rows:
        print("没有需要移出的历史标注"); c.close(); return
    for rid, dg, gt in rows:
        c.execute("INSERT OR REPLACE INTO l3_legacy(id,digest,gate,moved_at) VALUES(?,?,?,?)",
                  (rid, dg, gt, time.strftime("%Y-%m-%d %H:%M")))
        c.execute("DELETE FROM l3 WHERE id=?", (rid,))
        c.execute("DELETE FROM ledger WHERE id=? AND COALESCE(gate,'')=?", (rid, gt))
        c.execute("UPDATE docs SET flags=REPLACE(COALESCE(flags,''),'【已精读·沿用】',"
                  "'【历史笔记·未验门禁】') WHERE id=?", (rid,))
    c.commit()
    keep = c.execute("SELECT COUNT(*) FROM l3").fetchone()[0]
    park = c.execute("SELECT COUNT(*) FROM l3_legacy").fetchone()[0]
    c.close()
    print(f"已移出 {len(rows)} 条历史标注 → l3_legacy（可随时查回）")
    print(f"l3 保留 {keep} 条（均为门禁通过）；l3_legacy {park} 条")

def _ref_meta(cfg, rel):
    """从 OCR 旁挂文本或 PDF 首页推测 作者/刊名/文献类型；取不到就如实留空。"""
    head = _doc_excerpt(cfg, rel, 900) or ""
    if not head:
        return {"authors": "", "venue": "", "kind": "", "src": "取不到首页"}
    front = head.split("摘 要")[0].split("摘要")[0].split("Abstract")[0]
    kind = ""
    if re.search(r"学位论文|硕士学位|博士学位|硕士|博士", head[:400]):
        kind = "D"
    elif re.search(r"学报|期刊|Journal|Review|通报|进展|科学", head[:400]):
        kind = "J"
    venue = ""
    m = re.search(r"([\u4e00-\u9fff]{2,14}(?:学报|通报|进展|科学|杂志))", head[:400])
    if m:
        venue = m.group(1)
    else:
        m = re.search(r"(Journal of [A-Za-z ,&\-]{3,40}|[A-Z][A-Za-z ]{3,30} (?:Journal|Reviews|Letters))", head[:400])
        if m:
            venue = m.group(1).strip()
    authors = ""
    cand = re.sub(r"^(?:19|20)\d{2}\s*", "", front.strip())
    m = re.match(r"([\u4e00-\u9fff]{2,4}(?:[、,，]\s*[\u4e00-\u9fff]{2,4}){0,5})", cand)
    if m:
        authors = m.group(1).replace("，", "、").replace(",", "、")
    else:
        m = re.match(r"([A-Z][A-Za-z\.\-]+(?:\s+[A-Z][A-Za-z\.\-]+)?(?:,\s*[A-Z][A-Za-z\.\-]+(?:\s+[A-Z][A-Za-z\.\-]+)?){0,4})", front)
        if m:
            authors = m.group(1)
    src = "首页推测" if (authors or venue) else "首页无可用作者信息"
    # 单个英文单词多半是刊名或页眉，不是人名
    if authors and re.fullmatch(r"[A-Za-z]{6,}", authors.strip()):
        authors = ""
        src = "首页无可用作者信息"
    if not authors:
        # 文件名兜底：…/2022 题名 作者姓名.pdf 或 …_作者.pdf
        base = os.path.splitext(os.path.basename(rel.replace("/", os.sep)))[0]
        m = re.search(r"[ _]([\u4e00-\u9fff]{2,4})(?:\s*\(\d\))?$", base)
        if m:
            authors = m.group(1)
            src = "文件名推测"
    return {"authors": authors, "venue": venue, "kind": kind, "src": src}

def _ref_line(r, fmt, meta):
    au = meta["authors"] or "（作者待补）"
    ve = meta["venue"] or "（刊名待补）"
    kind = {"D": "[D]", "J": "[J]"}.get(meta["kind"], "[Z]")
    if fmt == "apa":
        return f"{au} ({r['year'] or 'n.d.'}). {r['title']}. {ve}. https://doi.org/{r['doi']}"
    # 默认 GB/T 7714 近似式
    tail = f". DOI: {r['doi']}" if r["doi"] else ". DOI: 无"
    return f"{au}. {r['title']}{kind}. {ve}, {r['year'] or '年不详'}{tail}"


def cmd_cite(a):
    """L2/L3 级快速定位：关键词 → 条目 + 三栏判词 + L3 边界 + DOI + 锚点 + 参考文献行。"""
    cfg = load_config(a.config)
    c = connect(cfg)
    ensure_boundary_columns(c)
    terms = [t for t in re.split(r"\s+", (a.q or "").strip()) if t]
    if not terms:
        print("请用 --q 给出关键词"); return
    dead = "select id from excluded union select id from duplicates where role='dup'"
    # 每个检索词在 7 个字段里任一命中即可；词与词之间是 AND，必须给单词语句加括号
    cond = ("(d.title like ? or l2.strength like ? or l2.utility like ? "
            "or l2.limits like ? or l1.numbers like ? or l3.usable_for like ? "
            "or l3.not_for like ?)")
    where = " and ".join([cond] * len(terms))
    params = []
    for t in terms:
        params += ["%" + t + "%"] * 7
    sql = ("select d.id,d.title,d.year,d.doi,d.pages,d.topic,"
           "coalesce(l2.strength,'') s,coalesce(l2.limits,'') li,coalesce(l2.utility,'') ut,"
           "coalesce(l1.anchor,'') an,coalesce(l1.numbers,'') nu,d.rel,"
           "coalesce(l3.level,'') lv,coalesce(l3.evidence_type,'') et,"
           "coalesce(l3.usable_for,'') uf,coalesce(l3.not_for,'') nf "
           "from docs d left join l2 on l2.id=d.id left join l1 on l1.id=d.id "
           "left join l3 on l3.id=d.id "
           f"where d.id not in ({dead}) and ({where})")
    if a.topic:
        sql += " and d.topic like ?"
        params.append("%" + a.topic + "%")
    if getattr(a, "level", None):
        sql += " and l3.level=?"
        params.append(a.level)
    if getattr(a, "usable_for", None):
        sql += " and l3.usable_for like ?"
        params.append("%" + a.usable_for + "%")
    if getattr(a, "not_for", None):
        sql += " and l3.not_for like ?"
        params.append("%" + a.not_for + "%")
    cur = c.execute(sql, params)
    keys = [d[0] for d in cur.description]
    rows = [dict(zip(keys, r)) for r in cur.fetchall()]
    c.close()

    def score(r):
        s = 3 if r["doi"] else 0
        s += 1 if r["an"] else 0
        s += min(len(r["s"]), 300) / 100.0
        if "证据不足" in r["s"]:
            s -= 5
        if "无关" in r["ut"]:
            s -= 3
        return s

    rows.sort(key=score, reverse=True)
    rows = rows[:a.n]
    if not rows:
        print(f"无命中：{a.q}"); return

    out = [f"命中前 {len(rows)} 条（共检索词 {len(terms)} 个）：", ""]
    bib = []
    for i, r in enumerate(rows, 1):
        meta = _ref_meta(cfg, r["rel"]) if not a.no_meta else {"authors": "", "venue": "", "kind": "", "src": "未取"}
        r["title"] = re.sub(r"[<＜][^>＞]{1,12}[>＞]", "", r["title"] or "")
        out.append(f"{i}) id={r['id']} | {r['title']} ({r['year']}) | {r['pages']}页 | {r['topic']}")
        out.append(f"   DOI: {r['doi'] or '（无）'}")
        out.append(f"   强度: {r['s'][:160]}")
        out.append(f"   局限: {r['li'][:110]}")
        out.append(f"   可用: {r['ut'][:110]}")
        if r.get("lv") or r.get("et"):
            out.append(f"   证据等级: {r['lv'] or '未定'} | 类型: {r['et'] or '—'}")
        if r.get("uf"):
            out.append(f"   边界-可用: {r['uf'][:150]}")
        if r.get("nf"):
            out.append(f"   边界-不可用: {r['nf'][:150]}")
        out.append(f"   锚点: {r['an'] or '（无）'}")
        out.append(f"   引文: {_ref_line(r, a.format, meta)}  [{meta['src']}]")
        out.append("")
        if r["doi"]:
            key = "ref" + str(r["id"])
            bib.append(f"@article{{{key},\n  title = {{{r['title']}}},\n  year = {{{r['year'] or ''}}},\n"
                       f"  doi = {{{r['doi']}}},\n  note = {{lib id={r['id']}}}\n}}")
    print("\n".join(out).rstrip())
    if a.bib:
        open(a.bib, "w", encoding="utf-8").write("\n\n".join(bib) + "\n")
        print(f"\nBibTeX 已写出：{a.bib}（{len(bib)} 条，仅含有 DOI 的条目）")


# ---------------------------------------------------------------- 推荐清单

RECO_STRONG = ("高价值", "可直接", "直接可用", "直接可引", "核心", "权威", "标杆",
               "完整链条", "完整工艺", "全套", "首选", "经典")
RECO_POS = ("可用", "可借", "可作", "参考", "背景", "适用")
RECO_NEG = ("无关", "无直接", "不相关", "关联弱")


def _reco_journal_meta(cfg, explicit=""):
    """可选期刊层级/引用数 JSON（[{id,journal,tier,cited_by}, ...]）。无文件返回 {}。"""
    cands = []
    if explicit:
        cands.append(explicit)
    else:
        jm = cfg.get("journalMeta")
        if jm:
            cands.append(jm if os.path.isabs(jm) else os.path.join(os.path.dirname(HERE), jm))
        cands.append(os.path.join(os.path.dirname(HERE), "kb", "journal_metrics.json"))
        cands.append(os.path.join(os.path.dirname(os.path.abspath(cfg["db"])), "journal_metrics.json"))
    for p in cands:
        if p and os.path.isfile(p):
            try:
                data = json.load(open(p, encoding="utf-8"))
                if isinstance(data, dict):
                    data = data.get("items") or []
                return {int(x["id"]): x for x in data if isinstance(x, dict) and "id" in x}
            except Exception:
                continue
    return {}


def _reco_positive_text(u):
    """去掉含否定词的片段，避免「无直接可用」被当成「直接可用」。"""
    segs = re.split(r"[，。；;]|但", u or "")
    return " ".join(s for s in segs if s and not any(k in s for k in RECO_NEG))


def _reco_level(u):
    u = _reco_positive_text(u)
    if any(k in u for k in RECO_STRONG):
        return "强推"
    if any(k in u for k in RECO_POS):
        return "推荐"
    return "可选"


def _reco_advice(level, u):
    if level == "强推":
        return "优先读。L2 判断其对本组方向直接可用/高价值；建议精读并核对原文引用边界。"
    if level == "推荐":
        return "建议读。可作为方法或背景参考；按当前实验与写作需要取舍。"
    return "可选。相关性或证据强度相对一般，有需要时再读。"


def _clean_title(t):
    t = _html.unescape(t or "")
    t = t.replace("＜", "<").replace("＞", ">")
    t = re.sub(r"<[^>]{0,12}>", "", t)
    return re.sub(r"\s+", " ", t).strip()


def cmd_recommend(a):
    """按 L2 utility + 可选期刊指标，生成高价值待读清单（JSON + 交互式 HTML）。"""
    cfg = load_config(a.config)
    c = connect(cfg)
    topics = [t.strip() for t in re.split(r"[,，\s]+", (a.topics or "").strip()) if t.strip()]
    if not topics:
        topics = [str(t.get("code")) for t in (cfg.get("topics") or []) if t.get("core")]
    if any(t.lower() == "all" for t in topics):
        topics = []

    dead = ("SELECT id FROM excluded UNION SELECT id FROM duplicates WHERE role='dup'")
    where = [
        f"d.id NOT IN ({dead})",
        "TRIM(COALESCE(l2.strength,''))<>''",
    ]
    params = []
    if not a.include_weak:
        where.append("l2.strength NOT LIKE '%证据不足%'")
    if not a.include_l3:
        where.append("d.id NOT IN (SELECT id FROM l3)")
    if not a.include_seen:
        where.append("d.id NOT IN (SELECT id FROM recommend_history "
                     "WHERE status IN ('seen','selected','dismissed'))")
    if not a.include_empty:
        where.append("COALESCE(d.chars,0)>0")
    if topics:
        clauses = []
        for t in topics:
            if re.fullmatch(r"\d+", t):
                clauses.append("d.topic LIKE ?")
                params.append(t + "%")
            else:
                clauses.append("d.topic LIKE ?")
                params.append("%" + t + "%")
        where.append("(" + " OR ".join(clauses) + ")")
    sql = ("SELECT d.id,d.title,d.year,d.doi,d.topic,d.pages,d.chars,"
           "COALESCE(l2.strength,'') s,COALESCE(l2.utility,'') u "
           "FROM docs d JOIN l2 ON l2.id=d.id WHERE " + " AND ".join(where))
    rows = c.execute(sql, params).fetchall()

    jmeta = _reco_journal_meta(cfg, a.journal)
    topic_names = {}
    for t in (cfg.get("topics") or []):
        code = str(t.get("code") or "").strip()
        if code and t.get("name"):
            topic_names[code] = t.get("name")

    ann = {}
    if a.annotations:
        if not os.path.isfile(a.annotations):
            raise SystemExit(f"annotations 文件不存在：{a.annotations}")
        raw = json.load(open(a.annotations, encoding="utf-8"))
        if isinstance(raw, dict):
            raw = [dict(id=k, **(v if isinstance(v, dict) else {})) for k, v in raw.items()]
        ann = {int(x["id"]): x for x in raw if isinstance(x, dict) and x.get("id") is not None}

    def score(rid, u, pages, chars):
        pos_u = _reco_positive_text(u)
        v = 0.0
        if any(k in pos_u for k in RECO_STRONG):
            v += 4
        if any(k in pos_u for k in ("可直接", "直接可用", "直接可引", "直接对标", "直接相关")):
            v += 3
        if any(k in pos_u for k in RECO_POS):
            v += 1
        has_pos_kw = any(k in pos_u for k in (RECO_STRONG + RECO_POS +
                                              ("可直接", "直接可用", "直接可引", "直接对标", "直接相关")))
        if any(k in u for k in RECO_NEG) and not has_pos_kw:
            v -= 3
        m = jmeta.get(rid)
        if m:
            v += {"高": 3, "中上": 2, "中": 1, "低": 0}.get(m.get("tier"), 0)
            if m.get("cited_by") is not None:
                v += min(2.0, float(m.get("cited_by") or 0) / 50.0)
        if chars:
            v += 0.5
        if pages:
            v += 0.5
        return v

    items = []
    for rid, title, year, doi, topic, pages, chars, s, u in rows:
        sc = round(score(rid, u, pages, chars), 2)
        if sc < a.min_score:
            continue
        topic = topic or ""
        code = topic[:2]
        tname = topic_names.get(code, topic)
        m = jmeta.get(rid) or {}
        tier = m.get("tier") or ""
        journal = m.get("journal") or "" if tier in ("高", "中上", "中", "低") else ""
        ov = ann.get(int(rid), {})
        lv = ov.get("level") or _reco_level(u)
        if lv not in ("强推", "推荐", "可选"):
            lv = _reco_level(u)
        value = (ov.get("value") or (u.strip() or s.strip() or "L2 未写可用性"))
        advice = ov.get("advice") or _reco_advice(lv, u)
        items.append({
            "id": int(rid), "title": _clean_title(title), "year": year or "", "doi": doi or "",
            "topic": topic, "topic_name": tname, "journal": journal, "tier": tier,
            "score": sc, "level": lv, "value": value, "advice": advice,
            "tag": ov.get("tag") or "",
        })
    items.sort(key=lambda x: (-x["score"], x["id"]))
    if a.top > 0:
        items = items[:a.top]
    if not a.no_mark:
        now = time.strftime("%Y-%m-%d %H:%M:%S")
        for x in items:
            old = c.execute("SELECT status,first_seen FROM recommend_history WHERE id=?",
                            (x["id"],)).fetchone()
            if old and old[0] in ("selected", "dismissed"):
                continue
            first = old[1] if old and old[1] else now
            c.execute("INSERT INTO recommend_history(id,status,first_seen,last_seen,note) "
                      "VALUES(?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET "
                      "status=excluded.status, last_seen=excluded.last_seen",
                      (x["id"], "seen", first, now, ""))
        c.commit()
    c.close()

    counts = {k: sum(1 for x in items if x["level"] == k) for k in ("强推", "推荐", "可选")}
    title = a.title or "文献推荐清单（L2 价值排序）"
    summary = (f"共 {len(items)} 篇：强推 {counts['强推']} / 推荐 {counts['推荐']} / 可选 {counts['可选']}；"
               f"主题：{'、'.join(topics) if topics else '全部'}；"
               f"已排除排除项、重复冗余、证据不足、已 L3、无正文"
               + ("；含已 L3" if a.include_l3 else "")
               + ("；含证据不足" if a.include_weak else "")
               + ("；含已见/已选/已跳过" if a.include_seen else "；已跳过推荐历史")
               + "。")

    stamp = time.strftime("%Y%m%d_%H%M%S")
    rdir = reports_dir(cfg)
    out_path = os.path.abspath(a.out) if a.out else os.path.join(rdir, f"recommend_{stamp}.json")
    html_path = os.path.abspath(a.html) if a.html else os.path.join(rdir, f"recommend_{stamp}.html")
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    os.makedirs(os.path.dirname(html_path), exist_ok=True)
    payload = {
        "title": title, "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "filters": {"topics": topics, "top": a.top, "min_score": a.min_score,
                    "include_l3": bool(a.include_l3), "include_weak": bool(a.include_weak),
                    "include_seen": bool(a.include_seen), "no_mark": bool(a.no_mark)},
        "counts": counts, "count": len(items), "items": items,
    }
    json.dump(payload, open(out_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    template = os.path.join(os.path.dirname(HERE), "resources", "recommend_template.html")
    if os.path.isfile(template):
        tpl = open(template, encoding="utf-8").read()
        data_js = json.dumps(items, ensure_ascii=False, indent=1).replace("</", "<\\/")
        page = (tpl.replace("%%TITLE%%", _html.escape(title))
                   .replace("%%SUMMARY%%", _html.escape(summary))
                   .replace("%%ITEMS%%", data_js))
        open(html_path, "w", encoding="utf-8").write(page)
    else:
        html_path = ""

    print(f"推荐 {len(items)} 篇（强推 {counts['强推']} / 推荐 {counts['推荐']} / 可选 {counts['可选']}）")
    for x in items[:10]:
        print(f"  {x['level']} id={x['id']} | 分{x['score']} | {x['title'][:88]}")
    print(f"JSON: {out_path}")
    if html_path:
        print(f"HTML: {html_path}")
    return 0


def cmd_recommend_mark(a):
    cfg = load_config(a.config)
    c = connect(cfg)
    now = time.strftime("%Y-%m-%d %H:%M:%S")
    for rid in a.ids:
        old = c.execute("SELECT first_seen FROM recommend_history WHERE id=?", (rid,)).fetchone()
        first = old[0] if old and old[0] else now
        c.execute("INSERT INTO recommend_history(id,status,first_seen,last_seen,note) "
                  "VALUES(?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET "
                  "status=excluded.status, last_seen=excluded.last_seen, note=excluded.note",
                  (rid, a.status, first, now, a.note or ""))
    c.commit()
    c.close()
    print(f"已标记 {len(a.ids)} 条为 {a.status}" + (f"：{a.note}" if a.note else ""))
    return 0


def cmd_boundary_set(a):
    cfg = load_config(a.config)
    c = connect(cfg)
    ensure_boundary_columns(c)
    if not c.execute("SELECT 1 FROM l3 WHERE id=?", (a.id,)).fetchone():
        print(f"id={a.id} 不在 l3"); c.close(); return 1
    sets, vals = [], []
    for col in ("evidence_type", "usable_for", "not_for", "level"):
        v = getattr(a, col, None)
        if v:
            sets.append(f"{col}=?")
            vals.append(v)
    sets += ["boundary_method='manual'", "boundary_at=?"]
    vals += [time.strftime("%Y-%m-%d %H:%M"), a.id]
    c.execute("UPDATE l3 SET " + ", ".join(sets) + " WHERE id=?", vals)
    c.commit()
    c.close()
    print(f"id={a.id} 引用边界已人工更新（boundary_method=manual）")
    return 0


def cmd_claim_set(a):
    cfg = load_config(a.config)
    c = connect(cfg)
    ensure_claims_columns(c)
    now = time.strftime("%Y-%m-%d %H:%M")
    c.execute("INSERT INTO claims(id,claim,evidence_type,evidence_level,usable_for,not_for,source,at) "
              "VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET "
              "claim=excluded.claim,evidence_type=excluded.evidence_type,"
              "evidence_level=excluded.evidence_level,usable_for=excluded.usable_for,"
              "not_for=excluded.not_for,source=excluded.source,at=excluded.at",
              (a.id, a.claim, a.evidence_type or "", a.evidence_level or "",
               a.usable_for or "", a.not_for or "", a.source or "", now))
    c.commit()
    c.close()
    print(f"id={a.id} claim 已保存")
    return 0


def cmd_status(a):
    cfg = load_config(a.config)
    c = connect(cfg)
    lib = c.execute("SELECT COUNT(*) FROM docs").fetchone()[0]
    ex = c.execute("SELECT COUNT(*) FROM excluded").fetchone()[0]
    dup = c.execute("SELECT COUNT(*) FROM duplicates WHERE role='dup'").fetchone()[0]
    # 分母是有效集，分子必须同口径：排除件与冗余件的 L1/L2 行不能计入，
    # 否则（同步台账后）覆盖率会算成 101%~102%，看起来像抽多了。
    dead = "SELECT id FROM excluded UNION SELECT id FROM duplicates WHERE role='dup'"
    l1 = c.execute(f"SELECT COUNT(*) FROM l1 WHERE id NOT IN ({dead})").fetchone()[0]
    nums = c.execute(f"SELECT COUNT(*) FROM l1 WHERE COALESCE(numbers,'')<>'' "
                     f"AND id NOT IN ({dead})").fetchone()[0]
    anch = c.execute(f"SELECT COUNT(*) FROM l1 WHERE COALESCE(anchor,'')<>'' "
                     f"AND id NOT IN ({dead})").fetchone()[0]
    l2 = c.execute(f"SELECT COUNT(*) FROM l2 WHERE COALESCE(strength,'')<>'' "
                   f"AND id NOT IN ({dead})").fetchone()[0]
    weak = c.execute(f"SELECT COUNT(*) FROM l2 WHERE strength LIKE '%证据不足%' "
                     f"AND id NOT IN ({dead})").fetchone()[0]
    l3 = c.execute(f"SELECT COUNT(*) FROM l3 WHERE id NOT IN ({dead})").fetchone()[0]
    active = c.execute(f"SELECT COUNT(*) FROM docs WHERE id NOT IN ({dead})").fetchone()[0]
    denom = max(active, 1)
    print(f"文献 {lib}｜排除 {ex}｜冗余 {dup}｜有效 {active}")
    print(f"L1  {l1:>5} 条（数值 {nums}、锚点 {anch}）覆盖率 {l1/denom*100:.1f}%")
    print(f"L2  {l2:>5} 条（证据不足 {weak}）覆盖率 {l2/denom*100:.1f}%")
    print(f"L3  {l3:>5} 条 覆盖率 {l3/denom*100:.1f}%")
    p = gate_path(cfg)
    if os.path.isfile(p):
        pol = json.load(open(p, encoding="utf-8"))
        print(f"门禁 v{pol.get('version')}：{pol.get('l3',{}).get('preset','-')}，"
              f"onFail={pol.get('onFail','block')}")
    else:
        print("门禁：未设置（先跑 gate-presets / gate-set）")
    c.close()


def main():
    # 兼容 --config 出现在任意位置（插件侧可能把它追加在子命令之后）
    argv = list(sys.argv[1:])
    cfg_path = None
    for i, tok in enumerate(list(argv)):
        if tok == "--config" and i + 1 < len(argv):
            cfg_path = argv[i + 1]
            argv = [t for j, t in enumerate(argv) if j not in (i, i + 1)]
            break
        if tok.startswith("--config="):
            cfg_path = tok.split("=", 1)[1]
            argv = [t for t in argv if t != tok]
            break
    if cfg_path:
        os.environ["LIT_CONFIG"] = cfg_path
    sys.argv = [sys.argv[0]] + argv
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default=cfg_path)
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("init"); p.add_argument("--root"); p.add_argument("--topics", nargs="*")
    p.set_defaults(f=cmd_init)
    p = sub.add_parser("index"); p.set_defaults(f=cmd_index)
    p = sub.add_parser("ingest")
    p.add_argument("--from", dest="from_dir", default="",
                   help="搜索下载 PDF 目录（默认 DSH_HOME/free-literature/pdfs）")
    p.add_argument("--no-archive", dest="no_archive", action="store_true")
    p.add_argument("--no-kb", dest="no_kb", action="store_true")
    p.add_argument("--no-index", dest="no_index", action="store_true")
    p.set_defaults(f=cmd_ingest)
    p = sub.add_parser("adopt"); p.add_argument("--from", dest="source", required=True)
    p.set_defaults(f=cmd_adopt)
    p = sub.add_parser("l1"); p.add_argument("--limit", type=int, default=0)
    p.set_defaults(f=cmd_l1)
    p = sub.add_parser("dossier"); p.add_argument("--n", type=int, default=8)
    p.add_argument("--redo", action="store_true",
                   help="把「证据不足」的条目也纳入依据包")
    p.add_argument("--ids", default="", help="指定 id 列表，如 12,86,89")
    p.add_argument("--with-text", dest="with_text", type=int, default=0,
                   help="附正文摘录字数（优先 OCR 旁挂文本）")
    p.set_defaults(f=cmd_dossier)
    p = sub.add_parser("commit-l2"); p.add_argument("json"); p.set_defaults(f=cmd_commit_l2)
    p = sub.add_parser("gate-presets"); p.set_defaults(f=cmd_gate_presets)
    p = sub.add_parser("gate-set")
    p.add_argument("--preset"); p.add_argument("--script"); p.add_argument("--on-fail",
                                                                           dest="on_fail")
    p.add_argument("--allow-warn", dest="allow_warn", type=int, default=None)
    p.set_defaults(f=cmd_gate_set)
    p = sub.add_parser("commit-l3")
    p.add_argument("ids", nargs="*", type=int)
    p.add_argument("--scan", action="store_true", help="补登记：已标已精读但 l3 缺行的")
    p.add_argument("--allow-no-artifact", dest="allow_no_artifact", action="store_true",
                   help="历史标注无产物时如实登记（gate 栏注明未验门禁）")
    p.set_defaults(f=cmd_commit_l3)
    p = sub.add_parser("cite")
    p.add_argument("--q", required=True, help="关键词，空格分隔即同时满足")
    p.add_argument("--topic", default="", help="按主题过滤，如 06 或 氨")
    p.add_argument("--n", type=int, default=8)
    p.add_argument("--format", default="gbt", choices=["gbt", "apa"])
    p.add_argument("--bib", default="", help="导出 BibTeX 文件路径")
    p.add_argument("--no-meta", dest="no_meta", action="store_true",
                   help="不从首页推测作者/刊名")
    p.add_argument("--level", default="", help="只取 L3 证据等级 A/B/C")
    p.add_argument("--usable-for", dest="usable_for", default="",
                   help="按 L3 usable_for 过滤（子串）")
    p.add_argument("--not-for", dest="not_for", default="",
                   help="按 L3 not_for 过滤（子串）")
    p.set_defaults(f=cmd_cite)
    p = sub.add_parser("recommend")
    p.add_argument("--topics", default="", help="主题代码或名称，逗号/空格分隔；all=全部；省略=config 核心主题")
    p.add_argument("--top", type=int, default=20)
    p.add_argument("--min-score", dest="min_score", type=float, default=0.0)
    p.add_argument("--annotations", default="", help="可选：逐 id 的 level/value/advice/tag JSON")
    p.add_argument("--journal", default="", help="可选：期刊层级/引用数 JSON")
    p.add_argument("--out", default="", help="推荐 JSON 输出路径")
    p.add_argument("--html", default="", help="交互式 HTML 输出路径")
    p.add_argument("--title", default="")
    p.add_argument("--include-l3", dest="include_l3", action="store_true")
    p.add_argument("--include-weak", dest="include_weak", action="store_true")
    p.add_argument("--include-empty", dest="include_empty", action="store_true")
    p.add_argument("--include-seen", dest="include_seen", action="store_true")
    p.add_argument("--no-mark", dest="no_mark", action="store_true",
                   help="生成清单时不写入 recommend_history")
    p.set_defaults(f=cmd_recommend)
    p = sub.add_parser("recommend-mark")
    p.add_argument("ids", nargs="+", type=int)
    p.add_argument("--status", choices=["seen", "selected", "dismissed"], default="seen")
    p.add_argument("--note", default="")
    p.set_defaults(f=cmd_recommend_mark)
    p = sub.add_parser("boundary-set")
    p.add_argument("id", type=int)
    p.add_argument("--evidence-type", dest="evidence_type", default="")
    p.add_argument("--usable-for", dest="usable_for", default="")
    p.add_argument("--not-for", dest="not_for", default="")
    p.add_argument("--level", default="")
    p.set_defaults(f=cmd_boundary_set)
    p = sub.add_parser("claim-set")
    p.add_argument("id", type=int)
    p.add_argument("--claim", required=True)
    p.add_argument("--evidence-type", dest="evidence_type", default="")
    p.add_argument("--evidence-level", dest="evidence_level", default="")
    p.add_argument("--usable-for", dest="usable_for", default="")
    p.add_argument("--not-for", dest="not_for", default="")
    p.add_argument("--source", default="")
    p.set_defaults(f=cmd_claim_set)
    p = sub.add_parser("status"); p.set_defaults(f=cmd_status)
    p = sub.add_parser("l3-prune"); p.set_defaults(f=cmd_l3_prune)
    p = sub.add_parser("match-legacy")
    p.add_argument("--min-score", dest="min_score", type=float, default=0.5)
    p.add_argument("--limit", type=int, default=15)
    p.add_argument("--apply", action="store_true")
    p.set_defaults(f=cmd_match_legacy)
    p = sub.add_parser("config")
    p.add_argument("--set", nargs="*", help="k=v 形式，可多个")
    p.set_defaults(f=cmd_config)
    p = sub.add_parser("vocab")
    p.add_argument("op", nargs="?", choices=["show", "set", "try", "reset"], default="show")
    p.add_argument("--num-words", dest="num_words"); p.add_argument("--num-units", dest="num_units")
    p.add_argument("--meth-words", dest="meth_words"); p.add_argument("--meth-units", dest="meth_units")
    p.add_argument("--limit", type=int, default=5)
    p.set_defaults(f=cmd_vocab)
    p = sub.add_parser("cost")
    p.add_argument("--plan", help="如 l3:8,l2:0")
    p.add_argument("--rounds", type=int, default=1)
    p.add_argument("--calibrate", action="store_true")
    p.add_argument("--actual", type=float, help="实际花费（元），用于校准")
    p.add_argument("--l3", type=int, help="校准窗口内的 L3 篇数（覆盖自动统计）")
    p.add_argument("--l2", type=int, help="校准窗口内的 L2 篇数（覆盖自动统计）")
    p.add_argument("--from", dest="time_from", help="窗口起点 YYYY-MM-DD HH:MM")
    p.add_argument("--to", dest="time_to", help="窗口终点 YYYY-MM-DD HH:MM")
    p.set_defaults(f=cmd_cost)

    a = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    a.f(a)


if __name__ == "__main__":
    main()
