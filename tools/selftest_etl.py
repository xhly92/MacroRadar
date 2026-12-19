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
