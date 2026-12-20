#!/usr/bin/env python3
"""ETL 自检：用缓存的 Shiller 真实文件 + 合成 FRED 序列跑通 12 个指标的 build_item / 输出序列化。"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "etl"))
import fetch_macro as fm  # noqa: E402

cached = ROOT / "etl" / ".cache" / "ie_data_latest.xls"
if cached.exists():
    fm.fetch_shiller_file = lambda: cached

items = {}
# ERP 自检使用合成 DGS10（避免自检联网）；生产由 run_live 复用真实的 FRED DGS10 序列
_synth_dates = pd.date_range("2001-01-01", "2026-12-17", freq="D")
shiller_cache = {
    "dgs10": (list(_synth_dates), [float(v) for v in np.linspace(3.5, 4.99, len(_synth_dates))]),
}
for kind in ["shiller_cape", "shiller_pe", "shiller_erp"]:
    ind = next(i for i in fm.INDICATORS if i["kind"] == kind)
    dates, vals = fm.fetch_shiller_series(kind, shiller_cache)
    item = fm.build_item(ind, dates, vals)
    items[ind["id"]] = item
    print(f"[shiller] {kind:<12} {item['value']:>8} {item['change']:>7} {item['changeTone']:<5} "
          f"{item['statusText']:<10} pct={item['percentile']:<3} asOf={item['asOf']} series={len(item['series'])}")

base_map = {
    "pce": 2.7, "cpi": 2.9, "unrate": 4.1, "fedfunds": 4.25,
    "dgs10": 4.4, "t10y2y": 0.25, "walcl": 6.9, "hyoas": 3.2, "vix": 16.0,
}
for ind in [i for i in fm.INDICATORS if i["kind"] == "fred"]:
    freq = ind["freq"]
    n = 320
    dates = pd.date_range("2001-01-01", periods=n, freq="MS" if freq == "M" else "D")
    base = base_map[ind["id"]]
    values = [float(v) for v in np.linspace(base * 0.9, base, n)]
    item = fm.build_item(ind, dates, values)
    items[ind["id"]] = item
    print(f"[synth]   {ind['id']:<12} {item['value']:>8} {item['change']:>7} {item['changeTone']:<5} "
          f"{item['statusText']:<10} pct={item['percentile']:<3} caliber={item['caliber']}")

meta = {
    "mode": "live", "version": "1.0.0", "updatedLabel": "2026-12-19 18:30",
    "generatedAt": "2026-12-19T18:30:00+08:00", "asOf": "2026-12-19",
    "disclaimer": "本站仅聚合公开官方统计数据与历史分位计算，不构成任何投资建议。", "failed": [],
}
macro = fm.build_macro(items, meta)
brief = fm.build_daily_brief(macro)
json.dumps(macro, ensure_ascii=False)
assert len(items) == 12, len(items)
assert [len(s["items"]) for s in macro["sections"]] == [3, 4, 2, 3]
assert all(it["series"] and len(it["series"]) <= 12 for it in items.values())
print("OK overview:", [o["label"] for o in macro["overview"]])
print("OK brief head:\n" + "\n".join(brief.splitlines()[:6]))


# ==================== 决策信号引擎单元测试（固定输入 → 固定档位） ====================
from datetime import datetime as _dt, timezone as _tz, timedelta as _td  # noqa: E402
import signals as sg  # noqa: E402

CST = _tz(_td(hours=8))


def _macro_fixture():
    base = {
        "pce": ("核心 PCE 同比", "3.26%", "+0.12%", "bad", 87, "red", "红灯 · 通胀反弹"),
        "cpi": ("CPI 同比", "3.73%", "-0.35%", "good", 82, "red", "红灯 · 通胀高企"),
        "unrate": ("美国失业率", "4.00%", "-0.10%", "good", 24, "green", "绿灯 · 充分就业"),
        "fedfunds": ("联邦基金利率上限", "4.25%", "+25bps", "bad", 85, "red", "红灯 · 高位限制"),
        "dgs10": ("10Y 美债收益率", "4.99%", "+9bps", "bad", 99, "red", "红灯 · 高位压制"),
        "t10y2y": ("10Y-2Y 美债利差", "+0.17%", "-1bps", "flat", 19, "orange", "橙灯 · 平坦化预警"),
        "walcl": ("美联储总资产", "$6.75T", "+$7B", "good", 75, "green", "绿灯 · 流动性充裕"),
        "hyoas": ("高收益债信用利差", "3.71%", "-18bps", "good", 96, "yellow", "黄灯 · 低位波动"),
        "vix": ("VIX 恐慌指数", "20.38", "-3.39", "good", 66, "yellow", "黄灯 · 波动抬升"),
        "cape": ("标普500 席勒市盈率 CAPE", "38.3x", "0.0x", "flat", 94, "red", "红灯 · 历史极贵"),
        "pe": ("标普500 静态 PE", "25.1x", "+0.1x", "bad", 71, "orange", "橙灯 · 明显偏贵"),
        "erp": ("股债性价比 ERP", "-1.00%", "-0.07%", "bad", 7, "red", "红灯 · 性价比极低"),
    }
    extra = {
        "pce": {"rawValue": 3.26, "trend3m": {"direction": "up", "change": "+0.27%", "tone": "bad"}},
        "cape": {"rawValue": 38.3, "trend3m": {"direction": "flat", "change": "0.0x", "tone": "flat"}},
        "erp": {"rawValue": -1.0, "trend3m": {"direction": "down", "change": "-0.07%", "tone": "bad"}},
        "hyoas": {"rawValue": 3.71, "trend3m": {"direction": "down", "change": "-18bps", "tone": "good"},
                  "longRef": {"label": "偏低", "percentile": 18, "windowYears": 30, "basis": "BAA10Y 近30年分位", "current": 1.6}},
        "fedfunds": {"rawValue": 4.25, "trend3m": {"direction": "up", "change": "+25bps", "tone": "bad"}},
    }
    items = []
    for iid, (name, value, change, tone, pct_, status, status_text) in base.items():
        it = {
            "id": iid, "name": name, "value": value, "change": change, "changeTone": tone,
            "percentile": pct_, "percentileWindow": 20, "status": status, "statusText": status_text,
            "series": [1, 2, 3], "seriesLabels": ["2026-10", "2026-11", "2026-12"], "unit": "%",
            "summary": name + " 解读", "detail": name + " 详情", "source": "FRED: " + iid.upper(),
            "caliber": "2026年11月 · 测试口径", "asOf": "2026-11-01",
            "sourceUrl": "https://fred.stlouisfed.org/series/" + iid.upper(),
            "trend3m": {"direction": "flat", "change": "0.00%", "tone": "flat", "changePct": 0},
        }
        it.update(extra.get(iid, {}))
        items.append(it)
    sections = [
        {"id": "inflation", "title": "一、通胀与就业", "subtitle": "", "items": items[0:3]},
        {"id": "rates", "title": "二、利率与流动性", "subtitle": "", "items": items[3:7]},
        {"id": "credit", "title": "三、信用与恐慌", "subtitle": "", "items": []},
        {"id": "valuation", "title": "四、美股估值水位", "subtitle": "", "items": items[7:]},
    ]
    return {"meta": {"mode": "live", "updatedLabel": "2026-12-19 08:00", "asOf": "2026-12-18",
                     "disclaimer": "测试免责声明"}, "overview": [], "sections": sections}


def _inputs_fixture(bull: bool = True):
    d = pd.bdate_range("2024-01-01", "2026-12-18")
    n = len(d)
    if bull:
        sp = np.linspace(4000, 7600, n)
        breadth_cnt, rel = 10, 2.0
    else:
        sp = np.linspace(7600, 5600, n)
        breadth_cnt, rel = 2, -8.0
    series = {
        "SP500": {"dates": [x.strftime("%Y-%m-%d") for x in d], "values": [round(float(v), 2) for v in sp]},
        "SAHMREALTIME": {"dates": ["2026-07-01", "2026-08-01", "2026-09-01", "2026-10-01", "2026-11-01"],
                         "values": [-0.10, -0.10, -0.10, -0.10, -0.10] if bull else [0.20, 0.30, 0.45, 0.55, 0.65]},
    }
    # 初请：3 年周度
    wd = pd.date_range("2023-12-29", "2026-12-18", freq="W-FRI")
    if bull:
        icsa = np.linspace(230000, 180000, len(wd))
    else:
        icsa = np.concatenate([np.full(len(wd) - 30, 180000.0), np.full(30, 260000.0)])  # 较 52 周低点 +44%
    series["ICSA"] = {"dates": [x.strftime("%Y-%m-%d") for x in wd], "values": [round(float(v), 0) for v in icsa]}
    md = pd.date_range("2024-01-01", "2026-12-01", freq="MS")
    series["CFNAIMA3"] = {"dates": [x.strftime("%Y-%m-%d") for x in md],
                          "values": ([0.10] * len(md)) if bull else ([-0.90] * len(md))}
    # 核心 PCE：牛：前 33 个月月增 0.4%，最后 3 个月走平 → 3m 年化 0% < 12m 同比约 4.6%
    pce = [100.0]
    for i in range(1, len(md)):
        pce.append(pce[-1] * (1.0 if (not bull and False) else 1.004))
    if bull:
        for k in range(1, 4):
            pce[-k] = pce[-4]
    else:
        # 熊：最后 3 个月加速上涨，3m 年化远高于 12m 同比
        base = pce[-4]
        pce[-3] = base * 1.02
        pce[-2] = base * 1.04
        pce[-1] = base * 1.08
    series["PCEPILFE"] = {"dates": [x.strftime("%Y-%m-%d") for x in md], "values": [round(float(v), 4) for v in pce]}
    # 联邦基金上限：牛：6 个月前降息；熊：6 个月前加息（最近一次 +25bp）
    ff = []
    for i, x in enumerate(d):
        if bull:
            ff.append(5.5 if i < n - 130 else 4.0)
        else:
            ff.append(4.0 if i < n - 130 else 4.25)
    series["DFEDTARU"] = {"dates": [x.strftime("%Y-%m-%d") for x in d], "values": ff}
    curve = (np.full(n, 0.5)[None, :] if False else (np.linspace(0.3, 0.6, n) if bull else np.linspace(-0.8, -0.3, n)))
    series["T10Y3M"] = {"dates": [x.strftime("%Y-%m-%d") for x in d], "values": [round(float(v), 2) for v in curve]}
    yd = pd.date_range("2025-12-18", "2026-12-18", freq="B")
    m = len(yd)
    hy = np.linspace(4.0, 3.2, m) if bull else np.concatenate([np.full(m - 21, 3.2), np.full(21, 4.9)])  # 1 个月 +170bp
    series["BAMLH0A0HYM2"] = {"dates": [x.strftime("%Y-%m-%d") for x in yd], "values": [round(float(v), 2) for v in hy]}
    series["NFCI"] = {"dates": [x.strftime("%Y-%m-%d") for x in wd], "values": ([-0.60] * len(wd)) if bull else ([0.40] * len(wd))}
    series["VIXCLS"] = {"dates": [x.strftime("%Y-%m-%d") for x in yd],
                        "values": ([18.0] * m) if bull else ([35.0] * m)}
    vxd = pd.date_range("2025-01-02", "2026-12-18", freq="B")
    series["VXVCLS"] = {"dates": [x.strftime("%Y-%m-%d") for x in vxd],
                        "values": ([22.0] * len(vxd)) if bull else ([28.0] * len(vxd))}
    wl = pd.date_range("2025-01-01", "2026-12-16", freq="W-WED")
    series["WALCL"] = {"dates": [x.strftime("%Y-%m-%d") for x in wl],
                       "values": ([7000000 + i * 5000 for i in range(len(wl))]) if bull else ([7000000 - i * 20000 for i in range(len(wl))])}
    series["WTREGEN"] = {"dates": [x.strftime("%Y-%m-%d") for x in wl], "values": [800000] * len(wl)}
    series["RRPONTSYD"] = {"dates": [x.strftime("%Y-%m-%d") for x in yd], "values": [300.0] * m}
    # Shiller CAPE 长历史（1950 起 900 个月，当前 38.3 → 约 94% 分位）
    sd = pd.date_range("1950-01-01", "2026-12-01", freq="MS")
    capes = np.concatenate([np.linspace(15, 44, 300), np.linspace(20, 40, len(sd) - 300)])
    capes[-1] = 38.3
    return {
        "meta": {"mode": "live"},
        "series": series,
        "shiller": {"CAPE": {"dates": [x.strftime("%Y-%m") for x in sd], "values": [round(float(v), 2) for v in capes]}},
        "long_ref": {"BAA10Y": {"percentile": 18, "windowYears": 30, "current": 1.6, "label": "偏低"}},
    }


def _prices_fixture(bull: bool = True):
    sectors = [{"ticker": t, "name": t, "above": True, "close": 100, "sma200": 90, "pctVsSma200": 11, "ret3mPct": 1} for t in ["XLB", "XLC", "XLE", "XLF", "XLI", "XLK", "XLP", "XLRE", "XLU", "XLV", "XLY"]]
    cnt = 10 if bull else 2
    for i, s in enumerate(sectors):
        s["above"] = i < cnt
    return {
        "spy": {"close": 7600 if bull else 5600, "sma200": 7000 if bull else 6400, "pctVsSma200": 8.5 if bull else -12.5,
                "smaSlope20dPct": 1.2 if bull else -1.5, "series": [1, 2], "labels": ["2026-11", "2026-12"]},
        "breadth": {"count": cnt, "total": 11, "sectors": sectors, "series": [cnt - 1, cnt], "labels": ["2026-11", "2026-12"]},
        "equalWeight": {"rspRet3mPct": 5.0 if bull else -12.0, "spyRet3mPct": 3.0 if bull else -4.0,
                        "rel3mPp": 2.0 if bull else -8.0, "series": [100, 104], "labels": ["2026-11", "2026-12"]},
    }


macro_fx = _macro_fixture()
now_sat = _dt(2026, 12, 19, 9, 0, tzinfo=CST)

# 1) 牛市全 +1 → 战术分 100 → 积极档；无熔断
sig_bull, st_bull, brief_bull = sg.compute_signal(_inputs_fixture(True), _prices_fixture(True), macro_fx, None, now_sat)
assert all(s["score"] == 1 for s in sig_bull["subSignals"]), [(s["id"], s["score"]) for s in sig_bull["subSignals"]]
assert sig_bull["score"] == 100 and sig_bull["regime"]["key"] == "aggressive", (sig_bull["score"], sig_bull["regime"])
assert not sig_bull["meta"]["circuitBreak"]["active"]
assert "本周档位" in brief_bull and brief_bull.index("本周档位") < brief_bull.index("== 指标速览 ==")
assert {"bearish", "bullish", "conclusion", "valuationRule"} <= set(sig_bull["narrative"]), sig_bull.get("narrative")
assert sig_bull["narrative"]["bearish"].startswith("暂无明显利空")
assert all(a.get("short") and a.get("body") and a.get("points") for a in sig_bull["investorAdvice"])
assert "利空：" in brief_bull and "结论：" in brief_bull and "估值只限制仓位上限" in brief_bull
print("[signals] bull fixture: 100 → 积极 OK")

# 2) 熊市全 -1 → 战术分 0 → 防守档；三项熔断条件同时满足
sig_bear, st_bear, _ = sg.compute_signal(_inputs_fixture(False), _prices_fixture(False), macro_fx, None, now_sat)
neg = [(s["id"], s["score"]) for s in sig_bear["subSignals"] if s["score"] != -1]
assert not neg, neg
assert sig_bear["score"] == 0 and sig_bear["regime"]["key"] == "defense", (sig_bear["score"], sig_bear["regime"])
assert sig_bear["meta"]["circuitBreak"]["active"], sig_bear["meta"]["circuitBreak"]
assert sig_bear["narrative"]["bearish"] and sig_bear["narrative"]["bullish"].startswith("暂无明显利多")
print("[signals] bear fixture: 0 → 防守 + 快速熔断 OK")

# 3) 防抖：目标档位仅超阈值 1 分（61 vs 60）→ 本周不升档，连续 2 周才升
subs_bull = sig_bull["subSignals"]
state = {
    "confirmedRegime": "neutral", "lastWeeklyCheck": "2026-12-11", "lastWeekRawScore": 50, "prevScore": 50,
    "prevSubSignals": {s["id"]: s["score"] for s in subs_bull}, "history": [], "pendingRegime": None, "pendingCount": 0,
}
key, res = sg.apply_confirmation(61, subs_bull, now_sat, state, {"active": False})
assert key == "neutral" and res["state"]["pendingRegime"] == "bullish" and res["state"]["pendingCount"] == 1, res
key2, res2 = sg.apply_confirmation(61, subs_bull, _dt(2026, 12, 26, 9, 0, tzinfo=CST), res["state"], {"active": False})
assert key2 == "bullish", (key2, res2["info"])
print("[signals] hysteresis 2 weeks OK")

# 4) 防抖：超过阈值 ≥3 分（63 vs 60）→ 当周直接升档；降档同理（42 vs 45）
state2 = dict(state)
key3, res3 = sg.apply_confirmation(63, subs_bull, now_sat, state2, {"active": False})
assert key3 == "bullish", key3
state_dn = dict(state, lastWeeklyCheck="2026-12-11")
key4, res4 = sg.apply_confirmation(42, subs_bull, now_sat, state_dn, {"active": False})
assert key4 == "defensive", key4
print("[signals] hysteresis +3 margin up/down OK")

# 5) 快速熔断：周中（周三）也立即降到防守
state_cb = dict(state, confirmedRegime="bullish", lastWeeklyCheck="2026-12-11", lastWeekRawScore=80, prevScore=80)
key5, res5 = sg.apply_confirmation(80, subs_bull, _dt(2026, 12, 16, 9, 0, tzinfo=CST), state_cb,
                                   {"active": True, "reasons": ["test"]})
assert key5 == "defense" and res5["state"]["lastChange"]["reason"].startswith("快速熔断"), res5
print("[signals] circuit breaker immediate defense OK")

print("OK signals: 固定输入 → 固定档位（积极 100 / 防守 0）+ 防抖 + 熔断 全部通过")
