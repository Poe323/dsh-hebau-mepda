#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""人工协助下载：自动打开论文页面，你只需点一下「下载」，脚本自动归档。

流程：
  1. 读取 reports/MANUAL_<日期>.csv（待人工下载清单）
  2. 对每篇生成最佳打开地址：
     - Elsevier(10.1016) → 校园 WebVPN 的 ScienceDirect 文章页（可直接点 Download PDF）
     - 其他 → DOI 落地页（https://doi.org/...）
  3. 用默认浏览器打开，等待 Downloads 出现新 PDF
  4. 自动校验（DOI/标题匹配）并归档到 D:\\文献\\info_assistant\\<collection>\\<年>\\<主题>\\

用法：
  python assist_download.py --date 2026-11-27 --max 3
  python assist_download.py --date 2026-11-27 --max 3 --no-open   # 只打印地址，不打开浏览器
  python assist_download.py --date 2026-11-27 --timeout 300
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import os
import re
import time
import urllib.parse
from pathlib import Path

BASE = Path(__file__).resolve().parent
CONFIG_PATH = BASE / "config.json"
REPORT_DIR = BASE / "reports"
DOWNLOADS = Path(os.path.expanduser("~")) / "Downloads"

# 监视目录：浏览器默认下载 + 用户手工存放的 inbox
DEFAULT_WATCH = [
    str(Path(os.path.expanduser("~")) / "Downloads"),
]


def watch_dirs(cfg: dict) -> list[Path]:
    raw = cfg.get("watch_dirs")
    if not raw:
        library = Path(cfg.get("archive_root", BASE / "library" / "info_assistant")).parent
        raw = DEFAULT_WATCH + [str(library / "inbox")]
    return [Path(os.path.expanduser(p)) for p in raw]

# 校园 WebVPN 前缀（河北农业大学，映射 www.sciencedirect.com）
SD_PREFIX = ("https://webvpn.hebau.edu.cn/https/"
             "77726476706e69737468656265737421e7e056d234336155700b8ca891472636a6d29e640e")

ILLEGAL = {"/": "／", "\\": "＼", ":": "：", "*": "＊", "?": "？",
           '"': "＂", "<": "＜", ">": "＞", "|": "｜"}


def safe_name(text: str, limit: int = 120) -> str:
    text = re.sub(r"\s+", " ", (text or "").strip())
    for bad, good in ILLEGAL.items():
        text = text.replace(bad, good)
    return (text.rstrip(". ")[:limit] or "untitled")


def norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", (text or "").lower())


def open_browser(url: str) -> str:
    """打开默认浏览器；优先用 Edge 新窗口，失败再退回系统关联。返回使用的方式。"""
    cands = [
        Path(os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)")) / "Microsoft/Edge/Application/msedge.exe",
        Path(os.environ.get("PROGRAMFILES", r"C:\Program Files")) / "Microsoft/Edge/Application/msedge.exe",
    ]
    for exe in cands:
        if exe.exists():
            try:
                import subprocess
                subprocess.Popen([str(exe), "--new-window", url], close_fds=True)
                return f"Edge 新窗口（{exe.name}）"
            except Exception:  # noqa: BLE001
                continue
    try:
        os.startfile(url)  # type: ignore[attr-defined]
        return "系统默认浏览器"
    except Exception as exc:  # noqa: BLE001
        return f"失败: {exc}"


_PII_CACHE_PATH = BASE / "kb" / "_pii_cache.json"
_PII_CACHE: dict | None = None


def _pii_cache() -> dict:
    """DOI → PII 的磁盘缓存

    2026-12-13 加：每次解析都要起一个 node 子进程（pii_bridge.mjs，超时 60s），
    看板一次加载要解析 71 条约 115 秒。缓存后重复加载接近零成本。
    """
    global _PII_CACHE
    if _PII_CACHE is None:
        try:
            _PII_CACHE = json.loads(_PII_CACHE_PATH.read_text(encoding="utf-8"))
        except Exception:
            _PII_CACHE = {}
    return _PII_CACHE


def _save_pii_cache() -> None:
    try:
        _PII_CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
        _PII_CACHE_PATH.write_text(
            json.dumps(_PII_CACHE or {}, ensure_ascii=False, indent=1), encoding="utf-8")
    except Exception:
        pass


