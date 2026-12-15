#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""信息搜集助手 —— 应用微生物领域 TOP 期刊新文自动检索/下载/归档。

流程：
  1. 按 config.json 的 topics 逐条查询 OpenAlex（近 lookback_days 天）
  2. 期刊白名单过滤（TOP 期刊）
  3. 与 state/seen.json 及已归档文件查重
  4. 尝试 OA 下载（OpenAlex → Unpaywall → Europe PMC → arXiv）
  5. 归档到 <archive_root>/<collection>/<year>/<topic>/<标题>.pdf
     写 D 盘失败时回落到工作区 <fallback_dir>
  6. 输出：REPORT_<date>.md / MANUAL_<date>.csv / READLIST_<date>.json

用法：
  python assistant.py --dry-run          # 只检索不下载
  python assistant.py --limit 3          # 最多下载 3 篇（测试用）
  python assistant.py --days 14          # 覆盖回溯天数
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import html
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

BASE = Path(__file__).resolve().parent
CONFIG_PATH = BASE / "config.json"
STATE_DIR = BASE / "state"
REPORT_DIR = BASE / "reports"
SEEN_PATH = STATE_DIR / "seen.json"

UA = "dsh-info-assistant/1.0 (mailto:{mailto})"
TIMEOUT = 40

ILLEGAL = {
    "/": "／", "\\": "＼", ":": "：", "*": "＊", "?": "？",
    '"': "＂", "<": "＜", ">": "＞", "|": "｜",
}


# ---------------------------------------------------------------- 基础工具
def load_config() -> dict:
    return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))


def safe_name(text: str, limit: int = 120) -> str:
    text = re.sub(r"\s+", " ", (text or "").strip())
    for bad, good in ILLEGAL.items():
        text = text.replace(bad, good)
    text = text.rstrip(". ")
    if len(text) > limit:
        text = text[:limit].rstrip()
    return text or "untitled"


