#!/usr/bin/env python3
"""
MacroRadar 13F ETL — 从 SEC EDGAR 抓取重点机构的 13F-HR 原始申报，自动生成 site/data/13f.json

数据流：
  data.sec.gov/submissions/CIK{10位}.json   → 最近两期 13F-HR（同一报告期有 13F-HR/A 修正案时取最新申报）
  www.sec.gov/Archives/.../index.json       → 定位信息表 XML（排除 primary_doc.xml，逐个校验根节点）
  infotable XML                              → 按 (CUSIP, put/call, SH/PRN) 聚合持股，对比上季输出：
                                               新建仓 / 清仓 / 大幅加减仓 Top 5 / 前五大重仓 / 规则化摘要

用法：
  python etl/fetch_13f.py                 # 抓取全部机构并写入 site/data/13f.json
  python etl/fetch_13f.py --only berkshire,duan   # 仅调试部分机构（不覆盖线上文件可由 --out 指定临时路径）

熔断：单家机构失败时沿用上一次 13f.json 中的记录；不足 12 家或无任何可用数据则以非零退出且不覆盖旧文件。
SEC 要求：User-Agent 必须包含可联系邮箱；请求间隔默认 0.25s（SEC 上限 10 次/秒）。
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import requests

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = ROOT / "site" / "data" / "13f.json"
CACHE_DIR = ROOT / "etl" / ".cache" / "sec"
TICKER_MAP_PATH = ROOT / "etl" / "data" / "cusip_ticker_map.json"
OPENFIGI_URL = "https://api.openfigi.com/v3/mapping"
CST = timezone(timedelta(hours=8))

SEC_UA = os.environ.get("SEC_USER_AGENT", "MacroRadar Research xhly92@gmail.com")
HEADERS = {
    "User-Agent": SEC_UA,
    "Accept-Encoding": "gzip, deflate",
    "Accept": "application/json, text/xml, */*",
}
MIN_INSTITUTIONS = 12
MIN_REQUEST_INTERVAL = float(os.environ.get("SEC_MIN_INTERVAL", "0.25"))

# 重点追踪机构（按 UI 展示顺序）
INSTITUTIONS: list[dict[str, str]] = [
    {"id": "berkshire", "name": "伯克希尔·哈撒韦 (Berkshire Hathaway)", "shortName": "伯克希尔 (Berkshire)", "cik": "0001067983"},
    {"id": "duan", "name": "段永平 (H&H International Investment)", "shortName": "段永平 (H&H)", "cik": "0001759760"},
    {"id": "bridgewater", "name": "桥水基金 (Bridgewater Associates)", "shortName": "桥水 (Bridgewater)", "cik": "0001350694"},
    {"id": "himalaya", "name": "喜马拉雅资本 (Himalaya Capital · 李录)", "shortName": "喜马拉雅 (李录)", "cik": "0001709323"},
    {"id": "hhlr", "name": "高瓴 HHLR Advisors", "shortName": "高瓴 HHLR", "cik": "0001762304"},
    {"id": "baupost", "name": "Baupost Group (Seth Klarman)", "shortName": "Baupost", "cik": "0001061768"},
    {"id": "duquesne", "name": "Duquesne 家族办公室 (Druckenmiller)", "shortName": "Duquesne", "cik": "0001536411"},
    {"id": "thirdpoint", "name": "Third Point LLC (Dan Loeb)", "shortName": "Third Point", "cik": "0001040273"},
    {"id": "viking", "name": "Viking Global Investors", "shortName": "Viking", "cik": "0001103804"},
    {"id": "lonepine", "name": "Lone Pine Capital", "shortName": "Lone Pine", "cik": "0001061165"},
    {"id": "tigerglobal", "name": "老虎环球管理 (Tiger Global)", "shortName": "老虎环球 (Tiger)", "cik": "0001167483"},
    {"id": "coatue", "name": "Coatue Management", "shortName": "Coatue", "cik": "0001135730"},
    {"id": "renaissance", "name": "文艺复兴科技 (Renaissance Technologies)", "shortName": "文艺复兴 (RenTech)", "cik": "0001037389"},
    {"id": "twosigma", "name": "Two Sigma Investments", "shortName": "Two Sigma", "cik": "0001179392"},
    {"id": "citadel", "name": "Citadel Advisors", "shortName": "Citadel", "cik": "0001423053"},
    {"id": "elliott", "name": "埃利奥特管理 (Elliott Investment Management)", "shortName": "Elliott", "cik": "0001791786"},
    {"id": "soros", "name": "索罗斯基金管理 (Soros Fund Management)", "shortName": "索罗斯 (Soros)", "cik": "0001029160"},
]

# OpenFIGI 免费接口对部分非美国注册地 CUSIP 返回 No identifier found，用人工核对的已知美股代码兜底
MANUAL_TICKERS: dict[str, str] = {
    "G25457105": "CRDO",   # Credo Technology Group
    "G8068L108": "SN",     # SharkNinja
    "G9572D103": "BULL",   # Webull
    "G66721104": "NCLH",   # Norwegian Cruise Line Holdings
    "G61188127": "LBTYA",  # Liberty Global Class A
    "G0750C108": "AXTA",   # Axalta Coating Systems
    "G4412G101": "HLF",    # Herbalife
    "G7997R103": "STX",    # Seagate Technology
    "N4732M103": "JBS",    # JBS N.V.
    "Y2573F102": "FLEX",   # Flex Ltd
    "G25508105": "CRH",    # CRH plc
    "G51502105": "JCI",    # Johnson Controls International
    "H1467J104": "CB",     # Chubb Limited
    "G54950103": "LIN",    # Linde plc
    "N3167Y103": "RACE",   # Ferrari N.V.
    "L8681T102": "SPOT",   # Spotify Technology S.A.
}
TICKER_RE = re.compile(r"^[A-Z][A-Z0-9.\-]{0,5}$")


def _has_letters(s: str) -> bool:
    return any(ch.isalpha() for ch in s)
ACRONYMS = {
    "IBM", "AT&T", "AI", "AMD", "ARM", "ASML", "BP", "BTC", "CVS", "ETF", "GE", "GM", "HP",
    "HSBC", "PDD", "S&P", "SAP", "TD", "TSMC", "UPS", "US", "USA", "ADR", "REIT", "LP",
    "NVIDIA", "II", "III", "IV", "KB", "NV", "SA", "AG", "SE",
}


# ==================== 网络与缓存 ====================
_last_request_at = 0.0
_session = requests.Session()


def _throttle() -> None:
    global _last_request_at
    wait = MIN_REQUEST_INTERVAL - (time.time() - _last_request_at)
    if wait > 0:
        time.sleep(wait)
    _last_request_at = time.time()


def http_get(url: str, timeout: int = 35, retries: int = 3, expect: str = "json") -> Any:
    last_err: Exception | None = None
    for attempt in range(retries):
        try:
            _throttle()
            resp = _session.get(url, headers=HEADERS, timeout=timeout)
            if resp.status_code != 200:
                raise RuntimeError(f"HTTP {resp.status_code} for {url}")
            ctype = resp.headers.get("Content-Type", "")
            text = resp.text
            if expect == "json":
                if "json" not in ctype and not text.lstrip().startswith(("{", "[")):
                    raise RuntimeError(f"non-JSON response from {url}: {text[:80]!r}")
                return resp.json()
            return text
        except Exception as exc:  # noqa: BLE001
            last_err = exc
            if attempt < retries - 1:
                time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"GET failed after {retries} attempts: {last_err}")


def cache_file(name: str) -> Path:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    return CACHE_DIR / name


def read_cache_json(name: str, ttl_hours: float | None = None) -> Any:
    path = cache_file(name)
    if not path.exists():
        return None
    if ttl_hours is not None and (time.time() - path.stat().st_mtime) > ttl_hours * 3600:
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return None


def write_cache_json(name: str, data: Any) -> None:
    path = cache_file(name)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)


# ==================== CUSIP → 股票代码（OpenFIGI） ====================
def load_ticker_map() -> dict[str, str]:
    if not TICKER_MAP_PATH.exists():
        return {}
    try:
        raw = json.loads(TICKER_MAP_PATH.read_text(encoding="utf-8"))
        return {str(k).upper(): str(v).strip() for k, v in raw.items() if v}
    except Exception:  # noqa: BLE001
        return {}


def save_ticker_map(mapping: dict[str, str]) -> None:
    TICKER_MAP_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp = TICKER_MAP_PATH.with_name(TICKER_MAP_PATH.name + ".tmp")
    tmp.write_text(json.dumps(dict(sorted(mapping.items())), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, TICKER_MAP_PATH)


def _clean_ticker(raw: str | None) -> str:
    tick = (raw or "").strip().rstrip("*").strip()
    if not tick:
        return ""
    return tick.replace("/", ".").upper()


def _pick_ticker(entries: list[dict[str, Any]] | None) -> str:
    """选择最像美股主上市代码的 ticker：优先 exchCode=US；其次带 '*' 的美股代码；最后短代码（排除债券描述）。"""
    entries = entries or []
    for e in entries:
        if e.get("exchCode") == "US":
            tick = _clean_ticker(e.get("ticker"))
            if tick and TICKER_RE.fullmatch(tick):
                return tick
    starred: list[str] = []
    for e in entries:
        raw = (e.get("ticker") or "").strip()
        if raw.endswith("*"):
            tick = _clean_ticker(raw)
            if TICKER_RE.fullmatch(tick) and tick not in starred:
                starred.append(tick)
    if starred:
        return starred[0]
    for e in entries:
        if e.get("marketSector") not in (None, "", "Equity"):
            continue
        tick = _clean_ticker(e.get("ticker"))
        if TICKER_RE.fullmatch(tick) and _has_letters(tick):
            return tick
    return ""


def resolve_tickers(cusips: list[str]) -> dict[str, str]:
    """批量查 OpenFIGI 并合并进持久化映射表；仅查询未知 CUSIP（无 Key 时 10 条/请求、25 请求/分钟）。"""
    mapping = load_ticker_map()
    changed = False
    for c, t in MANUAL_TICKERS.items():
        if mapping.get(c) != t:
            mapping[c] = t
            changed = True
    missing: list[str] = []
    for c in cusips:
        cc = (c or "").upper()
        if cc and cc not in mapping and cc not in missing:
            missing.append(cc)
    if missing:
        last_err: Exception | None = None
        for start in range(0, len(missing), 10):
            batch = missing[start:start + 10]
            payload = [{"idType": "ID_CUSIP", "idValue": c} for c in batch]
            for attempt in range(3):
                try:
                    _throttle()
                    resp = _session.post(
                        OPENFIGI_URL, json=payload, timeout=40,
                        headers={"User-Agent": SEC_UA, "Content-Type": "application/json"},
                    )
                    if resp.status_code == 429:
                        time.sleep(8 + attempt * 5)
                        continue
                    if resp.status_code != 200:
                        raise RuntimeError(f"OpenFIGI HTTP {resp.status_code}: {resp.text[:120]}")
                    results = resp.json()
                    for c, item in zip(batch, results):
                        tick = _pick_ticker(item.get("data") if isinstance(item, dict) else None)
                        if tick:
                            mapping[c] = tick
                            changed = True
                    last_err = None
                    break
                except Exception as exc:  # noqa: BLE001
                    last_err = exc
                    time.sleep(2 + attempt * 3)
            if last_err is not None:
                print(f"[warn] OpenFIGI 批量映射失败（{len(batch)} 个 CUSIP）：{last_err}", file=sys.stderr)
            if start + 10 < len(missing):
                time.sleep(2.6)  # ≤ 25 请求/分钟
    if changed:
        save_ticker_map(mapping)
    hit = sum(1 for c in cusips if mapping.get((c or "").upper()))
    print(f"[ticker] CUSIP→Ticker 已解析 {hit}/{len(cusips)}（缓存 {TICKER_MAP_PATH.relative_to(ROOT)}）")
    return mapping


# ==================== EDGAR 读取 ====================
def get_periods(cik: str, count: int = 2) -> list[dict[str, str]]:
    """返回最近 `count` 个报告期的 13F-HR（含修正案取最新申报）。"""
    subs = read_cache_json(f"submissions_{cik}.json", ttl_hours=6)
    if subs is None:
        subs = http_get(f"https://data.sec.gov/submissions/CIK{cik}.json", expect="json")
        write_cache_json(f"submissions_{cik}.json", subs)
    rec = subs.get("filings", {}).get("recent", {})
    forms = rec.get("form", [])
    by_period: dict[str, tuple[tuple, dict[str, str]]] = {}
    for i, form in enumerate(forms):
        if form not in ("13F-HR", "13F-HR/A"):
            continue
        report_date = rec["reportDate"][i]
        if not report_date:
            continue
        filed_date = rec["filingDate"][i]
        acc = rec["accessionNumber"][i]
        # 同一报告期优先：申报日期更新者；同日则优先 13F-HR/A
        rank = (filed_date, 1 if form.endswith("/A") else 0, acc)
        if report_date not in by_period or rank > by_period[report_date][0]:
            by_period[report_date] = (rank, {
                "reportDate": report_date, "filedDate": filed_date,
                "accession": acc, "form": form,
            })
    periods = sorted((v[1] for v in by_period.values()), key=lambda x: x["reportDate"], reverse=True)
    if len(periods) < count:
        raise RuntimeError(f"CIK {cik} 13F 报告期不足 {count} 期（找到 {len(periods)}）")
    return periods[:count]


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _child(elem: ET.Element, name: str) -> ET.Element | None:
    for ch in list(elem):
        if _local(ch.tag) == name:
            return ch
    return None


def _text(elem: ET.Element | None, name: str) -> str:
    if elem is None:
        return ""
    node = _child(elem, name)
    if node is None or node.text is None:
        return ""
    return node.text.strip()


def parse_infotable(xml_text: str) -> list[dict[str, Any]]:
    """解析 13F infotable XML，返回逐行持仓（未聚合）。"""
    body = re.sub(r"^\s*<\?xml[^>]*\?>", "", xml_text, count=1)
    root = ET.fromstring(body.encode("utf-8"))
    nodes = [el for el in root.iter() if _local(el.tag) == "infoTable"]
    if not nodes and _local(root.tag) == "infoTable":
        nodes = [root]
    rows: list[dict[str, Any]] = []
    for el in nodes:
        issuer = _text(el, "nameOfIssuer")
        cusip = _text(el, "cusip").upper()
        if not issuer or not cusip:
            continue
        try:
            value = float(_text(el, "value").replace(",", "") or 0)
        except ValueError:
            value = 0.0
        shrs = _child(el, "shrsOrPrnAmt")
        shares = 0.0
        share_type = "SH"
        if shrs is not None:
            try:
                shares = float(_text(shrs, "sshPrnamt").replace(",", "") or 0)
            except ValueError:
                shares = 0.0
            share_type = (_text(shrs, "sshPrnamtType") or "SH").upper()
        put = _text(el, "putCall")
        if put:
            put = "Call" if put.lower().startswith("c") else "Put"
        rows.append({
            "issuer": issuer,
            "title": _text(el, "titleOfClass"),
            "cusip": cusip,
            "value": value,
            "shares": shares,
            "shareType": share_type,
            "putCall": put,
        })
    return rows


def aggregate_rows(rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """按 (cusip, putCall, shareType) 聚合同一证券的多条申报行。"""
    agg: dict[str, dict[str, Any]] = {}
    for r in rows:
        put = r.get("putCall") or ""
        share_type = "PRN" if r.get("shareType") == "PRN" else "SH"
        key = f"{r['cusip']}|{put or 'STK'}|{share_type}"
        if key not in agg:
            agg[key] = {
                "issuer": r["issuer"], "cusip": r["cusip"], "title": r.get("title", ""),
                "putCall": put, "shareType": share_type,
                "value": 0.0, "shares": 0.0,
            }
        agg[key]["value"] += float(r.get("value") or 0)
        agg[key]["shares"] += float(r.get("shares") or 0)
    # 清理 value=0 且 shares=0 的空行
    return {k: v for k, v in agg.items() if v["value"] > 0 or v["shares"] > 0}


def normalize_units(holdings: dict[str, dict[str, Any]]) -> float:
    """部分申报仍以千美元填报 value（2023 新规前口径），按 value/ shares 的典型股价量级识别并换算为美元。"""
    ratios = sorted(
        h["value"] / h["shares"]
        for h in holdings.values()
        if h.get("shareType") == "SH" and h.get("shares", 0) > 0 and h.get("value", 0) > 0
    )
    if len(ratios) >= 3:
        p60 = ratios[int(len(ratios) * 0.6)]
        if p60 < 2.0:
            for h in holdings.values():
                h["value"] = float(h["value"]) * 1000.0
            return 1000.0
    return 1.0


def get_holdings(cik: str, accession: str) -> dict[str, Any]:
    """获取某份 13F 申报的聚合持仓及合计市值（已统一为美元口径）。"""
    cache_name = f"holdings_{accession}.json"
    cached = read_cache_json(cache_name)
    if cached is not None:
        rows = cached["rows"]
        normalize_units(rows)
        total = sum(h["value"] for h in rows.values())
        return {"rows": rows, "total": total}

    acc_nodash = accession.replace("-", "")
    base = f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{acc_nodash}"
    index = read_cache_json(f"index_{accession}.json", ttl_hours=24 * 7)
    if index is None:
        index = http_get(f"{base}/index.json", expect="json")
        write_cache_json(f"index_{accession}.json", index)
    names = [it.get("name", "") for it in index.get("directory", {}).get("item", [])]

    def priority(name: str) -> tuple:
        low = name.lower()
        preferred = 0 if ("infotable" in low or "information" in low or "table" in low or "13f" in low) else 1
        numeric = 0 if re.match(r"^\d+\.xml$", low) else 1
        return (preferred, numeric, len(low))

    candidates = sorted(
        [n for n in names if n.lower().endswith(".xml") and n.lower() != "primary_doc.xml"],
        key=priority,
    )
    last_err: Exception | None = None
    for name in candidates[:4]:
        try:
            xml_text = http_get(f"{base}/{name}", expect="text")
            # 部分申报使用带前缀命名空间（如 <ns1:infoTable>），不能只查无前缀字符串
            if not re.search(r"<(?:[A-Za-z0-9_]+:)?(?:infoTable|informationTable)[\s>]", xml_text):
                continue
            rows = parse_infotable(xml_text)
            if not rows:
                continue
            holdings = aggregate_rows(rows)
            if not holdings:
                continue
            normalize_units(holdings)
            total = sum(h["value"] for h in holdings.values())
            payload = {"sourceFile": name, "rows": holdings, "total": total}
            write_cache_json(cache_name, payload)
            return {"rows": holdings, "total": total}
        except Exception as exc:  # noqa: BLE001
            last_err = exc
            continue
    raise RuntimeError(f"未找到可解析的 infotable XML（accession {accession}）: {last_err}")


# ==================== 计算与格式化 ====================
def pretty_issuer(name: str) -> str:
    s = re.sub(r"\s+", " ", name or "").strip()
    if not s:
        return ""
    letters = [c for c in s if c.isalpha()]
    if letters and s == s.upper():
        parts = s.split(" ")
        out = []
        for p in parts:
            bare = p.strip(".,()")
            if bare in ACRONYMS or "/" in p or any(ch.isdigit() for ch in p):
                out.append(p)
            elif "-" in p:
                out.append("-".join(x.capitalize() for x in p.split("-")))
            else:
                out.append(p.capitalize())
        s = " ".join(out).replace("Llc", "LLC")
    return s


def clean_issuer_for_display(name: str) -> str:
    """去掉常见法律后缀，保留简洁的公司名（仅用于摘要文案）。"""
    s = pretty_issuer(name)
    suffix = r"(Inc|Incorporated|Corp|Corporation|Ltd|Limited|PLC|LLC|Co|Company|Holdings|Holding|Hldg|Hldgs|Group|N\.V\.|NV|S\.A\.|SA|AG|SE|Trust|Class\s+[A-Z]|Com|Ord|ADR|The|Del|New|Md|Pa|Va|Mass)"
    s = re.sub(r"\b" + suffix + r"\b\.?", "", s, flags=re.I)
    s = re.sub(r"\s+", " ", s).strip(" ,.-")
    return s or pretty_issuer(name)


def type_label(row: dict[str, Any]) -> str:
    put = row.get("putCall") or ""
    if put in ("Call", "Put"):
        return f"{put}期权"
    if row.get("shareType") == "PRN":
        return "债/本金"
    return "正股"


def fmt_money(value: float) -> str:
    v = float(value or 0)
    if v >= 1e9:
        return f"${v / 1e9:.1f}B"
    if v >= 1e6:
        return f"${v / 1e6:.0f}M"
    return f"${v:,.0f}"


def fmt_weight(w: float) -> str:
    if w >= 0.005:
        return f"{w:.2f}%"
    return "<0.01%"


def weight_of(value: float, total: float) -> float:
    return (float(value) / total * 100.0) if total > 0 else 0.0


def quarter_label(report_date: str) -> str:
    dt = datetime.strptime(report_date, "%Y-%m-%d")
    return f"{dt.year}Q{(dt.month - 1) // 3 + 1}"


def _row_out(key: str, h: dict[str, Any], total: float, phase: str) -> dict[str, Any]:
    issuer = pretty_issuer(h["issuer"])
    return {
        "id": key,
        "issuer": issuer,
        "cusip": h["cusip"],
        "type": type_label(h),
        "putCall": h.get("putCall") or "",
        "shares": int(round(h["shares"])),
        "value": int(round(h["value"])),
        "valueLabel": fmt_money(h["value"]),
        "weight": fmt_weight(weight_of(h["value"], total)),
        "weightPct": round(weight_of(h["value"], total), 3),
    }


def build_institution(cfg: dict[str, str], cur: dict[str, Any], prev: dict[str, Any],
                      cur_meta: dict[str, str], prev_meta: dict[str, str]) -> dict[str, Any]:
    cur_rows, prev_rows = cur["rows"], prev["rows"]
    total_cur, total_prev = float(cur["total"]), float(prev["total"])

    cur_keys, prev_keys = set(cur_rows), set(prev_rows)
    new_keys = cur_keys - prev_keys
    exit_keys = prev_keys - cur_keys
    common_keys = cur_keys & prev_keys

    # 新建仓（按本期市值降序 Top 5）
    new_sorted = sorted(new_keys, key=lambda k: cur_rows[k]["value"], reverse=True)
    new_buys = []
    for k in new_sorted[:5]:
        h = cur_rows[k]
        row = _row_out(k, h, total_cur, "new")
        row.update({"change": "新建仓", "action": "新建仓"})
        new_buys.append(row)
    # 新建仓里特别大的（>=2% 仓位）最多再补 1 只，避免漏掉重要新仓
    if len(new_sorted) > 5:
        for k in new_sorted[5:]:
            h = cur_rows[k]
            if weight_of(h["value"], total_cur) >= 2.0 and len(new_buys) < 6:
                row = _row_out(k, h, total_cur, "new")
                row.update({"change": "新建仓", "action": "新建仓"})
                new_buys.append(row)

    # 清仓（按上季市值降序 Top 5）
    exit_sorted = sorted(exit_keys, key=lambda k: prev_rows[k]["value"], reverse=True)
    exits = []
    for k in exit_sorted[:5]:
        h = prev_rows[k]
        row = _row_out(k, h, total_prev, "exit")
        row.update({"change": "-100%", "action": "清仓", "weight": fmt_weight(weight_of(h["value"], total_prev))})
        exits.append(row)

    # 大幅加减仓 Top 5：优先选择仓位有意义的持仓（上季或本期权重 ≥0.10%），按股数变动百分比排序
    candidates = []
    for k in common_keys:
        c, p = cur_rows[k], prev_rows[k]
        if p["shares"] <= 0 or c["shares"] <= 0:
            continue
        pct = (c["shares"] - p["shares"]) / p["shares"] * 100.0
        if abs(pct) < 0.05:
            continue
        wc, wp = weight_of(c["value"], total_cur), weight_of(p["value"], total_prev)
        candidates.append({"key": k, "pct": pct, "wc": wc, "wp": wp})
    candidates.sort(key=lambda x: abs(x["pct"]), reverse=True)
    meaningful = [x for x in candidates if max(x["wc"], x["wp"]) >= 0.10]
    low = [x for x in candidates if max(x["wc"], x["wp"]) >= 0.02]
    chosen = meaningful[:5]
    if len(chosen) < 5:
        chosen += [x for x in low if x["key"] not in {c["key"] for c in chosen}][: 5 - len(chosen)]
    if len(chosen) < 5:
        chosen += [x for x in candidates if x["key"] not in {c["key"] for c in chosen}][: 5 - len(chosen)]
    top_moves = []
    for x in chosen[:5]:
        k = x["key"]
        c = cur_rows[k]
        row = _row_out(k, c, total_cur, "move")
        row.update({
            "change": f"{x['pct']:+.1f}%",
            "changePct": round(x["pct"], 2),
            "action": "增持" if x["pct"] > 0 else "减持",
            "prevShares": int(round(prev_rows[k]["shares"])),
            "shareDelta": int(round(c["shares"] - prev_rows[k]["shares"])),
        })
        top_moves.append(row)

    # 前五大重仓
    top_keys = sorted(cur_keys, key=lambda k: cur_rows[k]["value"], reverse=True)[:5]
    top_holdings = []
    for rank, k in enumerate(top_keys, 1):
        h = cur_rows[k]
        row = _row_out(k, h, total_cur, "top")
        row.update({"rank": rank})
        top_holdings.append(row)

    aum_chg = ((total_cur / total_prev) - 1.0) * 100.0 if total_prev > 0 else None
    quarter = quarter_label(cur_meta["reportDate"])
    move_txt = ""
    if top_moves:
        movers = "、".join(
            f"{clean_issuer_for_display(x['issuer'])} {x['changePct']:+.1f}%" for x in top_moves[:3]
        )
        move_txt = f"主要调仓：{movers}。"
    buy_txt = ""
    if new_buys:
        buy_txt = "新建仓靠前：" + "、".join(clean_issuer_for_display(b["issuer"]) for b in new_buys[:3]) + "。"
    aum_chg_txt = f"较上季 {aum_chg:+.1f}%" if aum_chg is not None else "上季无可比数据"
    summary = (
        f"{quarter} 季报：披露美股多头总市值 {fmt_money(total_cur)}（{aum_chg_txt}），共 {len(cur_keys)} 项持仓；"
        f"新建仓 {len(new_keys)} 项、清仓 {len(exit_keys)} 项。{buy_txt}{move_txt}"
    ).strip()

    acc_nodash = cur_meta["accession"].replace("-", "")
    source_url = f"https://www.sec.gov/Archives/edgar/data/{int(cfg['cik'])}/{acc_nodash}/{cur_meta['accession']}-index.htm"
    return {
        "id": cfg["id"],
        "name": cfg["name"],
        "shortName": cfg["shortName"],
        "cik": cfg["cik"],
        "quarter": quarter,
        "reportDate": cur_meta["reportDate"],
        "filedDate": cur_meta["filedDate"],
        "filingForm": cur_meta["form"],
        "accession": cur_meta["accession"],
        "prevReportDate": prev_meta["reportDate"],
        "prevFiledDate": prev_meta["filedDate"],
        "aumValue": int(round(total_cur)),
        "aum": fmt_money(total_cur),
        "aumChangePct": round(aum_chg, 1) if aum_chg is not None else None,
        "holdingsCount": len(cur_keys),
        "newCount": len(new_keys),
        "exitCount": len(exit_keys),
        "summary": summary,
        "sourceUrl": source_url,
        "newBuys": new_buys,
        "exits": exits,
        "topMoves": top_moves,
        "topHoldings": top_holdings,
        "stale": False,
    }


# ==================== 主流程 ====================
def load_previous(out_path: Path) -> dict[str, dict[str, Any]]:
    if not out_path.exists():
        return {}
    try:
        data = json.loads(out_path.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {}
    if data.get("meta", {}).get("mode") != "live":
        return {}
    return data.get("institutions", {}) or {}


def atomic_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def run(out_path: Path, only: list[str] | None = None) -> int:
    previous = load_previous(out_path)
    targets = [c for c in INSTITUTIONS if not only or c["id"] in only]
    results: dict[str, dict[str, Any]] = {}
    errors: dict[str, str] = {}

    for idx, cfg in enumerate(targets, 1):
        iid = cfg["id"]
        try:
            p1, p2 = get_periods(cfg["cik"], 2)
            cur = get_holdings(cfg["cik"], p1["accession"])
            prev = get_holdings(cfg["cik"], p2["accession"])
            item = build_institution(cfg, cur, prev, p1, p2)
            results[iid] = item
            print(f"[ok]   {idx:>2}/{len(targets)} {iid:<12} {item['quarter']} AUM={item['aum']:>8} "
                  f"chg={item['aumChangePct'] if item['aumChangePct'] is not None else '—':>6} "
                  f"new={item['newCount']:<3} exit={item['exitCount']:<3} moves={len(item['topMoves'])}")
        except Exception as exc:  # noqa: BLE001
            errors[iid] = f"{type(exc).__name__}: {exc}"
            if iid in previous:
                old = dict(previous[iid])
                old["stale"] = True
                results[iid] = old
                print(f"[warn] {iid:<12} 抓取失败，沿用上次记录（{old.get('reportDate')}）：{errors[iid]}", file=sys.stderr)
            else:
                print(f"[fail] {iid:<12} 抓取失败且无历史记录：{errors[iid]}", file=sys.stderr)

    # 保持展示顺序
    ordered = {c["id"]: results[c["id"]] for c in INSTITUTIONS if c["id"] in results}
    required = 1 if only else MIN_INSTITUTIONS
    if len(ordered) < required:
        print(f"[error] 可用机构仅 {len(ordered)} 家（<{required}），放弃写入以保留上一次 13f.json。", file=sys.stderr)
        return 1

    # 展示列表补充股票代码（CUSIP → Ticker，OpenFIGI；结果持久化到 etl/data/cusip_ticker_map.json）
    needed: list[str] = []
    for v in ordered.values():
        for field in ("newBuys", "exits", "topMoves", "topHoldings"):
            for it in v.get(field) or []:
                if it.get("type") == "债/本金":
                    continue
                cusip = (it.get("cusip") or "").upper()
                if cusip and cusip not in needed:
                    needed.append(cusip)
    ticker_map = resolve_tickers(needed)
    for v in ordered.values():
        for field in ("newBuys", "exits", "topMoves", "topHoldings"):
            for it in v.get(field) or []:
                if it.get("type") == "债/本金":
                    it["ticker"] = ""
                else:
                    it["ticker"] = ticker_map.get((it.get("cusip") or "").upper(), "")

    now = datetime.now(CST)
    report_periods = [v["reportDate"] for v in ordered.values() if v.get("reportDate")]
    meta = {
        "mode": "live",
        "version": "2.0.0",
        "generatedAt": now.isoformat(timespec="seconds"),
        "updatedLabel": now.strftime("%Y-%m-%d %H:%M"),
        "source": "SEC EDGAR 13F-HR (data.sec.gov)",
        "reportPeriod": max(report_periods) if report_periods else "",
        "filedThrough": max((v.get("filedDate", "") for v in ordered.values()), default=""),
        "institutionsCount": len(ordered),
        "universeCount": len(INSTITUTIONS),
        "failed": sorted(errors.keys()),
        "disclaimer": "13F 仅披露美股多头与部分期权，存在最高 45 天滞后，不含空头及非美资产；数据按 SEC 原始申报自动汇总，不构成任何投资建议。",
    }
    payload = {"meta": meta, "institutions": ordered}
    atomic_write(out_path, json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
    print(f"[done] 已写入 {out_path}（{len(ordered)} 家机构，失败沿用 {len(errors)} 家，生成于 {meta['updatedLabel']}）")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="MacroRadar 13F ETL (SEC EDGAR)")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT, help="输出 13f.json 路径")
    parser.add_argument("--only", type=str, default="", help="仅处理指定机构 id（逗号分隔，调试用）")
    args = parser.parse_args(argv)
    only = [s.strip() for s in args.only.split(",") if s.strip()] or None
    return run(args.out.resolve(), only)


if __name__ == "__main__":
    sys.exit(main())
