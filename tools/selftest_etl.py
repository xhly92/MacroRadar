#!/usr/bin/env python3
"""ETL 自检：用缓存的 Shiller 真实文件 + 合成 FRED 序列跑通 12 个指标的 build_item / 输出序列化；
并验证 V5.0 客观水位面板的指标计算、分位、区间分区与概览聚合。"""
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



# ==================== V5.0 客观水位面板单元测试 ====================
import build_panel as bp  # noqa: E402
import json as _json  # noqa: E402

# 1) 格式化与分位：最新值处于窗口最高位 → 分位 100、区间分区「偏高/高位」
ser = pd.Series([10.0 + i for i in range(120)], index=pd.date_range("2017-01-01", periods=120, freq="MS"))
ws = bp.window_stats(ser, 10, float(ser.iloc[-1]))
assert ws["pct"] >= 99 and ws["years"] == 10, ws
assert bp.fmt_metric(38.23, "x", 1) == "38.2x"
assert bp.fmt_metric(-1.41, "pct", 2, signed=True) == "-1.41%"
assert bp.fmt_metric(0.56, "pct", 2, signed=True) == "+0.56%"
assert bp.fmt_metric(5.9, "t", 2) == "$5.90T"
assert bp.fmt_metric(47, "k", 0) == "47K"
assert bp.fmt_delta(0.3, "x", 1) == "+0.3x"
assert bp.fmt_delta(0.09, "bps", 0) == "+9bps"
assert bp.trend_word(0.3, 0.8, 0.05) == "持续抬升"
assert bp.trend_word(-0.3, -0.8, 0.05) == "持续回落"
assert bp.trend_word(0.3, -0.8, 0.05) == "止跌回升"
assert bp.zone_cape(38.2, 91, ws, ser)[1] == "red" and bp.zone_cape(38.2, 91, ws, ser)[0] == "偏高区间"
assert bp.zone_dgs10(4.99, 83, ws, ser)[0] == "中高位"
assert bp.zone_claims(181, 0, ws, ser)[0] == "劳动力强劲"
assert bp.zone_t10y3m(-0.35, 10, ws, ser)[0] == "倒挂"
assert bp.zone_sahm(0.55, 95, ws, ser)[0] == "触发衰退信号"
assert bp.zone_sahm(-0.03, 36, ws, ser)[0] == "未触发"
print("[panel] fmt / percentile / zones OK")

# 2) make_card：固定序列 → 固定卡片字段（不应出现策略/仓位字段）
hist = pd.Series([20.0 + (i % 7) for i in range(360)], index=pd.date_range("1996-01-01", periods=360, freq="MS"))
hist2 = hist.copy(); hist2.iloc[-1] = 44.0
card = bp.make_card("cape", "valuation", hist2, 30, bp.zone_cape, "x", 1, 0.05)
assert card["value"] == "44.0x" and card["percentile"] >= 90 and card["zone"] in ("偏高区间", "极高区间")
assert len(card["spark"]) >= 12 and len(card["hist"]["values"]) >= 120 and len(card["recent"]["values"]) >= 12
assert "战术分" not in card and "score" not in card and "position" not in card
assert card["stats"]["lowLabel"] and card["stats"]["medianLabel"] and card["stats"]["highLabel"]
assert card["question"] == "美股长期看贵不贵？" and card["featured"] is True and card["take"]
assert card["delta"]["plain"] and card["delta"]["plain"] != "0"
print("[panel] make_card OK, take:", card["take"])

# 3) 概览聚合：分位全 50 → 中性/温和扩张；分位方向反推 → 偏贵/偏紧/偏热
all_cards = {}
for g in bp.GROUPS:
    for cid in g["cards"]:
        all_cards[cid] = {"percentile": 50}
ov_mid = {o["key"]: o for o in bp.build_overview(all_cards)}
assert ov_mid["valuation"]["zone"] == "合理", ov_mid["valuation"]
assert ov_mid["rates"]["zone"] == "中性", ov_mid["rates"]
assert ov_mid["economy"]["zone"] == "温和扩张", ov_mid["economy"]
assert ov_mid["sentiment"]["zone"] == "中性", ov_mid["sentiment"]
hot = {"cape": 100, "pe": 100, "divyield": 0, "erp": 0, "dgs10": 100, "realff": 100, "netliq": 0, "t10y3m": 0,
       "cfnai": 100, "nfp": 100, "claims": 0, "fng": 100, "vix": 0, "above200": 100, "baa": 0}
for g in bp.GROUPS:
    for cid in g["cards"]:
        if cid not in hot: hot[cid] = 50
hot_cards = {cid: {"percentile": v} for cid, v in hot.items()}
ov_hot = {o["key"]: o for o in bp.build_overview(hot_cards)}
assert ov_hot["valuation"]["zone"] == "偏贵" and ov_hot["valuation"]["tone"] == "red"
assert ov_hot["rates"]["zone"] == "偏紧"
assert ov_hot["economy"]["zone"] == "稳健扩张"
assert ov_hot["sentiment"]["zone"] == "偏向贪婪"
print("[panel] overview aggregation OK")

# 4) 产物校验：site/data/panel.json 结构固定（如已生成）
panel_path = ROOT / "site" / "data" / "panel.json"
if panel_path.exists():
    panel = _json.loads(panel_path.read_text(encoding="utf-8"))
    assert len(panel["groups"]) == 4 and len(panel["cards"]) == 20 and len(panel["overview"]) == 4
    assert [len(g["cards"]) for g in panel["groups"]] == [4, 4, 5, 7]
    featured_total = 0
    for g in panel["groups"]:
        feat = [cid for cid in g["cards"] if panel["cards"][cid].get("featured")]
        assert len(feat) == 2, (g["id"], feat)
        featured_total += len(feat)
    assert featured_total == 8, featured_total
    for cid in panel["cards"]:
        c = panel["cards"][cid]
        assert c["name"] and c["enName"] and c["value"] and c["definition"]
        assert c.get("question") and c.get("take") and c["delta"].get("plain") is not None, cid
        assert 0 <= c["percentile"] <= 100 and c["tone"] in ("red", "amber", "green", "slate")
        assert len(c["spark"]) >= 12 and len(c["hist"]["values"]) >= 12
        assert c["zone"] and c["asOf"] and c["sourceUrl"].startswith("http")
    blob = _json.dumps(panel, ensure_ascii=False)
    for banned in ("战术分", "相对仓位", "跑赢标普", "降低回撤"):
        assert banned not in blob, banned
    # 情绪与走势分类包含 7 张；萨姆规则归位到宏观景气
    sent = next(g for g in panel["groups"] if g["id"] == "sentiment")
    assert sent["cards"] == ["fng", "drawdown", "vix", "above200", "baa", "breadth", "equalweight"], sent["cards"]
    econ = next(g for g in panel["groups"] if g["id"] == "economy")
    assert "sahm" in econ["cards"] and panel["cards"]["sahm"]["group"] == "economy"
    # 反直觉指标不使用“历史 X% 分位”胶囊
    for cid in ("claims", "drawdown", "sahm", "breadth"):
        assert panel["cards"][cid].get("badge"), cid
        assert "分位" not in panel["cards"][cid]["badge"], cid
    print("[panel] panel.json OK:", panel["meta"]["updatedLabel"], "overview", [(o["label"], o["percentile"], o["zone"]) for o in panel["overview"]])
    print("[panel] takes sample:", {k: panel["cards"][k]["take"] for k in ("cape", "erp", "sahm", "drawdown", "breadth", "nfp")})

print("OK panel: 分位/分区/卡片/概览 全部通过")
