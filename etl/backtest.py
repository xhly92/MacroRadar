#!/usr/bin/env python3
"""
MacroRadar 规则回测（月度，1990 年至今）

用同一套子信号规则（历史可得口径）逐月打分 → 档位 → 映射为“相对你平时的股票仓位”，
对比“一直持有标普 500（价格回报）”，并统计各分数区间之后 3 / 6 / 12 个月的历史表现。

数据口径（全部公开）：
  * 标普 500 月度价格：Shiller ie_data.xls（长期回测统一用月度价格，不含股息）
  * FRED：UNRATE、ICSA、CFNAIMA3、PCEPILFE、FEDFUNDS、T10Y3M、BAA10Y、NFCI、VIXCLS、VXVCLS
  * 行业广度 / 等权 RSP / HY OAS 长期历史不可得，回测中用中性 0 或 BAA10Y 代理并明确披露

用法：
  python etl/backtest.py [--out site/data] [--start 1990-01] [--dry-run]
输出：
  site/data/backtest.json
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "etl"))
import fetch_macro as fm  # noqa: E402

DEFAULT_OUT = ROOT / "site" / "data"
CST = timezone(timedelta(hours=8))
VERSION = "4.0.0"

BUCKETS = [
    {"key": "defense", "label": "防守", "range": "< 30", "min": -1e9, "max": 30},
    {"key": "defensive", "label": "偏防守", "range": "30–45", "min": 30, "max": 45},
    {"key": "neutral", "label": "中性", "range": "45–60", "min": 45, "max": 60},
    {"key": "bullish", "label": "偏多", "range": "60–75", "min": 60, "max": 75},
    {"key": "aggressive", "label": "积极", "range": "≥ 75", "min": 75, "max": 1e9},
]
BUCKET_POS = {"defense": 0.50, "defensive": 0.675, "neutral": 0.825, "bullish": 0.95, "aggressive": 1.0}

LIMITATIONS = [
    "回测为月度频率（每月末打分、下月持有），实盘展示版为每周五确认档位，两者调仓频率不同，回测略保守地包含更多换手。",
    "收益为标普 500 价格回报（不含股息），策略与买入持有都未计股息、交易成本、税费与滑点。",
    "1990 年以来长期数据中，行业 ETF 广度、RSP/SPY 等权相对强弱、HY OAS（官方仅约 3 年）与净流动性（2003 年起）不可得；回测分别以中性 0、BAA10Y 利差 3 个月变化代理，并对缺失项记 0 分。",
    "VIX 期限结构（VIX/3M VIX）自 2007 年末才有 3 个月 VIX 数据；更早样本用 VIX 绝对水平 <17 / >28 作为近似代理。",
    "联储方向用 FEDFUNDS 6 个月变化判定；曲线用 T10Y3M（1982 年起），“倒挂后快速转正”定义为近 12 个月曾倒挂且当前 > +0.25%。",
    "回测未模拟快速熔断与防抖（+3 分 / 连续 2 周），月度换仓本身已降低换手；规则上线前应结合实盘周度确认口径理解。",
    "历史统计不代表未来；规则基于有限样本与先验逻辑，存在过拟合与失效风险。",
]


def load_cached_shiller() -> pd.DataFrame:
    cands = [
        ROOT / "etl" / ".cache" / "ie_data.xls",
        ROOT / "etl" / ".cache" / "ie_data_latest.xls",
    ]
    for c in cands:
        if c.exists() and c.stat().st_size > 200_000:
            fm.fetch_shiller_file = lambda: c  # type: ignore[assignment]
            break
    return fm.load_shiller()


def fred_monthly(sid: str, how: str = "last") -> pd.Series:
    dates, values = fm.fetch_fred_series(sid)
    s = pd.Series([float(v) for v in values], index=pd.to_datetime(dates)).sort_index()
    s = s[~s.index.duplicated(keep="last")].dropna()
    if how == "mean":
        return s.resample("ME").mean().dropna()
    return s.resample("ME").last().dropna()


def fred_monthly_period(s: pd.Series) -> pd.Series:
    """把月末索引转成 Period[M]，方便对齐。"""
    out = s.copy()
    out.index = out.index.to_period("M")
    return out


def load_data(start: str) -> pd.DataFrame:
    shiller = load_cached_shiller()
    spx_raw = shiller.set_index("date")["P"].dropna()
    spx = spx_raw.copy()
    spx.index = spx.index.to_period("M")
    spx = spx[~spx.index.duplicated(keep="last")].sort_index()
    df = pd.DataFrame({"P": spx})

    def add(name: str, s: pd.Series) -> None:
        s = fred_monthly_period(s)
        s = s[~s.index.duplicated(keep="last")]
        df[name] = s

    add("UNRATE", fred_monthly("UNRATE"))
    add("CFNAI", fred_monthly("CFNAIMA3"))
    add("PCE", fred_monthly("PCEPILFE"))
    add("FF", fred_monthly("FEDFUNDS"))
    add("T10Y3M", fred_monthly("T10Y3M"))
    add("BAA10Y", fred_monthly("BAA10Y"))
    add("NFCI", fred_monthly("NFCI"))
    add("VIX", fred_monthly("VIXCLS"))
    add("VXV", fred_monthly("VXVCLS"))
    add("FEDFUNDS", fred_monthly("FEDFUNDS"))

    # 萨姆规则：UNRATE 3 个月均值 − 过去 12 个月最低 3 个月均值
    un = df["UNRATE"].astype(float)
    un3 = un.rolling(3).mean()
    sahm = un3 - un3.rolling(12, min_periods=12).min()
    # 官方 real-time Sahm 仅在 1959+；用滚动计算作为回测口径
    df["SAHM"] = sahm

    # 初请：周度 4 周均值、52 周低点
    d, v = fm.fetch_fred_series("ICSA")
    icsa_w = pd.Series([float(x) for x in v], index=pd.to_datetime(d)).sort_index().dropna()
    avg4 = icsa_w.rolling(4).mean()
    low52 = avg4.rolling(52, min_periods=26).min()
    rise = (avg4 / low52 - 1.0) * 100.0
    rise_m = rise.resample("ME").last().dropna()
    rise_m.index = rise_m.index.to_period("M")
    df["CLAIMS_RISE"] = rise_m

    # 曲线倒挂后快速转正（月度）
    t3m = df["T10Y3M"].astype(float)
    inv_recent = (t3m < 0).rolling(12, min_periods=1).max().astype(bool)
    df["INV_RECENT"] = inv_recent

    df = df[df.index >= pd.Period(start, freq="M")]
    return df


def compute_monthly_signals(df: pd.DataFrame) -> pd.DataFrame:
    out = pd.DataFrame(index=df.index)
    P = df["P"].astype(float)
    ma10 = P.rolling(10, min_periods=10).mean()
    # 趋势（广度、等权历史不可得 → 记 0）
    t_ma = np.where(P > ma10, 1, np.where(P < ma10 * 0.98, -1, 0))
    t_slope = np.where(ma10 > ma10.shift(3), 1, np.where(ma10 < ma10.shift(3), -1, 0))
    out["t_ma"] = pd.Series(t_ma, index=df.index)
    out["t_slope"] = pd.Series(t_slope, index=df.index)
    out["t_breadth"] = 0.0
    out["t_equal"] = 0.0

    # 周期
    s = df["SAHM"]
    out["c_sahm"] = np.where(s < 0.3, 1, np.where(s >= 0.5, -1, 0))
    cr = df["CLAIMS_RISE"]
    out["c_claims"] = np.where(cr < 10, 1, np.where(cr > 20, -1, 0))
    cf = df["CFNAI"]
    out["c_cfnai"] = np.where(cf > -0.35, 1, np.where(cf < -0.7, -1, 0))
    pce = df["PCE"].astype(float)
    yoy12 = (pce / pce.shift(12) - 1.0) * 100.0
    ann3 = ((pce / pce.shift(3)) ** 4 - 1.0) * 100.0
    diff = ann3 - yoy12
    out["c_infl_diff"] = diff
    out["c_infl"] = np.where(diff < 0, 1, np.where(diff > 0.5, -1, 0))
    ff = df["FF"].astype(float)
    ff6 = ff - ff.shift(6)
    easing = ff6 < -0.01
    tightening = ff6 > 0.01
    curve = df["T10Y3M"].astype(float)
    rapid = df["INV_RECENT"] & (curve > 0.25)
    c_fed = np.where(easing & (curve > 0), 1, np.where(tightening | rapid, -1, 0))
    out["c_fed"] = c_fed

    # 风险
    baa = df["BAA10Y"].astype(float)
    baa_chg = baa - baa.shift(3)
    out["r_hy"] = np.where(baa_chg <= 0, 1, np.where(baa_chg > 0.5, -1, 0))
    nf = df["NFCI"].astype(float)
    out["r_nfci"] = np.where(nf < -0.3, 1, np.where(nf > 0, -1, 0))
    vix, vxv = df["VIX"].astype(float), df["VXV"].astype(float)
    ratio = vix / vxv
    term = np.where(ratio.notna(), np.where(ratio < 0.9, 1, np.where(ratio > 1.0, -1, 0)), np.nan)
    level_proxy = np.where(vix < 17, 1, np.where(vix > 28, -1, 0))
    out["r_vix_term"] = np.where(np.isfinite(term), term, level_proxy)
    out["r_netliq"] = 0.0

    for c in ["t_ma", "t_slope", "t_breadth", "t_equal", "c_sahm", "c_claims", "c_cfnai", "c_infl", "c_fed",
              "r_hy", "r_nfci", "r_vix_term", "r_netliq"]:
        out[c] = pd.to_numeric(out[c], errors="coerce")

    out["trend_score"] = ((out[["t_ma", "t_slope", "t_breadth", "t_equal"]].mean(axis=1) + 1) / 2 * 100).round()
    out["cycle_score"] = ((out[["c_sahm", "c_claims", "c_cfnai", "c_infl", "c_fed"]].mean(axis=1) + 1) / 2 * 100).round()
    out["risk_score"] = ((out[["r_hy", "r_nfci", "r_vix_term", "r_netliq"]].mean(axis=1) + 1) / 2 * 100).round()
    out["score"] = (0.35 * out["trend_score"] + 0.30 * out["cycle_score"] + 0.35 * out["risk_score"]).round()
    return out


def bucket_key(score: float) -> str:
    for b in BUCKETS:
        if b["min"] <= score < b["max"]:
            return b["key"]
    return "neutral"


def max_drawdown(curve: np.ndarray) -> float:
    peak = np.maximum.accumulate(curve)
    dd = curve / peak - 1.0
    return float(dd.min() * 100.0)


def metrics_from_returns(monthly_ret: pd.Series, curve: pd.Series, switches: int, years: float) -> dict[str, Any]:
    r = monthly_ret.dropna()
    n = len(r)
    if n < 12:
        return {}
    cagr = (float(curve.iloc[-1] / curve.iloc[0]) ** (12.0 / n) - 1.0) * 100.0
    vol = float(r.std(ddof=1) * np.sqrt(12) * 100.0)
    sharpe = float((r.mean() * 12) / (r.std(ddof=1) * np.sqrt(12))) if r.std(ddof=1) > 0 else 0.0
    return {
        "cagrPct": round(cagr, 2),
        "maxDrawdownPct": round(max_drawdown(curve.to_numpy()), 2),
        "volatilityPct": round(vol, 2),
        "sharpe": round(sharpe, 2),
        "switchesPerYear": round(switches / years, 2) if years > 0 else 0.0,
        "totalReturnPct": round((float(curve.iloc[-1] / curve.iloc[0]) - 1.0) * 100.0, 1),
    }


def build_backtest(df: pd.DataFrame, sig: pd.DataFrame, start: str) -> dict[str, Any]:
    data = sig.join(df[["P"]], how="inner").dropna(subset=["P", "score"])
    data = data[data.index >= pd.Period(start, freq="M")]
    P = data["P"].astype(float)
    ret = P.pct_change()
    # 用 t 月末分数决定 t+1 月仓位
    keys = data["score"].map(bucket_key)
    pos = keys.map(BUCKET_POS).shift(1)
    strat_ret = (pos * ret).dropna()
    bh_ret = ret.reindex(strat_ret.index)
    idx = strat_ret.index
    curve_s = (1.0 + strat_ret).cumprod() * 100.0
    curve_b = (1.0 + bh_ret).cumprod() * 100.0
    switches = int((pos.diff().abs() > 1e-9).sum() - 1) if len(pos.dropna()) > 1 else 0
    years = len(strat_ret) / 12.0

    strat_metrics = metrics_from_returns(strat_ret, curve_s, switches, years)
    bh_metrics = metrics_from_returns(bh_ret, curve_b, 0, years)

    # 分档后续收益统计（原始分数区间）
    bucket_stats: list[dict[str, Any]] = []
    P_full = data["P"].astype(float)
    rets_full = P_full.pct_change()
    for b in BUCKETS:
        mask = (data["score"] >= b["min"]) & (data["score"] < b["max"])
        idxs = list(data.index[mask])
        samples = {"3": [], "6": [], "12": []}
        dd6: list[float] = []
        for t in idxs:
            loc = data.index.get_loc(t)
            for h, key in ((3, "3"), (6, "6"), (12, "12")):
                if loc + h < len(P_full):
                    fwd = float(P_full.iloc[loc + h] / P_full.iloc[loc] - 1.0) * 100.0
                    samples[key].append(fwd)
            if loc + 6 < len(P_full):
                path = P_full.iloc[loc: loc + 7].to_numpy()
                peak = np.maximum.accumulate(path)
                dd6.append(float((path / peak - 1.0).min() * 100.0))
        entry: dict[str, Any] = {
            "key": b["key"], "label": b["label"], "range": b["range"],
            "min": b["min"], "max": b["max"], "count": len(idxs),
        }
        for key, arr in samples.items():
            if arr:
                a = np.array(arr)
                entry[f"fwd{key}"] = {
                    "avgPct": round(float(a.mean()), 2),
                    "downProbPct": round(float((a < 0).mean() * 100.0), 1),
                    "medianPct": round(float(np.median(a)), 2),
                    "n": int(len(a)),
                }
            else:
                entry[f"fwd{key}"] = None
        if dd6:
            entry["fwd6"]["medianMaxDrawdownPct"] = round(float(np.median(dd6)), 2)
        elif entry.get("fwd6"):
            entry["fwd6"]["medianMaxDrawdownPct"] = None
        bucket_stats.append(entry)

    # 年度切换次数（辅助判断换手）
    curve_labels = [str(p) for p in idx]
    return {
        "meta": {
            "version": VERSION,
            "generatedAt": datetime.now(CST).isoformat(timespec="seconds"),
            "period": {"start": str(idx[0]), "end": str(idx[-1]), "months": int(len(idx))},
            "source": "Shiller 标普 500 月度价格 + FRED（UNRATE/ICSA/CFNAIMA3/PCEPILFE/FEDFUNDS/T10Y3M/BAA10Y/NFCI/VIXCLS/VXVCLS）",
            "notes": [
                "策略仓位 = 档位区间中值：防守 50%、偏防守 67.5%、中性 82.5%、偏多 95%、积极 100%；按上月末分数决定下月仓位。",
                "所有指标均按月末最后可得值对齐；分数 = 35% 趋势 + 30% 周期 + 35% 流动性与信用。",
            ],
            "limitations": LIMITATIONS,
        },
        "strategy": {"name": "规则策略（档位映射相对仓位，月度）", "metrics": strat_metrics},
        "buyHold": {"name": "一直持有标普 500（月度价格回报，不含股息）", "metrics": bh_metrics},
        "curve": {
            "labels": curve_labels,
            "strategy": [round(float(v), 2) for v in curve_s.values],
            "buyHold": [round(float(v), 2) for v in curve_b.values],
        },
        "buckets": bucket_stats,
        "scoreSeries": {
            "labels": [str(p) for p in data.index],
            "scores": [int(v) for v in data["score"].values],
            "trend": [int(v) for v in data["trend_score"].values],
            "cycle": [int(v) for v in data["cycle_score"].values],
            "risk": [int(v) for v in data["risk_score"].values],
        },
    }


def main(argv: list[str] | None = None) -> int:
    fm.load_dotenv()
    parser = argparse.ArgumentParser(description="MacroRadar rule backtest")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--start", type=str, default="1990-01")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    out_dir: Path = args.out.resolve()
    try:
        df = load_data(args.start)
        sig = compute_monthly_signals(df)
        result = build_backtest(df, sig, args.start)
    except Exception as exc:  # noqa: BLE001
        print(f"[error] 回测失败：{type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    sm, bm = result["strategy"]["metrics"], result["buyHold"]["metrics"]
    print(f"[backtest] {result['meta']['period']['start']} → {result['meta']['period']['end']} ({result['meta']['period']['months']} 个月)")
    print(f"[strategy] CAGR {sm['cagrPct']}%  MaxDD {sm['maxDrawdownPct']}%  Vol {sm['volatilityPct']}%  Sharpe {sm['sharpe']}  变档/年 {sm['switchesPerYear']}")
    print(f"[buy&hold] CAGR {bm['cagrPct']}%  MaxDD {bm['maxDrawdownPct']}%  Vol {bm['volatilityPct']}%  Sharpe {bm['sharpe']}")
    for b in result["buckets"]:
        f6 = b.get("fwd6") or {}
        print(f"[bucket] {b['label']:<4} n={b['count']:<4} 6m avg={f6.get('avgPct')}% downProb={f6.get('downProbPct')}% medMaxDD={f6.get('medianMaxDrawdownPct')}%")
    if args.dry_run:
        return 0
    out_path = out_dir / "backtest.json"
    tmp = out_path.with_name(out_path.name + ".tmp")
    tmp.write_text(json.dumps(result, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    os.replace(tmp, out_path)
    print(f"[done] 已写入 {out_path}（{out_path.stat().st_size / 1024:.0f} KB）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