def resolve_pii(doi: str, cfg: dict) -> str:
    """Elsevier DOI → PII：先试插件 resolvePii，再用 Crossref 的 alternative-id 兜底。"""
    if not doi.startswith("10.1016/"):
        return ""
    cache = _pii_cache()
    key = doi.lower()
    if key in cache:
        return cache[key]
    pii = _resolve_pii_uncached(doi, cfg)
    if pii:
        cache[key] = pii
        _save_pii_cache()
    return pii


def _resolve_pii_uncached(doi: str, cfg: dict) -> str:
    # ① 插件桥接
    node = cfg.get("node_path") or "node"
    bridge = BASE / "pii_bridge.mjs"
    if bridge.exists():
        try:
            import subprocess
            proc = subprocess.run([node, str(bridge), doi], capture_output=True, text=True, timeout=60)
            if proc.returncode == 0 and proc.stdout.strip():
                data = json.loads(proc.stdout.strip().splitlines()[-1])
                if data.get("pii"):
                    return data["pii"]
        except Exception:  # noqa: BLE001
            pass
    # ② Crossref alternative-id（Elsevier 普遍提供 PII）
    try:
        import urllib.request
        req = urllib.request.Request(
            f"https://api.crossref.org/works/{urllib.parse.quote(doi)}",
            headers={"accept": "application/json",
                     "user-agent": f"dsh-info-assistant/1.0 (mailto:{cfg.get('mailto','')})"})
        with urllib.request.urlopen(req, timeout=30) as resp:
            msg = json.loads(resp.read().decode("utf-8", "replace")).get("message") or {}
        for alt in msg.get("alternative-id") or []:
            if alt.startswith("S") and len(alt) >= 12:
                return alt
    except Exception:  # noqa: BLE001
        pass
    return ""


def build_url(doi: str, landing: str, cfg: dict | None = None) -> str:
    doi = (doi or "").strip()
    if doi.startswith("10.1016/") and cfg:
        pii = resolve_pii(doi, cfg)
        if pii:
            # 校园 WebVPN 的 ScienceDirect 文章页：页面内点 Download PDF 即走机构权限
            return f"{SD_PREFIX}/science/article/pii/{pii}"
        # 解析不出 PII（新上线文章）→ 用 WebVPN 站内检索定位
        return f"{SD_PREFIX}/search?qs={urllib.parse.quote(doi)}"
    return landing or f"https://doi.org/{doi}"


def snapshot(dirs: list[Path] | None = None) -> dict[str, tuple[int, float]]:
    out = {}
    for d in (dirs or [DOWNLOADS]):
        if d.is_dir():
            for p in d.glob("*.pdf"):
                try:
                    st = p.stat()
                    out[str(p)] = (st.st_size, st.st_mtime)
                except OSError:
                    continue
    return out


def new_pdfs(before: dict[str, tuple[int, float]], dirs: list[Path]) -> list[Path]:
    now = snapshot(dirs)
    fresh = [Path(k) for k, meta in now.items() if before.get(k) != meta]
    return sorted(fresh, key=lambda p: p.stat().st_mtime, reverse=True)


def pdf_meta(path: Path) -> tuple[str, str]:
    """返回 (标题, 全文前 4000 字)。"""
    try:
        import pymupdf
    except ImportError:
        return path.stem, ""
    try:
        doc = pymupdf.open(path)
        title = (doc.metadata or {}).get("title") or ""
        text = "".join(doc[i].get_text() for i in range(min(2, doc.page_count)))
        doc.close()
        return title, text[:4000]
    except Exception:  # noqa: BLE001
        return path.stem, ""


def matches(path: Path, item: dict) -> bool:
    title, text = pdf_meta(path)
    doi = (item.get("DOI") or item.get("doi") or "").strip().lower()
    if doi and (doi in text.lower() or doi.replace("10.1016/", "") in text.lower()):
        return True
    want = norm(item.get("标题") or item.get("title") or "")
    if not want:
        return False
    hay = norm(title + " " + text[:1500])
    if want[:40] and want[:40] in hay:
        return True
    # 标题相似度（difflib）——比关键词重叠更稳，避免串档
    import difflib
    want_full = norm(item.get("标题") or item.get("title") or "")
    got_full = norm(title)
    if want_full and got_full:
        if difflib.SequenceMatcher(None, want_full, got_full).ratio() >= 0.70:
            return True
    # 正文里包含标题前 60 字符也认
    probe = re.sub(r"[^a-z0-9]+", " ", (item.get("标题") or item.get("title") or "").lower())[:60].strip()
    if probe and probe in re.sub(r"[^a-z0-9]+", " ", (title + " " + text).lower()):
        return True
    return False


