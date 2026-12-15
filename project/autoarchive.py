#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""看板启动前的自动归档：扫描 Downloads 与 inbox，把 PDF 归档进 info_assistant。

返回统计 dict：{"archived": n, "skipped": m, "items": [...]}
"""
from __future__ import annotations

import json
import re
import shutil
import sys
import datetime as dt
from pathlib import Path

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))
import assistant as A  # noqa: E402

def _scan_paths() -> tuple[list[Path], Path]:
    """Inbox/归档目录跟随 config.json 的 archive_root，而不是固定盘符。"""
    try:
        cfg = A.load_config()
        library = Path(cfg["archive_root"]).parent
    except Exception:
        library = BASE / "library"
    inbox = library / "inbox"
    return [Path.home() / "Downloads", inbox], inbox / "_已归档_info_assistant"


SCAN_DIRS, MOVE_TO = _scan_paths()

TOPIC_RULES = [
    ("06_抑制剂与脲酶", ["urease", "脲酶", "nbpt", "硝化抑制"]),
    ("02_氮循环", ["nitrif", "硝化", "denitrif", "反硝化", "n2o", "nitrogen cycl", "氮循环",
                   "anammox", "nifh", "固氮", "nitrate", "硝酸盐"]),
    ("03_磷素循环", ["phosph", "磷", "mycorrhiz", "菌根", "phod"]),
    ("04_脂肽与抗菌肽", ["lipopeptide", "脂肽", "surfactin", "antimicrobial peptide", "抗菌肽", "bacteriocin", "细菌素"]),
    ("05_合成菌群", ["synthetic communit", "合成菌群", "syncom", "consortium", "人工联合体"]),
    ("09_宿主微生物互作", ["gut microbi", "肠道", "intestinal", "broiler", "poultry", "仔猪"]),
    ("01_微生态制剂", ["probiotic", "益生菌", "inoculant", "菌剂", "bacillus", "芽孢杆菌", "biocontrol", "生防"]),
    ("08_工业微生物与酶工程", ["enzyme", "蛋白酶", "cellulase", "metabolic engineering", "代谢工程", "发酵", "fermentation"]),
    ("07_土壤微生物组", ["soil", "土壤", "rhizosphere", "根际", "compost", "堆肥", "biochar", "生物炭"]),
]

STATE = BASE / "reports" / "board_state.json"
KB = BASE / "kb" / "papers.jsonl"


def norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", (s or "").lower())


def archived_set() -> tuple[set[str], list[str]]:
    """已归档的 DOI 与标题；同时扫描归档目录（含 _offtopic），
    因为 _offtopic 不建索引，只靠 KB 会漏掉，导致重复归档。"""
    dois, titles = set(), []
    if KB.exists():
        for line in KB.read_text(encoding="utf-8").splitlines():
            try:
                r = json.loads(line)
            except json.JSONDecodeError:
                continue
            if r.get("doi"):
                dois.add(r["doi"].lower())
            if r.get("title"):
                titles.append(norm(r["title"])[:70])
    try:
        cfg = A.load_config()
        root = Path(cfg["archive_root"]) / cfg["collection"]
        for f in root.rglob("*.pdf"):
            titles.append(norm(f.stem)[:70])
    except Exception:  # noqa: BLE001
        pass
    return dois, titles




def extract_title(p: Path) -> str:
    """取首页字号最大、且不是页眉/关键词/摘要的文本行作为标题。"""
    try:
        import pymupdf
        doc = pymupdf.open(p)
        page = doc[0]
        d = page.get_text("dict")
        doc.close()
    except Exception:  # noqa: BLE001
        return ""
    lines = []
    for block in d.get("blocks", []):
        if block.get("type") != 0:
            continue
        for ln in block.get("lines", []):
            spans = ln.get("spans", [])
            if not spans:
                continue
            size = max(s.get("size", 0) for s in spans)
            # 词之间补空格，避免 "oftobacco" 这类粘连
            text = " ".join((s.get("text", "") or "").strip() for s in spans)
            text = " ".join(text.split())
            if len(text) < 12:
                continue
            low = text.lower()
            bad = ("keywords", "key words", "abstract", "science advances", "research article",
                   "www.", "http", "doi:", "received", "accepted", "copyright", "©",
                   "supplementary", "figure", "table ", "open access", "citation:")
            if any(b in low for b in bad):
                continue
            if sum(ch.isalpha() for ch in text) < 12:
                continue
            lines.append((size, text))
    if not lines:
        return ""
    top = max(size for size, _ in lines)
    cand = [txt for size, txt in lines if size >= top - 0.8]
    title = " ".join(cand).strip()
    if len(title) < 15:
        return ""
    return title[:220]


DOI_PREFIX = [
    (r"^sciadv\.([a-z0-9]+)$", "10.1126/sciadv."),
    (r"^sciadv([a-z0-9]+)$", "10.1126/sciadv."),
    (r"^pnas\.([0-9]+)$", "10.1073/pnas."),
    (r"^aem\.([0-9-]+)$", "10.1128/aem."),
    (r"^msystems\.([0-9-]+)$", "10.1128/msystems."),
    (r"^spectrum\.([0-9-]+)$", "10.1128/spectrum."),
]


def derive_doi(stem: str) -> str:
    """从常见文件名模式推断 DOI，例如 sciadv.aeh3708 -> 10.1126/sciadv.aeh3708。"""
    s = re.sub(r"\s*\(\d+\)$", "", stem.strip().lower())
    for pat, prefix in DOI_PREFIX:
        m = re.match(pat, s)
        if m:
            return (prefix + m.group(1)).lower()
    return ""


def norm_title(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", (s or "").lower())


def archive_titles() -> list[str]:
    """已归档文件的标题集合（含文件名），用于去重。"""
    cfg = A.load_config()
    root = Path(cfg["archive_root"]) / cfg["collection"]
    out = []
    for f in root.rglob("*.pdf"):
        out.append(norm_title(f.stem)[:70])
    return out


def classify(title: str, text: str) -> str:
    hay = f"{title} {text[:1500]}".lower()
    for topic, keys in TOPIC_RULES:
        if any(k in hay for k in keys):
            return topic
    return "07_土壤微生物组"


def extract(p: Path) -> tuple[str, str]:
    try:
        import pymupdf
        doc = pymupdf.open(p)
        t = doc[0].get_text()[:3000]
        doc.close()
        return t, ""
    except Exception:  # noqa: BLE001
        return "", ""


def run_archive(verbose: bool = False) -> dict:
    cfg = A.load_config()
    root = Path(cfg["archive_root"]) / cfg["collection"]
    arch_dois, arch_titles = archived_set()
    MOVE_TO.mkdir(parents=True, exist_ok=True)

    seen: set[str] = set()
    stats = {"archived": 0, "skipped": 0, "moved_out": 0, "items": []}
    for d in SCAN_DIRS:
        if not d.is_dir():
            continue
        for p in sorted(d.glob("*.pdf")):
            # 只跳过归档目录里的文件；下载得到的 "_xxx.pdf" 必须处理
            if p.parent.name.startswith("_"):
                continue
            key = p.name.lower()
            if key in seen:
                continue
            seen.add(key)

            text, _ = extract(p)
            real_title = extract_title(p)
            stem_doi = derive_doi(p.stem)
            m = re.search(r"(10\.\d{4,9}/[^\s\"'<>，。；\)\]]+)", text)
            doi = re.sub(r"[\]\),;:.]+$", "", m.group(1)).lower() if m else ""
            # 无 DOI 时用文件名推断
            if not doi:
                stem = p.stem.lower()
                m2 = re.search(r"(10\.\d{4,9}/\S+)", stem)
                if m2:
                    doi = m2.group(1)
            fname = norm(p.stem)[:70]

            # DOI 优先；标题匹配要求双方 >= 15 字符，避免 "2026" 这类短串误判
            already = bool(doi and doi in arch_dois)
            if not already and len(fname) >= 15:
                for t in arch_titles:
                    if len(t) >= 15 and (fname[:40] in t or t[:40] in fname):
                        already = True
                        break
            if already:
                stats["skipped"] += 1
                try:
                    target = MOVE_TO / p.name
                    if target.exists():
                        target.unlink()
                    shutil.move(str(p), str(target))   # 跨盘必须用 shutil.move
                    stats["moved_out"] += 1
                except OSError as exc:  # noqa: BLE001
                    stats.setdefault("move_errors", []).append(f"{p.name}: {exc}")
                continue

            title = real_title or p.stem
            topic = classify(title, text)
            year = str(dt.date.today().year)
            dest = root / year / topic / (A.safe_name(title) + ".pdf")
            dest.parent.mkdir(parents=True, exist_ok=True)
            if dest.exists():
                dest = root / year / topic / (A.safe_name(title) + "_2.pdf")
            try:
                shutil.copy2(p, dest)
                target = MOVE_TO / p.name
                if target.exists():
                    target.unlink()
                shutil.move(str(p), str(target))       # 跨盘必须用 shutil.move
            except OSError as exc:  # noqa: BLE001
                stats.setdefault("move_errors", []).append(f"{p.name}: {exc}")
                continue
            stats["archived"] += 1
            # 若此前标记为"已申请传递"，归档即视为"已收到"
            try:
                if STATE.exists():
                    st = json.loads(STATE.read_text(encoding="utf-8"))
                    hit = None
                    if doi and doi in st:
                        hit = doi
                    else:
                        nt2 = norm(title)[:60]
                        for k, v in st.items():
                            if v.get("skip") and len(k) >= 20 and nt2 and (k[:40] in nt2 or nt2[:40] in k):
                                hit = k
                                break
                    if hit:
                        rec = st[hit]
                        rec["delivery"] = "received"
                        import datetime as _dt
                        rec["delivery_at"] = _dt.datetime.now().isoformat(timespec="seconds")
                        st[hit] = rec
                        STATE.write_text(json.dumps(st, ensure_ascii=False, indent=1), encoding="utf-8")
                        stats.setdefault("received", []).append(title[:50])
            except Exception:  # noqa: BLE001
                pass
            stats["items"].append({"file": p.name, "topic": topic, "title": title})
            if verbose:
                print(f"  ✓ [{topic}] {title[:56]}")
    return stats


def main() -> None:
    print("== 启动归档：扫描 Downloads 与 inbox ==")
    s = run_archive(verbose=True)
    print(f"\n新增归档 {s['archived']} 篇 · 已在库移出 {s['skipped']} 篇")


if __name__ == "__main__":
    main()