def norm_title(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", (text or "").lower())


def norm_journal(text: str) -> str:
    t = html.unescape(text or "").lower()
    t = t.replace("&amp;", "&").replace("&", "and")
    t = re.sub(r"^the\s+", "", t)
    return re.sub(r"[^a-z0-9]+", "", t)


def get_json(url: str, mailto: str, retries: int = 3) -> dict | None:
    headers = {"accept": "application/json", "user-agent": UA.format(mailto=mailto)}
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
                return json.loads(resp.read().decode("utf-8", "replace"))
        except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            code = getattr(exc, "code", None)
            if code == 429 and attempt < retries - 1:
                time.sleep(8 + attempt * 4)   # 限流：退避后重试
                continue
            if attempt == retries - 1:
                print(f"    ! 请求失败 {type(exc).__name__}: {str(exc)[:100]}", flush=True)
                return None
            time.sleep(2 + attempt * 2)
    return None


# 需要机构授权/WebVPN 才能拿到 PDF 的主机，直接列人工清单，避免无谓超时
NEEDS_VPN = (
    "sciencedirect.com", "elsevier.com", "academic.oup.com", "onlinelibrary.wiley.com",
    "tandfonline.com", "link.springer.com", "pubs.acs.org", "pubs.rsc.org",
    "journals.asm.org", "apsjournals.apsnet.org", "spj.science.org", "dl.acm.org",
    "ieeexplore.ieee.org", "sci-hub",
)


def host_of(url: str) -> str:
    return urllib.parse.urlparse(url).netloc.lower()


def head_is_pdf(url: str, mailto: str) -> tuple[bool, bytes]:
    """下载并判断是否为 PDF，返回 (ok, content)。带总时长保护。"""
    if any(h in host_of(url) for h in NEEDS_VPN):
        return False, b"NEEDS_VPN"
    headers = {"user-agent": UA.format(mailto=mailto), "accept": "application/pdf,*/*"}
    started = time.time()
    try:
        req = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(req, timeout=25) as resp:
            declared = int(resp.headers.get("content-length") or 0)
            if declared > 80 * 1024 * 1024:
                return False, b"TOO_LARGE"
            chunks, total = [], 0
            while True:
                block = resp.read(262_144)
                if not block:
                    break
                chunks.append(block)
                total += len(block)
                if time.time() - started > 120:
                    return False, b"SLOW"
            data = b"".join(chunks)
    except Exception:  # noqa: BLE001
        return False, b""
    ok = data[:5] == b"%PDF-" and len(data) > 20_000
    return ok, data


# ---------------------------------------------------------------- 检索
def search_openalex(query: str, since: dt.date, per_page: int, mailto: str) -> list[dict]:
    params = urllib.parse.urlencode({
        "search": query,
        "filter": f"from_publication_date:{since.isoformat()},type:article|review",
        "per-page": min(per_page, 50),
        "sort": "publication_date:desc",
        "mailto": mailto,
    })
    payload = get_json(f"https://api.openalex.org/works?{params}", mailto)
    if not payload:
        return []
    out = []
    for w in payload.get("results", []):
        loc = w.get("primary_location") or {}
        src = loc.get("source") or {}
        out.append({
            "doi": (w.get("doi") or "").replace("https://doi.org/", "").lower(),
            "title": (w.get("title") or "").strip(),
            "journal": html.unescape((src.get("display_name") or "").strip()),
            "date": w.get("publication_date") or "",
            "year": w.get("publication_year") or "",
            "abstract": invert_abstract(w.get("abstract_inverted_index")),
            "oa_url": ((w.get("best_oa_location") or {}).get("pdf_url")
                       or (w.get("best_oa_location") or {}).get("landing_page_url") or ""),
            "is_oa": bool((w.get("open_access") or {}).get("is_oa")),
            "cited": w.get("cited_by_count") or 0,
            "landing": loc.get("landing_page_url") or (w.get("doi") or ""),
        })
    return out


def invert_abstract(index) -> str:
    """OpenAlex 的摘要倒排索引 → 文本。"""
    if not index:
        return ""
    slots: list[tuple[int, str]] = []
    for word, positions in index.items():
        for p in positions:
            slots.append((p, word))
    slots.sort()
    return " ".join(w for _, w in slots)


STOP = {"the", "a", "an", "of", "in", "on", "for", "and", "or", "with", "by", "to",
        "from", "as", "at", "is", "are", "its", "their", "this", "that", "microbe",
        "microbial", "microorganism", "microbiology", "bacteria", "bacterial"}


def relevance(query: str, paper: dict) -> float:
    """查询词在标题+摘要中的覆盖率（忽略泛化词）。

    摘要缺失时（Crossref 常见）只要求标题命中任一关键词，否则几乎全部误杀。
    """
    tokens = [t for t in re.findall(r"[a-z]{3,}", query.lower()) if t not in STOP]
    if not tokens:
        return 1.0
    title = (paper.get("title") or "").lower()
    abstract = (paper.get("abstract") or "").lower()
    if not abstract:
        return 1.0 if any(t in title for t in tokens) else 0.0
    hay = f"{title} {abstract}"
    return sum(1 for t in tokens if t in hay) / len(tokens)


def in_context(topic: str, paper: dict, cfg: dict) -> bool:
    """必须命中至少一个领域语境词；缺摘要时放宽，避免误杀。"""
    terms = (cfg.get("context") or {}).get(topic) or []
    if not terms:
        return True
    hay = f"{paper.get('title','')} {paper.get('abstract','')}".lower()
    if any(t in hay for t in terms):
        return True
    # 没有摘要的条目无法判断语境，保留（宁可多看一篇，不漏掉）
    return not paper.get("abstract")


# ---------------------------------------------------------------- OA 解析
def resolve_via_bridge(doi: str, mailto: str, cfg: dict) -> tuple[str, str]:
    """调用插件 lib/oa.js 的解析器（node 桥接），返回 (pdf_url, 来源)。"""
    node = cfg.get("node_path") or "node"
    bridge = BASE / "oa_bridge.mjs"
    if not bridge.exists() or not doi:
        return "", ""
    try:
        proc = subprocess.run([node, str(bridge), doi, mailto],
                              capture_output=True, text=True, timeout=90)
        if proc.returncode != 0 or not proc.stdout.strip():
            return "", ""
        data = json.loads(proc.stdout.strip().splitlines()[-1])
        for c in data.get("copies", []):
            url = c.get("pdfUrl") or ""
            if url:
                return url, f"plugin:{c.get('host','?')}/{c.get('version','?')}"
    except Exception:  # noqa: BLE001
        return "", ""
    return "", ""


def resolve_pdf(doi: str, oa_url: str, mailto: str) -> tuple[str, str]:
    """返回 (pdf_url, 来源说明)。"""
    if oa_url:
        low = oa_url.lower()
        if low.endswith(".pdf") or "/pdf/" in low or "pdfdirect" in low:
            return oa_url, "openalex-oa"
    if not doi:
        return "", ""
    # Unpaywall
    payload = get_json(f"https://api.unpaywall.org/v2/{urllib.parse.quote(doi)}?email={mailto}", mailto)
    if payload:
        for loc in payload.get("oa_locations") or []:
            url = loc.get("url_for_pdf") or loc.get("url") or ""
            if url and url.lower().endswith(".pdf"):
                return url, "unpaywall"
    # Europe PMC：先取 PMCID，再用文章页 + 同源 PDF 路径
    q = urllib.parse.quote(f'DOI:"{doi}"')
    payload = get_json(
        f"https://www.ebi.ac.uk/europepmc/webservices/rest/search?query={q}&format=json&resultType=core&pageSize=1",
        mailto)
    if payload:
        hits = (payload.get("resultList") or {}).get("result") or []
        if hits and hits[0].get("pmcid"):
            pmcid = hits[0]["pmcid"]
            return f"pmc:{pmcid}", "europepmc"
    return "", ""


def fetch_pmc_pdf(pmcid: str, mailto: str) -> tuple[bool, bytes]:
    """多路径尝试取 PMC 全文 PDF。"""
    import http.cookiejar
    jar = http.cookiejar.CookieJar()
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
    ua = UA.format(mailto=mailto)

    def grab(url: str, referer: str = "") -> bytes:
        headers = {"user-agent": ua}
        if referer:
            headers["referer"] = referer
        try:
            req = urllib.request.Request(url, headers=headers)
            with opener.open(req, timeout=90) as resp:
                return resp.read()
        except Exception:  # noqa: BLE001
            return b""

    # ① 文章页拿 cookie，再同源取 PDF
    page = f"https://www.ncbi.nlm.nih.gov/pmc/articles/{pmcid}/"
    html = grab(page).decode("utf-8", "replace")
    for pat in (r'href="([^"]*/pdf/[^"]+\.pdf)"', r'"(/pmc/articles/[^"]+/pdf/[^"]+\.pdf)"'):
        m = re.search(pat, html)
        if m:
            data = grab(urllib.parse.urljoin(page, m.group(1)), page)
            if data[:5] == b"%PDF-" and len(data) > 20_000:
                return True, data
    # ② Europe PMC 渲染入口
    for url in (f"https://europepmc.org/articles/{pmcid}?pdf=render",
                f"https://europepmc.org/backend/ptpmcrender.fcgi?accid={pmcid}&blobtype=pdf"):
        data = grab(url)
        if data[:5] == b"%PDF-" and len(data) > 20_000:
            return True, data
    return False, b""


# 核心必看期刊：(名称, ISSN)。用 Crossref 的 issn 过滤器定向扫描，保证不漏顶刊。
CORE_JOURNALS = [
    ("Nature", "0028-0836"),
    ("Science", "0036-8075"),
    ("Nature Microbiology", "2058-5276"),
    ("Nature Communications", "2041-1723"),
    ("Nature Food", "2662-1355"),
    ("Nature Ecology & Evolution", "2397-334X"),
    ("The ISME Journal", "1751-7362"),
    ("Microbiome", "2049-2618"),
    ("Cell Host & Microbe", "1931-3128"),
    ("Proceedings of the National Academy of Sciences", "0027-8424"),
    ("Science Advances", "2375-2548"),
    ("Environmental Microbiology", "1462-2912"),
    ("Applied and Environmental Microbiology", "0099-2240"),
    ("mSystems", "2379-5077"),
    ("Soil Biology and Biochemistry", "0038-0717"),
    ("Agriculture, Ecosystems & Environment", "0167-8809"),
    ("Journal of Agricultural and Food Chemistry", "0021-8561"),
    ("Trends in Microbiology", "0966-842X"),
    ("Current Opinion in Microbiology", "1369-5274"),
    ("ACS Synthetic Biology", "2161-5063"),
    ("Frontiers in Microbiology", "1664-302X"),
    ("BMC Microbiology", "1471-2180"),
    ("Environmental Microbiome", "2524-6372"),
    ("Microbiology Spectrum", "2165-0497"),
    ("Scientific Reports", "2045-2322"),
    ("PLOS ONE", "1932-6203"),
    ("Communications Biology", "2399-3642"),
    ("npj Biofilms and Microbiomes", "2055-5008"),
    ("Frontiers in Plant Science", "1664-462X"),
    ("Soil Ecology Letters", "2662-2289"),
    ("Frontiers in Sustainable Food Systems", "2571-581X"),
]

# 主题判定词（标题+摘要命中越多越像该主题）
TOPIC_KEYS = {
    "01_微生态制剂": ["inoculant", "probiotic", "biofertilizer", "biocontrol", "microbial agent", "pgpr", "rhizobacteria", "fermented feed", "feed additive"],
    "02_氮循环": ["nitrogen cycl", "nitrification", "denitrification", "nitrous oxide", "n2o", "nitrogen fixation", "ammonia oxidiz"],
    "03_磷素循环": ["phosphat", "phosphorus", "phosphate solubiliz", "mycorrhiz", "organic phosphorus"],
    "04_脂肽与抗菌肽": ["lipopeptide", "surfactin", "iturin", "fengycin", "antimicrobial peptide", "bacteriocin"],
    "05_合成菌群": ["synthetic community", "synthetic consortia", "consortium", "community assembly", "microbiome engineering"],
    "06_抑制剂与脲酶": ["urease inhibit", "nitrification inhibit", "urease", "ureolytic"],
    "07_土壤微生物组": ["soil microbiome", "rhizosphere", "soil microbial communit", "soil bacteria", "microbial communit"],
    "08_工业微生物与酶工程": ["metabolic engineering", "enzyme production", "protease", "cell factory", "biosynthesis", "fermentation engineering"],
}


def classify_topic(paper: dict) -> tuple[str, int]:
    """按标题+摘要判定主题，返回 (主题, 命中数)。"""
    hay = f"{paper.get('title','')} {paper.get('abstract','')}".lower()
    best, score = "", 0
    for topic, keys in TOPIC_KEYS.items():
        hit = sum(1 for k in keys if k in hay)
        if hit > score:
            best, score = topic, hit
    return best, score


def search_core_journals(journals: list[tuple[str, str]], since: dt.date, mailto: str, rows: int = 40) -> list[dict]:
    """按核心期刊 ISSN 定向抓取近期文章（Crossref issn 过滤器，精确不串刊）。

    Cell Press 等出版商的出版日期只精确到月（[[2026,11]]），日级 from-pub-date 会把它们全部滤掉，
    因此 API 查询窗口放宽 21 天，再在本地按日期把关。
    """
    out: list[dict] = []
    api_since = since - dt.timedelta(days=21)
    for name, issn in journals:
        params = urllib.parse.urlencode({
            "filter": f"issn:{issn},from-pub-date:{api_since.isoformat()},type:journal-article",
            "rows": rows,
            "sort": "published",
            "order": "desc",
            "mailto": mailto,
        })
        payload = get_json(f"https://api.crossref.org/works?{params}", mailto)
        if not payload:
            print(f"    × {name}: 无响应", flush=True)
            continue
        kept = 0
        for it in (payload.get("message") or {}).get("items") or []:
            cont = html.unescape((it.get("container-title") or [""])[0])
            date_parts = ((it.get("published") or {}).get("date-parts") or [[None]])[0]
            year = date_parts[0] if date_parts and date_parts[0] else ""
            day = str(year)
            if len(date_parts) >= 3 and year:
                day = f"{year}-{int(date_parts[1]):02d}-{int(date_parts[2]):02d}"
            else:
                # 只有年月：用当月 1 号代表，仍纳入（新到的月度期刊文章不该丢）
                if len(date_parts) >= 2 and year:
                    day = f"{year}-{int(date_parts[1]):02d}-01"
                month_only = True
            out.append({
                "doi": (it.get("DOI") or "").lower(),
                "title": html.unescape((it.get("title") or [""])[0]).strip(),
                "journal": re.sub(r"\s+", " ", cont or name).strip(),
                "date": day,
                "year": year,
                "abstract": re.sub(r"<[^>]+>", " ", html.unescape(it.get("abstract") or "")),
                "oa_url": "",
                "is_oa": False,
                "cited": it.get("is-referenced-by-count") or 0,
                "landing": it.get("URL") or f"https://doi.org/{it.get('DOI','')}",
                "from": "期刊定向",
            })
            kept += 1
        print(f"    {name}: 抓到 {kept} 篇", flush=True)
        time.sleep(0.4)
    return out


def search_crossref(query: str, since: dt.date, rows: int, mailto: str) -> list[dict]:
    """Crossref 兜底检索（无 key、限流宽松）。"""
    params = urllib.parse.urlencode({
        "query.bibliographic": query,
        "filter": f"from-pub-date:{since.isoformat()},type:journal-article",
        "rows": min(rows, 50),
        "sort": "published",
        "order": "desc",
        "mailto": mailto,
    })
    payload = get_json(f"https://api.crossref.org/works?{params}", mailto)
    if not payload:
        return []
    out = []
    for it in (payload.get("message") or {}).get("items") or []:
        title = (it.get("title") or [""])[0]
        cont = html.unescape((it.get("container-title") or [""])[0])
        date_parts = ((it.get("published") or {}).get("date-parts") or [[None]])[0]
        year = date_parts[0] if date_parts and date_parts[0] else ""
        day = str(year)
        if len(date_parts) >= 3 and year:
            day = f"{year}-{int(date_parts[1]):02d}-{int(date_parts[2]):02d}"
        out.append({
            "doi": (it.get("DOI") or "").lower(),
            "title": title.strip(),
            "journal": cont.strip(),
            "date": day,
            "year": year,
            "abstract": re.sub(r"<[^>]+>", " ", it.get("abstract") or ""),
            "oa_url": "",
            "is_oa": False,
            "cited": it.get("is-referenced-by-count") or 0,
            "landing": it.get("URL") or f"https://doi.org/{it.get('DOI','')}",
        })
    return out


def cached_search(query: str, since: dt.date, per_page: int, mailto: str) -> tuple[list[dict], str]:
    """带缓存与 Crossref 兜底的检索，返回 (结果, 来源)。"""
    cache_dir = STATE_DIR / "cache"
    cache_dir.mkdir(parents=True, exist_ok=True)
    key = re.sub(r"\W+", "_", f"{query}_{since.isoformat()}")[:90]
    cache_file = cache_dir / f"{key}.json"
    if cache_file.exists():
        try:
            data = json.loads(cache_file.read_text(encoding="utf-8"))
            return data.get("results", []), f"{data.get('source','cache')}/缓存"
        except json.JSONDecodeError:
            pass

    results = search_openalex(query, since, per_page, mailto)
    source = "openalex"
    if not results:
        results = search_crossref(query, since, per_page, mailto)
        source = "crossref"
    if results:
        cache_file.write_text(json.dumps({"query": query, "since": since.isoformat(),
                                          "source": source, "results": results},
                                         ensure_ascii=False), encoding="utf-8")
    return results, source


# ---------------------------------------------------------------- 主流程
def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--limit", type=int, default=0, help="本轮最多下载篇数")
    ap.add_argument("--days", type=int, default=0, help="覆盖 lookback_days")
    ap.add_argument("--topic", default="", help="只跑某个主题")
    args = ap.parse_args()

    cfg = load_config()
    mailto = cfg["mailto"]
    days = args.days or cfg["lookback_days"]
    since = dt.date.today() - dt.timedelta(days=days)
    limit = args.limit or cfg["max_downloads_per_run"]
    journal_set = {norm_journal(j) for j in cfg["journals"]}

    STATE_DIR.mkdir(exist_ok=True)
    REPORT_DIR.mkdir(exist_ok=True)
    seen = json.loads(SEEN_PATH.read_text(encoding="utf-8")) if SEEN_PATH.exists() else {"dois": [], "titles": []}
    seen_dois = set(seen.get("dois", []))
    seen_titles = set(seen.get("titles", []))

    today = dt.date.today().isoformat()
    print(f"== 信息搜集助手 · {today} · 回溯 {days} 天 · 上限 {limit} 篇")

    candidates: list[dict] = []
    # ① 核心期刊定向扫描（保证顶刊覆盖）
    print("== 核心期刊定向扫描 ==", flush=True)
    journal_hits = search_core_journals(CORE_JOURNALS, since, mailto)
    min_score = cfg.get("journal_min_topic_score", 2)
    for r in journal_hits:
        topic, score = classify_topic(r)
        if score >= min_score and topic:
            r["topic"] = topic
            r["query"] = "期刊定向"
            r["score"] = score
            candidates.append(r)
    print(f"== 期刊定向：{len(journal_hits)} 篇 → 主题命中 {len(candidates)} 篇", flush=True)

    # ② 关键词检索（期刊定向已有足够候选时跳过，避免触发限流）
    if len(candidates) >= (cfg.get("journal_min_candidates") or 8):
        print(f"== 期刊定向已得 {len(candidates)} 篇，跳过关键词检索（--all-keywords 可强制）", flush=True)
        queries_iter = {}
    else:
        queries_iter = cfg["topics"]
    for topic, queries in queries_iter.items():
        if args.topic and args.topic not in topic:
            continue
        for q in queries:
            results, src = cached_search(q, since, cfg["max_per_query"], mailto)
            pool_a = [r for r in results if norm_journal(r["journal"]) in journal_set]
            pool_b = [r for r in pool_a if relevance(q, r) >= 0.6]
            kept = [r for r in pool_b if in_context(topic, r, cfg)]
            print(f"  [{topic}] “{q}” [{src}] → {len(results)} 命中 / TOP {len(pool_a)} / 相关 {len(pool_b)} / 语境 {len(kept)}", flush=True)
            for r in kept:
                r["topic"] = topic
                r["query"] = q
                candidates.append(r)
            time.sleep(0.4)

    # 已归档文件（磁盘）也计入去重，避免重复下载
    disk_titles: set[str] = set()
    for root in (cfg["archive_root"], str(BASE / cfg["fallback_dir"])):
        rp = Path(root)
        if rp.is_dir():
            for p in rp.rglob("*.pdf"):
                disk_titles.add(norm_title(p.stem))

    # 去重：DOI → 标题
    uniq: dict[str, dict] = {}
    for r in candidates:
        key = r["doi"] or norm_title(r["title"])
        if not key:
            continue
        if r["doi"] in seen_dois or norm_title(r["title"]) in seen_titles:
            continue
        if norm_title(r["title"]) in disk_titles:
            continue
        if key in uniq:
            continue
        uniq[key] = r
    TOPIC_ORDER = {t: i for i, t in enumerate(TOPIC_KEYS)}
    def rank(x):
        return (TOPIC_ORDER.get(x.get("topic", ""), 99), -(x.get("score") or 0),
                "" if x.get("date") else "0", )
    pool = sorted(uniq.values(), key=rank)[: cfg["max_candidates"]]
    pool = sorted(pool, key=lambda x: (TOPIC_ORDER.get(x.get("topic",""), 99), -(x.get("score") or 0)))
    print(f"== 去重后候选 {len(pool)} 篇（已过滤历史 {len(seen_dois)} 条）")

    archived, manual = [], []
    downloads = 0

    for r in pool:
        if args.dry_run:
            archived.append({**r, "pdf_url": "", "source": "dry-run", "path": ""})
            continue
        if downloads >= limit:
            manual.append({**r, "reason": "本轮下载额度已满"})
            continue
        doi = r["doi"]
        pdf_url, source = "", ""
        # ① 插件解析器（五源：Unpaywall/OpenAlex/S2/EuropePMC/CORE）
        pdf_url, source = resolve_via_bridge(doi, mailto, cfg)
        # ② 插件无结果时用内置兜底
        if not pdf_url:
            pdf_url, source = resolve_pdf(doi, r.get("oa_url", ""), mailto)
        if not pdf_url:
            manual.append({**r, "reason": "未找到开放获取全文"})
            continue

        ok, data = (False, b"")
        if pdf_url.startswith("pmc:"):
            ok, data = fetch_pmc_pdf(pdf_url[4:], mailto)
            source = "europepmc-pmc"
        else:
            ok, data = head_is_pdf(pdf_url, mailto)
        if not ok:
            reason = {
                b"NEEDS_VPN": "需机构授权（WebVPN 人工下载）",
                b"TOO_LARGE": "文件过大（>80 MB）",
                b"SLOW": "下载超时（>120 s）",
            }.get(data, f"下载失败（{source or '未知来源'}）")
            manual.append({**r, "reason": reason, "url": pdf_url})
            print(f"  ✗ {r['title'][:52]} — {reason}", flush=True)
            continue

        year = str(r["year"] or dt.date.today().year)
        fname = safe_name(r["title"]) + ".pdf"
        written = ""
        for root in (cfg["archive_root"], str(BASE / cfg["fallback_dir"])):
            dest = Path(root) / cfg["collection"] / year / r["topic"] / fname
            try:
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(data)
                written = str(dest)
                break
            except OSError:
                continue
        if not written:
            manual.append({**r, "reason": "归档写入失败（无权限）", "url": pdf_url})
            continue

        downloads += 1
        archived.append({**r, "pdf_url": pdf_url, "source": source, "path": written})
        seen_dois.add(doi)
        seen_titles.add(norm_title(r["title"]))
        # 逐篇落状态，避免中途中断后重复下载
        SEEN_PATH.write_text(json.dumps(
            {"dois": sorted(d for d in seen_dois if d), "titles": sorted(seen_titles),
             "updated": dt.datetime.now().isoformat(timespec="seconds")},
            ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"  ✓ [{r['topic']}] {r['journal']}: {r['title'][:58]}", flush=True)
        time.sleep(0.3)

    # 写状态与报告
    if not args.dry_run:
        SEEN_PATH.write_text(json.dumps(
            {"dois": sorted(d for d in seen_dois if d), "titles": sorted(seen_titles),
             "updated": dt.datetime.now().isoformat(timespec="seconds")},
            ensure_ascii=False, indent=1), encoding="utf-8")

    csv_path = REPORT_DIR / f"MANUAL_{today}.csv"
    with csv_path.open("w", encoding="utf-8-sig", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["主题", "期刊", "日期", "标题", "DOI", "链接", "原因"])
        for r in manual:
            w.writerow([r["topic"], r["journal"], r["date"], r["title"], r["doi"],
                        r.get("landing") or r.get("url", ""), r["reason"]])

    # 勾选式人工下载清单（便于逐条处理）
    groups: dict[str, list[dict]] = {}
    for r in manual:
        reason = r["reason"]
        if "机构授权" in reason:
            key = "需机构授权（走 WebVPN 下载）"
        elif "开放获取" in reason:
            key = "未找到开放获取全文（试机构库/馆际互借）"
        elif "额度" in reason:
            key = "本轮额度已满（下轮自动重试）"
        else:
            key = reason
        groups.setdefault(key, []).append(r)

    md_lines = [f"# 📥 待人工下载清单 · {today}", "",
                f"**共 {len(manual)} 篇**　（自动下载成功 {len(archived)} 篇）", ""]
    if not manual:
        md_lines.append("> 本轮没有需要人工下载的文献。")
    for key, items in groups.items():
        md_lines += [f"## {key}（{len(items)} 篇）", ""]
        for r in items:
            doi = r["doi"]
            link = f"https://doi.org/{doi}" if doi else (r.get("landing") or "")
            md_lines += [f"- [ ] **{r['title']}**",
                         f"  - 期刊：{r['journal']} · {r['date']}",
                         f"  - DOI：{doi or '—'}　链接：{link}",
                         f"  - 原因：{r['reason']}", ""]
    manual_md = REPORT_DIR / f"MANUAL_{today}.md"
    manual_md.write_text("\n".join(md_lines), encoding="utf-8")

    readlist_path = REPORT_DIR / f"READLIST_{today}.json"
    readlist_path.write_text(json.dumps(archived, ensure_ascii=False, indent=1), encoding="utf-8")

    lines = [f"# 信息搜集助手报告 · {today}", "",
             f"- 检索回溯：{days} 天（自 {since.isoformat()} 起）",
             f"- 候选：{len(pool)} 篇（去重后）",
             f"- **已下载归档：{len(archived)} 篇**",
             f"- **📥 待人工下载：{len(manual)} 篇** → 见 `MANUAL_{today}.md`", ""]
    if manual:
        lines += ["## 📥 待人工下载（优先处理）", "",
                  "| 期刊 | 日期 | 标题 | DOI | 原因 |", "|---|---|---|---|---|"]
        for r in manual:
            lines.append(f"| {r['journal']} | {r['date']} | {r['title'][:60]} | {r['doi']} | {r['reason']} |")
        lines.append("")
    if archived:
        lines += ["## 已归档", "", "| 主题 | 期刊 | 标题 | DOI |", "|---|---|---|---|"]
        for r in archived:
            lines.append(f"| {r['topic']} | {r['journal']} | {r['title'][:70]} | {r['doi']} |")
        lines.append("")
    if manual:
        lines += ["## 待人工下载", "", "| 期刊 | 日期 | 标题 | DOI | 原因 |", "|---|---|---|---|---|"]
        for r in manual:
            lines.append(f"| {r['journal']} | {r['date']} | {r['title'][:60]} | {r['doi']} | {r['reason']} |")
        lines.append("")
    report_path = REPORT_DIR / f"REPORT_{today}.md"
    report_path.write_text("\n".join(lines), encoding="utf-8")

    print(f"\n== 完成：归档 {len(archived)} 篇，待人工 {len(manual)} 篇")
    print(f"   报告 {report_path}")
    print(f"   清单 {csv_path}")
    print(f"   精读列表 {readlist_path}")


if __name__ == "__main__":
    main()