def archive(path: Path, item: dict, cfg: dict) -> str:
    year = str(item.get("年份") or item.get("year") or dt.date.today().year)
    topic = item.get("主题") or item.get("topic") or "00_未分类"
    fname = safe_name(item.get("标题") or item.get("title") or path.stem) + ".pdf"
    for root in (cfg["archive_root"], str(BASE / cfg["fallback_dir"])):
        dest = Path(root) / cfg["collection"] / year / topic / fname
        try:
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(path.read_bytes())
            return str(dest)
        except OSError:
            continue
    return ""



def archived_stems(cfg: dict) -> set[str]:
    out: set[str] = set()
    for root in (cfg["archive_root"], str(BASE / cfg["fallback_dir"])):
        rp = Path(root)
        if rp.is_dir():
            for p in rp.rglob("*.pdf"):
                out.add(norm(p.stem))
    return out


def already_archived(item: dict, stems: set[str]) -> bool:
    key = norm(item.get("标题") or item.get("title") or "")
    if not key:
        return False
    return any(s and (s.startswith(key[:50]) or key.startswith(s[:50])) for s in stems if len(s) > 20)
def collect(items: list[dict], cfg: dict, dirs: list[Path], date: str) -> None:
    """收取模式：扫描监视目录里已存在的 PDF，匹配清单条目后归档。"""
    print(f"== 收取模式 · 扫描 {len(dirs)} 个目录")
    all_pdfs: list[Path] = []
    for d in dirs:
        if d.is_dir():
            all_pdfs.extend(d.glob("*.pdf"))
    print(f"   发现 {len(all_pdfs)} 个 PDF")
    done, missed = [], []
    used: set[str] = set()
    for item in items:
        hit = None
        for p in all_pdfs:
            if str(p) in used:
                continue
            if matches(p, item):
                hit = p
                break
        if not hit:
            missed.append(item)
            continue
        dest = archive(hit, item, cfg)
        if dest:
            used.add(str(hit))
            done.append({**item, "path": dest, "source_file": hit.name})
            print(f"  ✓ {hit.name} → {dest}")
            # 归档后把 inbox 里的原件移走，避免后续重复处理
            try:
                inbox = (Path(cfg["archive_root"]).parent / "inbox").resolve()
                if hit.resolve().parent == inbox:
                    moved_dir = inbox / "_已归档_info_assistant"
                    moved_dir.mkdir(exist_ok=True)
                    target = moved_dir / hit.name
                    hit.replace(target)
                    print(f"     （原件已移入 {moved_dir.name}/）")
            except OSError:
                pass
        else:
            missed.append(item)
            print(f"  ✗ {hit.name} 归档失败（无写权限）")

    lines = [f"# 人工协助下载结果 · {date}", "",
             f"- 已收取归档：{len(done)} 篇", f"- 仍未获取：{len(missed)} 篇", ""]
    if done:
        lines += ["## ✓ 已收取", ""]
        for d in done:
            lines.append(f"- {d.get('标题','')[:70]}")
            lines.append(f"  - 来源文件：`{d['source_file']}`")
            lines.append(f"  - 归档：`{d['path']}`")
        lines.append("")
    if missed:
        lines += ["## ✗ 仍未获取", ""]
        for m in missed:
            lines.append(f"- {m.get('标题','')[:70]} — DOI {m.get('DOI','')}")
        lines.append("")
    out = REPORT_DIR / f"ASSIST_{date}.md"
    out.write_text("\n".join(lines), encoding="utf-8")
    # 已收取的条目从待人工清单剔除，避免重复开页面
    if done:
        try:
            csv_path = REPORT_DIR / f"MANUAL_{date}.csv"
            keep = [m for m in missed]
            with csv_path.open("w", encoding="utf-8-sig", newline="") as fh:
                w = csv.DictWriter(fh, fieldnames=list(items[0].keys()))
                w.writeheader()
                w.writerows(keep)
            md_path = REPORT_DIR / f"MANUAL_{date}.md"
            if md_path.exists():
                md_path.unlink()
            print(f"   （待人工清单已更新：剩余 {len(keep)} 篇）")
        except OSError:
            pass
    print(f"\n== 收取完成：归档 {len(done)} 篇，仍未获取 {len(missed)} 篇\n   结果 {out}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default=dt.date.today().isoformat())
    ap.add_argument("--max", type=int, default=3, help="本轮处理几篇")
    ap.add_argument("--timeout", type=int, default=240, help="每篇等待秒数")
    ap.add_argument("--no-open", action="store_true")
    ap.add_argument("--only", default="", help="只处理原因含该关键词的条目")
    ap.add_argument("--collect", action="store_true",
                    help="收取模式：扫描监视目录里已下载的 PDF，匹配清单后归档（不打开浏览器）")
    args = ap.parse_args()

    cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    dirs = watch_dirs(cfg)
    csv_path = REPORT_DIR / f"MANUAL_{args.date}.csv"
    if not csv_path.exists():
        print(f"找不到 {csv_path}，请先运行 assistant.py")
        return

    with csv_path.open(encoding="utf-8-sig") as fh:
        items = list(csv.DictReader(fh))
    if args.only:
        items = [i for i in items if args.only in (i.get("原因") or "")]
    if not items:
        print("没有待处理条目")
        return

    if args.collect:
        collect(items, cfg, dirs, args.date)
        return

    print(f"== 人工协助下载 · {args.date} · 共 {len(items)} 篇待处理，本轮处理 {min(args.max, len(items))} 篇")
    print(f"   监视目录: {', '.join(str(d) for d in dirs)}")
    done, failed = [], []
    stems = archived_stems(cfg)
    items = [i for i in items if not already_archived(i, stems)]
    print(f"   跳过已归档后剩 {len(items)} 篇")
    for item in items[: args.max]:
        title = (item.get("标题") or "")[:70]
        url = build_url(item.get("DOI", ""), item.get("链接", ""), cfg)
        print(f"\n▶ {title}")
        print(f"  期刊: {item.get('期刊','')}   DOI: {item.get('DOI','')}")
        print(f"  打开: {url}")

        if args.no_open:
            failed.append({**item, "url": url, "status": "未打开（--no-open 测试模式）"})
            continue

        before = snapshot(dirs)
        how = open_browser(url)
        print(f"  已打开（{how}），请点「Download PDF」，等待文件出现在 Downloads …（{args.timeout}s）")
        if how.startswith("失败"):
            failed.append({**item, "url": url, "status": how})
            continue

        found = None
        deadline = time.time() + args.timeout
        while time.time() < deadline:
            for p in new_pdfs(before, dirs):
                time.sleep(1.5)  # 等文件写完
                if matches(p, item):
                    found = p
                    break
            if found:
                break
            time.sleep(3)

        if not found:
            print("  ✗ 超时未检测到文件")
            failed.append({**item, "url": url, "status": "超时未下载"})
            continue

        dest = archive(found, item, cfg)
        if dest:
            print(f"  ✓ 已归档: {dest}")
            done.append({**item, "path": dest, "source_file": found.name})
        else:
            print("  ✗ 归档失败（无写权限）")
            failed.append({**item, "url": url, "status": "归档失败"})

    lines = [f"# 人工协助下载结果 · {args.date}", "",
             f"- 已归档：{len(done)} 篇", f"- 未完成：{len(failed)} 篇", ""]
    if done:
        lines += ["## ✓ 已归档", ""]
        for d in done:
            lines.append(f"- {d.get('标题','')[:70]} → `{d['path']}`")
        lines.append("")
    if failed:
        lines += ["## ✗ 未完成（下轮继续）", ""]
        for f in failed:
            lines.append(f"- {f.get('标题','')[:70]} — {f['status']}")
            lines.append(f"  - 链接：{f['url']}")
        lines.append("")
    out = REPORT_DIR / f"ASSIST_{args.date}.md"
    out.write_text("\n".join(lines), encoding="utf-8")
    print(f"\n== 完成：归档 {len(done)} 篇，未完成 {len(failed)} 篇\n   结果 {out}")


if __name__ == "__main__":
    main()
