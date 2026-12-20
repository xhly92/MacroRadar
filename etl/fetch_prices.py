#!/usr/bin/env python3
"""
MacroRadar 价格数据 ETL — 抓取标普 500 ETF（SPY）、等权 ETF（RSP）与 11 个 SPDR 行业 ETF 日线，
计算 200 日均线、均线斜率、板块广度与等权/市值加权相对强弱，输出 site/data/prices.json。

数据源：Yahoo Finance Chart API（免费、无需 Key）；若失败则尝试 Stooq 公开 CSV。
设计要点：
  * 任一标的风险降级：失败时沿用上一次 prices.json 中该标的/字段的数据，并在 meta.failed 记录；
  * 首次运行若核心标的 SPY 失败则非零退出，不写半成品；
  * 写入前先写 .tmp 再原子替换。
"""
from __future__ import annotations

import argparse
import io
import json
import os
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pandas as pd
import requests

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = ROOT / "site" / "data"
CST = timezone(timedelta(hours=8))

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Accept": "application/json,text/csv,*/*",
}

SECTOR_ETFS = [
    ("XLB", "材料"), ("XLC", "通信服务"), ("XLE", "能源"), ("XLF", "金融"),
    ("XLI", "工业"), ("XLK", "科技"), ("XLP", "必需消费"), ("XLRE", "房地产"),
    ("XLU", "公用事业"), ("XLV", "医疗保健"), ("XLY", "可选消费"),
]
ALL_SYMBOLS = ["SPY", "RSP"] + [t for t, _ in SECTOR_ETFS]

YAHOO_HOSTS = ["query1.finance.yahoo.com", "query2.finance.yahoo.com"]


def atomic_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def fetch_yahoo(symbol: str, range_: str = "20y") -> pd.Series:
    """返回按交易日升序的收盘价 Series（索引为 date）。"""
    errors: list[str] = []
    for host in YAHOO_HOSTS:
        url = f"https://{host}/v8/finance/chart/{symbol}"
        try:
            r = requests.get(
                url, params={"range": range_, "interval": "1d", "includePrePost": "false"},
                headers=HEADERS, timeout=25,
            )
            if r.status_code != 200:
                raise RuntimeError(f"HTTP {r.status_code}")
            js = r.json()
            res = (js.get("chart") or {}).get("result") or []
            if not res:
                raise RuntimeError(f"empty result: {str(js)[:120]}")
            res = res[0]
            ts = res.get("timestamp") or []
            ind = res.get("indicators") or {}
            adj = (ind.get("adjclose") or [{}])[0].get("adjclose")
            close = ((ind.get("quote") or [{}])[0].get("close"))
            vals = adj if adj else close
            if not ts or not vals:
                raise RuntimeError("no timestamps/closes")
            idx = pd.to_datetime(ts, unit="s", utc=True).tz_convert("America/New_York").normalize().tz_localize(None)
            s = pd.Series([float(v) if v is not None else float("nan") for v in vals], index=idx, name=symbol)
            s = s[~s.index.duplicated(keep="last")].dropna().sort_index()
            if len(s) < 220:
                raise RuntimeError(f"history too short ({len(s)} rows)")
            return s
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{host}: {exc}")
    raise RuntimeError(f"Yahoo fetch failed for {symbol}: {'; '.join(errors)}")


def fetch_stooq(symbol: str) -> pd.Series:
    """Stooq 兜底（部分网络环境会返回 JS 挑战页，失败时由调用方降级）。"""
    url = "https://stooq.com/q/d/l/"
    r = requests.get(url, params={"s": f"{symbol.lower()}.us", "i": "d"}, headers=HEADERS, timeout=25)
    if r.status_code != 200 or "<html" in r.text[:200].lower():
        raise RuntimeError(f"Stooq HTTP {r.status_code} or challenge page")
    df = pd.read_csv(io.StringIO(r.text))
    if "Close" not in df.columns or len(df) < 220:
        raise RuntimeError("Stooq unexpected CSV")
    s = pd.Series(pd.to_numeric(df["Close"], errors="coerce").values,
                  index=pd.to_datetime(df["Date"], errors="coerce"), name=symbol).dropna()
    s = s[~s.index.duplicated(keep="last")].sort_index()
    return s


def monthly_last(s: pd.Series, n: int = 12) -> tuple[list[str], list[float]]:
    try:
        m = s.resample("ME").last().dropna()
    except ValueError:
        m = s.resample("M").last().dropna()
    m = m.tail(n)
    labels = [d.strftime("%Y-%m") for d in m.index]
    return labels, [round(float(v), 4) for v in m.values]


def monthly_history(s: pd.Series, years: int = 20, digits: int = 4) -> dict[str, list]:
    """月末采样，保留最近 years 年，用于面板的长期走势与历史分位。"""
    try:
        m = s.resample("ME").last().dropna()
    except ValueError:
        m = s.resample("M").last().dropna()
    if len(m):
        m = m[m.index >= m.index[-1] - pd.DateOffset(years=years)]
    return {
        "labels": [d.strftime("%Y-%m") for d in m.index],
        "values": [round(float(v), digits) for v in m.values],
    }


def build_prices(series: dict[str, pd.Series]) -> dict[str, Any]:
    spy = series["SPY"]
    rsp = series["RSP"]

    # ---- SPY / 标普 500 趋势 ----
    spy_close = float(spy.iloc[-1])
    spy_sma = spy.rolling(200).mean()
    spy_sma200 = float(spy_sma.iloc[-1])
    spy_sma_prev = float(spy_sma.iloc[-21])
    spy_pct = (spy_close / spy_sma200 - 1.0) * 100.0
    spy_slope = (spy_sma200 / spy_sma_prev - 1.0) * 100.0
    s_labels, s_vals = monthly_last(spy, 12)
    spy_dev = (spy / spy.rolling(200).mean() - 1.0) * 100.0
    spy_dev_hist = monthly_history(spy_dev.dropna(), 20, 2)

    # ---- 11 个行业 ETF：当前广度 + 近 12 个月月末广度 ----
    # 以 SPY 交易日为基准对齐各行业（最多前向填充 2 个交易日）
    sectors: list[dict[str, Any]] = []
    aligned: dict[str, pd.Series] = {}
    for ticker, name in SECTOR_ETFS:
        sec = series.get(ticker)
        if sec is None:
            continue
        aligned[ticker] = sec.reindex(spy.index, method="ffill", limit=2)
    for ticker, name in SECTOR_ETFS:
        if ticker not in aligned:
            continue
        px = aligned[ticker].dropna()
        sma = px.rolling(200).mean()
        if len(px) < 200:
            continue
        close = float(px.iloc[-1])
        ma = float(sma.iloc[-1])
        ret3m = (close / float(px.iloc[-64]) - 1.0) * 100.0 if len(px) > 64 else 0.0
        sectors.append({
            "ticker": ticker, "name": name, "above": bool(close > ma),
            "close": round(close, 2), "sma200": round(ma, 2),
            "pctVsSma200": round((close / ma - 1.0) * 100.0, 2),
            "ret3mPct": round(ret3m, 2),
        })

    # 历史广度：20 年月末，统计各行业 ETF 当日收盘是否在自身 200 日均线上方。
    # 只保留全部 11 个行业都有 200 日均线的月份（XLC 2018 年上市，历史相应从 2019 年起）。
    if aligned:
        px_frame = pd.DataFrame(aligned).reindex(spy.index)
        ma_frame = px_frame.rolling(200, min_periods=200).mean()
        above = px_frame > ma_frame
        all_ma = ma_frame.notna().all(axis=1)
        cnt_series = above.sum(axis=1).where(all_ma).dropna()
        breadth_hist = monthly_history(cnt_series, 20, 0)
        breadth_hist = {"labels": breadth_hist["labels"], "values": [int(v) for v in breadth_hist["values"]]}
    else:
        breadth_hist = {"labels": [], "values": []}
    breadth_labels = breadth_hist["labels"][-12:]
    breadth_series = breadth_hist["values"][-12:]

    # ---- 等权 vs 市值加权（RSP / SPY 近 3 个月相对表现） ----
    rsp = rsp.reindex(spy.index, method="ffill", limit=2)
    n = min(len(spy), len(rsp.dropna()))
    spy_a = spy.tail(n)
    rsp_a = rsp.tail(n)
    spy_ret3m = (float(spy_a.iloc[-1]) / float(spy_a.iloc[-64]) - 1.0) * 100.0
    rsp_ret3m = (float(rsp_a.dropna().iloc[-1]) / float(rsp_a.dropna().iloc[-64]) - 1.0) * 100.0
    ratio = (rsp_a / spy_a).dropna()
    r_labels, _ = monthly_last(ratio, 12)
    try:
        ratio_m = ratio.resample("ME").last().dropna().tail(12)
    except ValueError:
        ratio_m = ratio.resample("M").last().dropna().tail(12)
    base = float(ratio_m.iloc[0]) if len(ratio_m) else 1.0
    ratio_series = [round(float(v / base * 100.0), 2) for v in ratio_m.values]
    rel3m = (ratio / ratio.shift(63) - 1.0) * 100.0
    eq_hist = monthly_history(rel3m.dropna(), 20, 2)

    return {
        "meta": {
            "mode": "live",
            "source": "Yahoo Finance Chart API（ETF 复权日线；Stooq 兜底）",
            "updatedLabel": spy.index[-1].strftime("%Y-%m-%d"),
        },
        "spy": {
            "close": round(spy_close, 2),
            "asOf": spy.index[-1].strftime("%Y-%m-%d"),
            "sma200": round(spy_sma200, 2),
            "pctVsSma200": round(spy_pct, 2),
            "smaSlope20dPct": round(spy_slope, 2),
            "series": s_vals,
            "labels": s_labels,
            "pctVsSma200History": spy_dev_hist,
        },
        "breadth": {
            "count": sum(1 for s in sectors if s["above"]),
            "total": len(sectors),
            "sectors": sectors,
            "series": breadth_series,
            "labels": breadth_labels,
            "history": breadth_hist,
        },
        "equalWeight": {
            "rspRet3mPct": round(rsp_ret3m, 2),
            "spyRet3mPct": round(spy_ret3m, 2),
            "rel3mPp": round(rsp_ret3m - spy_ret3m, 2),
            "series": ratio_series,
            "labels": r_labels,
            "rel3mHistory": eq_hist,
        },
    }


def run(out_dir: Path) -> int:
    out_path = out_dir / "prices.json"
    previous: dict[str, Any] = {}
    if out_path.exists():
        try:
            previous = json.loads(out_path.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            previous = {}

    raw_series: dict[str, pd.Series] = {}
    failed: list[str] = []
    for sym in ALL_SYMBOLS:
        try:
            raw_series[sym] = fetch_yahoo(sym)
            print(f"[ok]   {sym:<5} rows={len(raw_series[sym]):<4} last={raw_series[sym].index[-1].date()} close={raw_series[sym].iloc[-1]:.2f}")
        except Exception as exc:  # noqa: BLE001
            # 尝试 Stooq 兜底
            try:
                raw_series[sym] = fetch_stooq(sym)
                print(f"[ok]   {sym:<5} (Stooq fallback) rows={len(raw_series[sym])}")
            except Exception as exc2:  # noqa: BLE001
                failed.append(sym)
                print(f"[warn] {sym:<5} 抓取失败：{exc} / {exc2}", file=sys.stderr)
        time.sleep(0.25)

    if "SPY" not in raw_series or "RSP" not in raw_series or len([k for k in raw_series if k not in ("SPY", "RSP")]) < 8:
        if previous and previous.get("spy") and previous.get("breadth"):
            print("[warn] 价格数据源大面积失败，保留上一次 prices.json 不覆盖。", file=sys.stderr)
            return 0
        print(f"[error] 价格数据不足（失败 {failed}），且无历史缓存，放弃写入。", file=sys.stderr)
        return 1

    data = build_prices(raw_series)
    now = datetime.now(CST)
    data["meta"].update({
        "generatedAt": now.isoformat(timespec="seconds"),
        "updatedAt": now.strftime("%Y-%m-%d %H:%M"),
        "failed": failed,
    })
    atomic_write(out_path, json.dumps(data, ensure_ascii=False, indent=2) + "\n")
    print(f"[done] 已写入 {out_path}：SPY {data['spy']['close']}（200日线 {data['spy']['pctVsSma200']:+.2f}%），"
          f"广度 {data['breadth']['count']}/{data['breadth']['total']}，RSP-SPY 3M {data['equalWeight']['rel3mPp']:+.2f}pp")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="MacroRadar price ETL (ETF daily)")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args(argv)
    return run(args.out.resolve())


if __name__ == "__main__":
    sys.exit(main())
