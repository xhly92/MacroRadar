#!/usr/bin/env python3
"""
MacroRadar 决策信号引擎（纯函数打分）

输入：
  * site/data/inputs.json  —— fetch_macro.py 输出的扩展 FRED 序列 + Shiller CAPE 历史
  * site/data/prices.json  —— fetch_prices.py 输出的标普/行业 ETF/等权价格派生数据
  * site/data/macro.json   —— 现有 12 个宏观与估值指标（用于估值、证据卡片与长期参照）
  * etl/signal_state.json  —— 上周确认档位与子信号快照（防抖、本周变化）

输出：
  * site/data/signal.json  —— 档位、战术分、四支柱、子信号、变化、触发条件、四象限、证据卡
  * 改写 site/data/daily_brief.txt（结论在最前面，指标速览在后）
  * etl/signal_state.json  —— 仅在每周五美股收盘后（北京时间周六 06:00 起）的确认轮次更新

用法：
  python etl/signals.py                       # 正常跑批（读写 state）
  python etl/signals.py --dry-run             # 只用内存 state，不写 state / 文件（自检用）
  python etl/signals.py --now 2026-12-20T09:50:00+08:00
"""
from __future__ import annotations

import argparse
import json
import os
from xml.sax.saxutils import escape
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = ROOT / "site" / "data"
DEFAULT_STATE = ROOT / "etl" / "signal_state.json"
CST = timezone(timedelta(hours=8))

VERSION = "4.0.0"

# ==================== 规则常量（公开透明，回测后微调） ====================
PILLARS: list[dict[str, Any]] = [
    {"id": "trend", "name": "趋势", "weight": 35, "desc": "市场自己的投票：价格、均线、板块广度与等权表现"},
    {"id": "cycle", "name": "周期", "weight": 30, "desc": "经济与联储在往哪走：衰退预警、就业、活动、通胀与联储方向"},
    {"id": "risk", "name": "流动性与信用", "weight": 35, "desc": "系统里有没有压力：信用利差、金融条件、波动率期限结构与净流动性"},
    {"id": "valuation", "name": "估值", "weight": 0, "desc": "长期水位与预期回报（不计入战术分，只指导定投与长期持有）"},
]

REGIMES: list[dict[str, Any]] = [
    {"key": "defense", "level": 0, "label": "防守", "emoji": "🔴", "min": -1e9, "max": 30,
     "pos": "40–60%", "posMin": 40, "posMax": 60,
     "oneLiner": "多项压力信号共振，优先保护本金"},
    {"key": "defensive", "level": 1, "label": "偏防守", "emoji": "🟠", "min": 30, "max": 45,
     "pos": "60–75%", "posMin": 60, "posMax": 75,
     "oneLiner": "风险在积累，降低进攻性，提高现金/短债"},
    {"key": "neutral", "level": 2, "label": "中性", "emoji": "🟡", "min": 45, "max": 60,
     "pos": "75–90%", "posMin": 75, "posMax": 90,
     "oneLiner": "信号分歧，不追高，按计划执行"},
    {"key": "bullish", "level": 3, "label": "偏多", "emoji": "🟢", "min": 60, "max": 75,
     "pos": "90–100%", "posMin": 90, "posMax": 100,
     "oneLiner": "大方向向好，有个别隐患"},
    {"key": "aggressive", "level": 4, "label": "积极", "emoji": "🟢", "min": 75, "max": 1e9,
     "pos": "100%（可略超配）", "posMin": 100, "posMax": 105,
     "oneLiner": "趋势、经济、信用都支持，正常持有，回调可加"},
]

QUADRANTS: dict[str, dict[str, Any]] = {
    "recovery": {
        "key": "recovery", "label": "复苏（增长↑ 通胀↓）",
        "winners": ["科技", "小盘", "可选消费"], "losers": ["公用事业", "必需消费"],
    },
    "overheat": {
        "key": "overheat", "label": "过热（增长↑ 通胀↑）",
        "winners": ["能源", "材料", "工业", "价值"], "losers": ["长久期成长", "长债"],
    },
    "stagflation": {
        "key": "stagflation", "label": "滞胀（增长↓ 通胀↑）",
        "winners": ["必需消费", "医疗", "短债/现金", "黄金"], "losers": ["小盘", "可选消费"],
    },
    "recession": {
        "key": "recession", "label": "衰退（增长↓ 通胀↓）",
        "winners": ["长期美债", "公用事业", "高质量大盘"], "losers": ["能源", "金融", "小盘"],
    },
}

RULE_BOOK: dict[str, Any] = {
    "pillars": [
        {"id": "trend", "name": "趋势 Trend", "weight": "35%"},
        {"id": "cycle", "name": "周期 Cycle", "weight": "30%"},
        {"id": "risk", "name": "流动性与信用 Risk", "weight": "35%"},
        {"id": "valuation", "name": "估值 Valuation", "weight": "不计入战术分"},
    ],
    "trend": [
        {"name": "标普 vs 200 日均线", "data": "标普 500 日线（FRED SP500）", "up": "在均线上方", "down": "跌破均线 2% 以上"},
        {"name": "200 日均线斜率", "data": "同上", "up": "比 20 个交易日前高", "down": "比 20 个交易日前低"},
        {"name": "板块广度", "data": "11 个 SPDR 行业 ETF 日线", "up": "≥ 8 个在各自 200 日线上方", "down": "≤ 4 个"},
        {"name": "等权 vs 市值加权", "data": "RSP / SPY 3 个月相对表现", "up": "等权不弱于市值加权（上涨面广）", "down": "落后超过 5%（仅靠少数巨头撑）"},
    ],
    "cycle": [
        {"name": "衰退预警", "data": "FRED SAHMREALTIME 萨姆规则", "up": "< 0.3", "down": "≥ 0.5"},
        {"name": "就业边际", "data": "FRED ICSA 初请 4 周均值 vs 52 周低点", "up": "涨幅 < 10%", "down": "涨幅 > 20%"},
        {"name": "经济活动", "data": "FRED CFNAIMA3 芝加哥联储活动指数", "up": "> −0.35", "down": "< −0.7"},
        {"name": "通胀方向", "data": "核心 PCE 3 个月年化 vs 12 个月同比", "up": "3 个月 < 12 个月（降温）", "down": "3 个月比 12 个月高出 0.5pp 以上（再加速）"},
        {"name": "失业方向", "data": "FRED DFEDTARU 最近一次变动 + 10Y−3M（T10Y3M）", "up": "降息周期且曲线正常", "down": "加息中，或倒挂后快速转正（历史上衰退前的典型形态）"},
    ],
    "risk": [
        {"name": "信用利差", "data": "FRED BAMLH0A0HYM2 3 个月变化", "up": "收窄或稳定（3 个月变化 ≤ 0）", "down": "走阔超过 100bp"},
        {"name": "金融条件", "data": "FRED NFCI 芝加哥联储金融条件指数", "up": "< −0.3（宽松）", "down": "> 0（偏紧）"},
        {"name": "波动率期限结构", "data": "FRED VIXCLS / VXVCLS", "up": "< 0.9（平静）", "down": "> 1.0（恐慌倒挂）"},
        {"name": "净流动性", "data": "WALCL − WTREGEN − RRPONTSYD 13 周变化", "up": "增加", "down": "减少超过 3%"},
    ],
    "valuation": [
        {"name": "长期水位", "data": "CAPE 历史分位（1950 年至今与近 20 年两个口径）", "up": "分位越低越便宜", "down": "分位越高越贵"},
        {"name": "10 年预期实际回报", "data": "≈ 1 / CAPE（粗略但经典，区间估计）", "up": "越高越好", "down": "越低越差"},
        {"name": "股债性价比", "data": "ERP = 标普盈利收益率 − 10Y 美债", "up": "越高股越优", "down": "越低股越贵"},
    ],
    "regimes": [
        {"range": "≥ 75", "label": "积极", "emoji": "🟢", "pos": "100%（可略超配）",
         "oneLiner": "趋势、经济、信用都支持，正常持有，回调可加"},
        {"range": "60–75", "label": "偏多", "emoji": "🟢", "pos": "90–100%",
         "oneLiner": "大方向向好，有个别隐患"},
        {"range": "45–60", "label": "中性", "emoji": "🟡", "pos": "75–90%",
         "oneLiner": "信号分歧，不追高，按计划执行"},
        {"range": "30–45", "label": "偏防守", "emoji": "🟠", "pos": "60–75%",
         "oneLiner": "风险在积累，降低进攻性，提高现金/短债"},
        {"range": "< 30", "label": "防守", "emoji": "🔴", "pos": "40–60%",
         "oneLiner": "多项压力信号共振，优先保护本金"},
    ],
    "hysteresis": [
        "档位只在每周五美股收盘后确认一次（北京时间周六 06:00 起）；数据与战术分仍然每天更新。",
        "升档需要分数超过目标档位阈值至少 3 分，或连续 2 周达到阈值；降档同理（低于当前档位下限至少 3 分，或连续 2 周跌破）。",
        "快速熔断：标普跌破 200 日均线 + HY 利差 1 个月走阔超过 100bp + VIX 期限结构倒挂（VIX/3M VIX > 1.0）同时发生，当天直接降到防守档。",
        "估值不参与短期择时，只回答“未来 5–10 年大概能赚多少”，避免“CAPE 一直红灯、错过牛市”。",
    ],
    "compliance": [
        "页面统一使用“模型信号 / 规则输出 / 历史统计”措辞，不构成个股买卖指令。",
        "仓位以“相对你平时的股票仓位”表达，不对个人财务状况做判断。",
        "所有结论旁边均可查看规则与回测，回测不达标则不上线建议。",
    ],
}


# ==================== 基础工具 ====================
def to_series(node: dict[str, Any] | None) -> pd.Series | None:
    if not node:
        return None
    dates = node.get("dates") or []
    values = node.get("values") or []
    if len(dates) < 2 or len(dates) != len(values):
        return None
    s = pd.Series([float(v) for v in values], index=pd.to_datetime(dates)).sort_index()
    s = s[~s.index.duplicated(keep="last")].dropna()
    return s if len(s) >= 2 else None


def monthly_payload(s: pd.Series | None, n: int = 12) -> tuple[list[str], list[float]]:
    if s is None or len(s) == 0:
        return [], []
    try:
        m = s.resample("ME").last().dropna()
    except ValueError:
        m = s.resample("M").last().dropna()
    m = m.tail(n)
    return [d.strftime("%Y-%m") for d in m.index], [round(float(v), 4) for v in m.values]


def value_ago(s: pd.Series, months: int) -> float | None:
    cutoff = s.index[-1] - pd.DateOffset(months=months)
    older = s[s.index <= cutoff]
    if len(older) == 0:
        return None
    return float(older.iloc[-1])


def clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, v))


def regime_for_score(score: float) -> dict[str, Any]:
    if score >= 75:
        return REGIMES[4]
    if score >= 60:
        return REGIMES[3]
    if score >= 45:
        return REGIMES[2]
    if score >= 30:
        return REGIMES[1]
    return REGIMES[0]


def regime_by_key(key: str) -> dict[str, Any]:
    for r in REGIMES:
        if r["key"] == key:
            return r
    return REGIMES[2]


def score_word(score: int) -> str:
    if score >= 75:
        return "强"
    if score >= 60:
        return "偏强"
    if score >= 45:
        return "中性"
    if score >= 30:
        return "偏弱"
    return "弱"


def risk_tone_dir(tone: str | None, up_bad: bool | None = None) -> dict[str, str]:
    """把“边际变化好坏”翻译成风险方向标签：↑ 加速 = 风险上升，↓ 改善 = 风险下降。"""
    if tone == "bad":
        return {"label": "↑ 加速", "tone": "bad"}
    if tone == "good":
        return {"label": "↓ 改善", "tone": "good"}
    return {"label": "→ 平稳", "tone": "flat"}


def make_sub(
    sid: str, pillar: str, name: str, score: int, *, value: str, summary: str,
    series: pd.Series | None = None, labels: list[str] | None = None,
    values: list[float] | None = None, unit: str = "",
    direction: dict[str, str] | None = None,
    rule_up: str = "", rule_down: str = "",
    source: str = "", source_url: str = "", macro_id: str | None = None,
    extra: dict[str, Any] | None = None,
    **kwargs: Any,
) -> dict[str, Any]:
    if series is not None and values is None:
        labels, values = monthly_payload(series, 12)
    out: dict[str, Any] = {
        "id": sid, "pillar": pillar, "name": name, "score": int(score),
        "value": value, "summary": summary,
        "series": values or [], "labels": labels or [],
        "unit": unit,
        "direction": direction or {"label": "→ 平稳", "tone": "flat"},
        "ruleUp": rule_up, "ruleDown": rule_down,
        "source": source, "sourceUrl": source_url,
        "macroId": macro_id,
    }
    if extra:
        out.update(extra)
    if kwargs:
        out.update(kwargs)
    return out


# ==================== 子信号计算 ====================
def evaluate_subsignals(inputs: dict[str, Any], prices: dict[str, Any],
                        macro_items: dict[str, dict[str, Any]],
                        series: dict[str, pd.Series | None]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """返回 (子信号列表, 派生量上下文)。缺失数据的子信号 score=0 并在 summary 中注明。"""
    ctx: dict[str, Any] = {}
    subs: list[dict[str, Any]] = []
    spy_price = prices.get("spy") or {}
    breadth = prices.get("breadth") or {}
    ew = prices.get("equalWeight") or {}
    spy = series.get("SP500")
    if spy is None and spy_price:
        # 价格数据兜底：用 SPY 月度近似（仅当 FRED SP500 缺失时）
        spy = None

    # ---------- ① 趋势 Trend ----------
    if spy is not None and len(spy) >= 200:
        close = float(spy.iloc[-1])
        sma200 = float(spy.rolling(200).mean().iloc[-1])
        sma200_prev = float(spy.rolling(200).mean().iloc[-21])
        pct = (close / sma200 - 1.0) * 100.0
        slope_pct = (sma200 / sma200_prev - 1.0) * 100.0
        ret3m = (close / float(spy.iloc[-64]) - 1.0) * 100.0
        direction = risk_tone_dir("good" if ret3m >= 3 else "bad" if ret3m <= -3 else "flat")
        score = 1 if pct > 0 else (-1 if pct < -2 else 0)
        subs.append(make_sub(
            "t_spy_ma200", "trend", "标普 vs 200 日均线", score,
            value=f"{pct:+.2f}%", series=spy,
            summary=(f"标普 500 收于 {close:,.0f}，较 200 日均线（{sma200:,.0f}）{pct:+.2f}%；"
                     + ("在均线上方。" if pct > 0 else "跌破均线 2% 以上。" if pct < -2 else "略低于均线，尚未触发 −1。")),
            direction=direction, rule_up="在均线上方", rule_down="跌破均线 2% 以上",
            source="FRED: SP500", source_url="https://fred.stlouisfed.org/series/SP500",
            extra={"data": {"pct": pct, "close": close, "sma200": sma200, "ret3m": ret3m}},
        ))
        slope_score = 1 if sma200 > sma200_prev else (-1 if sma200 < sma200_prev else 0)
        subs.append(make_sub(
            "t_ma_slope", "trend", "200 日均线斜率", slope_score,
            value=f"{slope_pct:+.2f}%",
            summary=(f"200 日均线较 20 个交易日前{'上行' if slope_pct > 0 else '下行' if slope_pct < 0 else '持平'}"
                     f"（{slope_pct:+.2f}%），中期趋势{'向好' if slope_score > 0 else '转弱' if slope_score < 0 else '走平'}。"),
            series=spy.rolling(200).mean().dropna(),
            direction=risk_tone_dir("good" if slope_score > 0 else "bad" if slope_score < 0 else "flat"),
            rule_up="比 20 个交易日前高", rule_down="比 20 个交易日前低",
            source="FRED: SP500（200 日均线）", source_url="https://fred.stlouisfed.org/series/SP500",
            extra={"data": {"slopePct": slope_pct}},
        ))
        ctx.update({"spyClose": close, "spyPctVsSma200": pct, "spySma200": sma200, "spyRet3m": ret3m, "spySlopePct": slope_pct})
    else:
        subs.append(make_sub("t_spy_ma200", "trend", "标普 vs 200 日均线", 0,
                             value="—", summary="标普日线数据缺失，本项暂不计分。",
                             rule_up="在均线上方", rule_down="跌破均线 2% 以上", direction={"label": "→ 平稳", "tone": "flat"}))

    if breadth and breadth.get("total"):
        cnt, tot = int(breadth.get("count", 0)), int(breadth.get("total", 11))
        bscore = 1 if cnt >= 8 else (-1 if cnt <= 4 else 0)
        above_names = [s["name"] for s in breadth.get("sectors", []) if s.get("above")]
        below_names = [s["name"] for s in breadth.get("sectors", []) if not s.get("above")]
        hist = breadth.get("series") or []
        prev_cnt = hist[-2] if len(hist) >= 2 else cnt
        bdir = risk_tone_dir("good" if cnt > prev_cnt else "bad" if cnt < prev_cnt else "flat")
        subs.append(make_sub(
            "t_breadth", "trend", "板块广度", bscore,
            value=f"{cnt}/{tot}",
            summary=(f"11 个 SPDR 行业 ETF 中有 {cnt} 个站上各自 200 日均线（{('、'.join(above_names) or '无')}）；"
                     f"未站上：{('、'.join(below_names) or '无')}。"),
            labels=breadth.get("labels") or [], values=hist,
            direction=bdir, rule_up="≥ 8 个在各自 200 日线上方", rule_down="≤ 4 个",
            source="Yahoo Finance：11 个 SPDR 行业 ETF 日线", source_url="https://finance.yahoo.com/quote/SPY",
            extra={"data": {"count": cnt, "total": tot}},
        ))
        ctx.update({"breadthCount": cnt, "breadthTotal": tot, "breadthAbove": above_names, "breadthBelow": below_names,
                    "breadthSectors": breadth.get("sectors", [])})
    else:
        subs.append(make_sub("t_breadth", "trend", "板块广度", 0, value="—",
                             summary="行业 ETF 价格数据缺失，本项暂不计分。",
                             rule_up="≥ 8 个在各自 200 日线上方", rule_down="≤ 4 个"))

    if ew:
        rel = float(ew.get("rel3mPp", 0.0))
        escore = 1 if rel >= 0 else (-1 if rel < -5 else 0)
        rel_hist = ew.get("series") or []
        prev_rel = rel_hist[-2] if len(rel_hist) >= 2 else 100.0
        last_rel = rel_hist[-1] if rel_hist else 100.0
        edir = risk_tone_dir("good" if last_rel > prev_rel else "bad" if last_rel < prev_rel else "flat")
        subs.append(make_sub(
            "t_equal_weight", "trend", "等权 vs 市值加权", escore,
            value=f"{rel:+.2f}pp",
            summary=(f"近 3 个月 RSP（等权）{float(ew.get('rspRet3mPct', 0)):+.2f}% vs SPY（市值加权）"
                     f"{float(ew.get('spyRet3mPct', 0)):+.2f}%，等权相对{('跑赢' if rel >= 0 else '落后')}{abs(rel):.2f}个百分点；"
                     + ("上涨面较广。" if rel >= 0 else "仅靠少数巨头撑盘。" if rel < -5 else "分化尚不极端。")),
            labels=ew.get("labels") or [], values=rel_hist,
            direction=edir, rule_up="等权不弱于市值加权（上涨面广）", rule_down="落后超过 5%（仅靠少数巨头撑）",
            source="Yahoo Finance：RSP / SPY 复权日线", source_url="https://finance.yahoo.com/quote/RSP",
            extra={"data": {"rel3mPp": rel}},
        ))
        ctx.update({"rel3mPp": rel, "rspRet3m": ew.get("rspRet3mPct"), "spyRet3mPrice": ew.get("spyRet3mPct")})
    else:
        subs.append(make_sub("t_equal_weight", "trend", "等权 vs 市值加权", 0, value="—",
                             summary="RSP/SPY 价格数据缺失，本项暂不计分。",
                             rule_up="等权不弱于市值加权（上涨面广）", rule_down="落后超过 5%（仅靠少数巨头撑）"))

    # ---------- ② 周期 Cycle ----------
    # 2.1 萨姆规则
    sahm_s = series.get("SAHMREALTIME")
    if sahm_s is not None:
        v = float(sahm_s.iloc[-1])
        sc = 1 if v < 0.3 else (-1 if v >= 0.5 else 0)
        ago = value_ago(sahm_s, 3)
        diff = None if ago is None else v - ago
        sdir = risk_tone_dir("good" if diff is not None and diff < -0.02 else "bad" if diff is not None and diff > 0.02 else "flat")
        subs.append(make_sub(
            "c_sahm", "cycle", "衰退预警（萨姆规则）", sc,
            value=f"{v:.2f}",
            summary=(f"实际时点萨姆规则指标为 {v:.2f}（<0.3 为安全，≥0.5 触发衰退预警）；"
                     + ("衰退预警未触发。" if v < 0.3 else "已进入衰退预警区间。" if v >= 0.5 else "处于警戒边缘，尚未触发。")),
            series=sahm_s, direction=sdir, rule_up="< 0.3", rule_down="≥ 0.5",
            source="FRED: SAHMREALTIME", source_url="https://fred.stlouisfed.org/series/SAHMREALTIME",
            extra={"data": {"value": v}},
        ))
        ctx["sahm"] = v
    else:
        subs.append(make_sub("c_sahm", "cycle", "衰退预警（萨姆规则）", 0, value="—", summary="萨姆规则数据缺失，本项暂不计分。",
                             rule_up="< 0.3", rule_down="≥ 0.5"))

    # 2.2 初请失业金 4 周均值 vs 52 周低点
    icsa = series.get("ICSA")
    if icsa is not None and len(icsa) >= 60:
        avg4 = icsa.rolling(4).mean()
        latest_avg = float(avg4.iloc[-1])
        low52 = float(avg4.rolling(52).min().iloc[-1])
        rise = (latest_avg / low52 - 1.0) * 100.0 if low52 > 0 else 0.0
        cl = 1 if rise < 10 else (-1 if rise > 20 else 0)
        ago = avg4.iloc[-14] if len(avg4) >= 14 else avg4.iloc[0]
        cdir = risk_tone_dir("good" if latest_avg < float(ago) else "bad" if latest_avg > float(ago) * 1.02 else "flat")
        subs.append(make_sub(
            "c_claims", "cycle", "就业边际（初请失业金）", cl,
            value=f"+{rise:.1f}%",
            summary=(f"初请失业金 4 周均值 {latest_avg/1e5:.2f} 百万人，较 52 周低点（{low52/1e5:.2f} 百万）高出 {rise:.1f}%；"
                     + ("就业市场仍紧。" if rise < 10 else "裁员压力明显上升。" if rise > 20 else "温和抬升。")),
            series=avg4.dropna(), direction=cdir,
            rule_up="较 52 周低点涨幅 < 10%", rule_down="涨幅 > 20%",
            source="FRED: ICSA（4 周均值）", source_url="https://fred.stlouisfed.org/series/ICSA",
            extra={"data": {"risePct": rise}},
        ))
        ctx["claimsRise"] = rise
    else:
        subs.append(make_sub("c_claims", "cycle", "就业边际（初请失业金）", 0, value="—", summary="初请失业金数据缺失，本项暂不计分。",
                             rule_up="较 52 周低点涨幅 < 10%", rule_down="涨幅 > 20%"))

    # 2.3 芝加哥联储活动指数
    cfnai = series.get("CFNAIMA3")
    if cfnai is not None:
        v = float(cfnai.iloc[-1])
        cc = 1 if v > -0.35 else (-1 if v < -0.7 else 0)
        ago = value_ago(cfnai, 3)
        diff = None if ago is None else v - ago
        cdir = risk_tone_dir("good" if diff is not None and diff > 0.05 else "bad" if diff is not None and diff < -0.05 else "flat")
        subs.append(make_sub(
            "c_cfnai", "cycle", "经济活动（CFNAI）", cc,
            value=f"{v:+.2f}",
            summary=(f"芝加哥联储全国活动指数 3 个月均值为 {v:+.2f}（>−0.35 为正常增长，<−0.7 为衰退信号）；"
                     + ("经济动能正常。" if v > -0.35 else "经济动能明显走弱。" if v < -0.7 else "增长低于趋势，但未达衰退阈值。")),
            series=cfnai, direction=cdir, rule_up="> −0.35", rule_down="< −0.7",
            source="FRED: CFNAIMA3", source_url="https://fred.stlouisfed.org/series/CFNAIMA3",
            extra={"data": {"value": v}},
        ))
        ctx["cfnai"] = v
    else:
        subs.append(make_sub("c_cfnai", "cycle", "经济活动（CFNAI）", 0, value="—", summary="CFNAI 数据缺失，本项暂不计分。",
                             rule_up="> −0.35", rule_down="< −0.7"))

    # 2.4 核心 PCE 通胀方向（3 个月年化 vs 12 个月同比）
    pce_raw = series.get("PCEPILFE")
    pce_macro = macro_items.get("pce") or {}
    if pce_raw is not None and len(pce_raw) >= 13:
        latest_pce = float(pce_raw.iloc[-1])
        v12 = value_ago(pce_raw, 12)
        v3 = value_ago(pce_raw, 3)
        if v12 and v3:
            yoy12 = (latest_pce / v12 - 1.0) * 100.0
            ann3 = ((latest_pce / v3) ** 4 - 1.0) * 100.0
            diff = ann3 - yoy12
            ic = 1 if diff < 0 else (-1 if diff > 0.5 else 0)
            m_tone = ((pce_macro.get("trend3m") or {}).get("tone"))
            idir = risk_tone_dir("good" if diff < -0.1 else "bad" if diff > 0.1 else "flat")
            subs.append(make_sub(
                "c_inflation", "cycle", "通胀方向（核心 PCE）", ic,
                value=f"{diff:+.2f}pp",
                summary=(f"核心 PCE 3 个月年化 {ann3:.2f}% vs 12 个月同比 {yoy12:.2f}%（差 {diff:+.2f}pp）；"
                         + ("通胀正在降温。" if diff < 0 else "通胀再加速（3 个月年化高出 12 个月 0.5pp 以上）。" if diff > 0.5 else "通胀动能小幅回升但未达再加速阈值。")),
                series=pce_raw, direction=idir,
                rule_up="3 个月年化 < 12 个月同比（降温）", rule_down="3 个月年化比 12 个月同比高出 0.5pp 以上（再加速）",
                source="FRED: PCEPILFE", source_url="https://fred.stlouisfed.org/series/PCEPILFE",
                macro_id="pce", extra={"data": {"ann3": ann3, "yoy12": yoy12, "diffPp": diff}},
            ))
            ctx.update({"pceAnn3": ann3, "pceYoy12": yoy12, "pceDiffPp": diff, "pceDirectionTone": m_tone})
        else:
            subs.append(make_sub("c_inflation", "cycle", "通胀方向（核心 PCE）", 0, value="—", summary="核心 PCE 历史长度不足，本项暂不计分。",
                                 rule_up="3 个月年化 < 12 个月同比（降温）", rule_down="3 个月年化比 12 个月同比高出 0.5pp 以上（再加速）"))
    else:
        subs.append(make_sub("c_inflation", "cycle", "通胀方向（核心 PCE）", 0, value="—", summary="核心 PCE 原始序列缺失，本项暂不计分。",
                             rule_up="3 个月年化 < 12 个月同比（降温）", rule_down="3 个月年化比 12 个月同比高出 0.5pp 以上（再加速）"))

    # 2.5 联储方向 + 10Y-3M
    ffr = series.get("DFEDTARU")
    curve = series.get("T10Y3M")
    if ffr is not None and curve is not None:
        f_latest = float(ffr.iloc[-1])
        f_6m = value_ago(ffr, 6)
        f_change_6m = 0.0 if f_6m is None else f_latest - f_6m
        # 最近一次变动：找最后一个与当前值不同的历史值
        prior = ffr[ffr.diff().abs() > 1e-9]
        last_move_bps = 0
        last_move_date = ""
        if len(prior) >= 1:
            # prior 的最后一项是发生最近一次变动后的值，其前一个值才是变动前
            idx_pos = ffr.index.get_loc(prior.index[-1])
            if isinstance(idx_pos, int) and idx_pos > 0:
                last_move_bps = int(round((float(ffr.iloc[idx_pos]) - float(ffr.iloc[idx_pos - 1])) * 100))
                last_move_date = ffr.index[idx_pos].strftime("%Y-%m-%d")
        if f_change_6m < -0.01 or last_move_bps < 0:
            fed_state = "easing"
            fed_label = f"最近一次变动 {last_move_date}（{last_move_bps:+d}bp）" if last_move_bps else "处于降息周期"
        elif f_change_6m > 0.01 or last_move_bps > 0:
            fed_state = "tightening"
            fed_label = f"最近一次变动 {last_move_date}（{last_move_bps:+d}bp）" if last_move_bps else "处于加息周期"
        else:
            fed_state = "flat"
            fed_label = "按兵不动"
        curve_latest = float(curve.iloc[-1])
        c12 = curve[curve.index >= curve.index[-1] - pd.DateOffset(months=12)]
        inverted_recently = bool((c12 < 0).any()) if len(c12) else False
        curve_min12 = float(c12.min()) if len(c12) else curve_latest
        rapid_uninvert = inverted_recently and curve_latest > 0.25
        if fed_state == "easing" and curve_latest > 0:
            fc = 1
            fc_summary = "处于降息周期且 10Y−3M 曲线为正，政策与曲线环境友好。"
        elif fed_state == "tightening":
            fc = -1
            fc_summary = f"联储处于加息/收紧方向（{fed_label}），对估值形成压制。"
        elif rapid_uninvert:
            fc = -1
            fc_summary = (f"10Y−3M 曾在近 12 个月倒挂（最低 {curve_min12:+.2f}%）后快速转正至 {curve_latest:+.2f}%，"
                          "历史上是衰退前的典型形态。")
        else:
            fc = 0
            fc_summary = f"联储{fed_label}，10Y−3M 曲线 {curve_latest:+.2f}%，方向信号中性。"
        fdir = risk_tone_dir("good" if fc > 0 else "bad" if fc < 0 else (
            "good" if curve_latest > 0.5 else "bad" if curve_latest < 0 else "flat"))
        subs.append(make_sub(
            "c_fed", "cycle", "联储方向（利率与曲线）", fc,
            value=f"{f_latest:.2f}% / {curve_latest:+.2f}%",
            summary=f"联邦基金上限 {f_latest:.2f}%，{fed_label}；10Y−3M 利差 {curve_latest:+.2f}%。{fc_summary}",
            series=curve, direction=fdir,
            rule_up="降息周期且 10Y−3M 曲线正常", rule_down="加息中，或倒挂后快速转正",
            source="FRED: DFEDTARU / T10Y3M", source_url="https://fred.stlouisfed.org/series/T10Y3M",
            macro_id="fedfunds",
            extra={"data": {"fedFunds": f_latest, "fedState": fed_state, "lastMoveBps": last_move_bps,
                            "lastMoveDate": last_move_date, "curve10y3m": curve_latest,
                            "invertedRecently": inverted_recently, "curveMin12": curve_min12}},
        ))
        ctx.update({"fedFunds": f_latest, "fedState": fed_state, "fedLabel": fed_label,
                    "fedLastMoveBps": last_move_bps, "fedLastMoveDate": last_move_date,
                    "curve10y3m": curve_latest, "invertedRecently": inverted_recently})
    else:
        subs.append(make_sub("c_fed", "cycle", "联储方向（利率与曲线）", 0, value="—",
                             summary="利率或曲线数据缺失，本项暂不计分。", rule_up="降息周期且曲线正常", rule_down="加息中，或倒挂后快速转正"))

    # ---------- ③ 流动性与信用 Risk ----------
    # 3.1 信用利差（HY OAS 3 个月变化）
    hy = series.get("BAMLH0A0HYM2")
    hy_macro = macro_items.get("hyoas") or {}
    if hy is not None:
        latest_hy = float(hy.iloc[-1])
        p3 = value_ago(hy, 3)
        p1 = value_ago(hy, 1)
        chg3_bp = 0.0 if p3 is None else (latest_hy - p3) * 100.0
        chg1_bp = 0.0 if p1 is None else (latest_hy - p1) * 100.0
        rc = 1 if chg3_bp <= 0 else (-1 if chg3_bp > 100 else 0)
        rdir = risk_tone_dir("good" if chg3_bp < -5 else "bad" if chg3_bp > 5 else "flat")
        lr = hy_macro.get("longRef") or {}
        long_txt = f"长期参照（BAA 利差 30 年分位）：{lr.get('label','—')}（{lr.get('percentile','—')}% 分位）" if lr else ""
        subs.append(make_sub(
            "r_hy", "risk", "信用利差（HY OAS）", rc,
            value=f"{latest_hy:.2f}%",
            summary=(f"高收益债利差 {latest_hy:.2f}%，近 3 个月变化 {chg3_bp:+.0f}bp（1 个月 {chg1_bp:+.0f}bp）；"
                     + ("信用利差收窄或稳定。" if chg3_bp <= 0 else "信用利差走阔超过 100bp，信用压力上升。" if chg3_bp > 100 else "信用利差小幅走阔，未达 100bp 阈值。")
                     + (f"{long_txt}。" if long_txt else "")),
            series=hy, direction=rdir, rule_up="3 个月变化 ≤ 0（收窄或稳定）", rule_down="3 个月走阔超过 100bp",
            source="FRED: BAMLH0A0HYM2", source_url="https://fred.stlouisfed.org/series/BAMLH0A0HYM2",
            macro_id="hyoas", longRef=lr or None,
            extra={"data": {"value": latest_hy, "chg3mBp": chg3_bp, "chg1mBp": chg1_bp}},
        ))
        ctx.update({"hyValue": latest_hy, "hyChg3mBp": chg3_bp, "hyChg1mBp": chg1_bp})
    else:
        subs.append(make_sub("r_hy", "risk", "信用利差（HY OAS）", 0, value="—", summary="高收益债利差数据缺失，本项暂不计分。",
                             rule_up="3 个月变化 ≤ 0", rule_down="3 个月走阔超过 100bp"))

    # 3.2 金融条件 NFCI
    nfci = series.get("NFCI")
    if nfci is not None:
        v = float(nfci.iloc[-1])
        nc = 1 if v < -0.3 else (-1 if v > 0 else 0)
        ago = value_ago(nfci, 3)
        diff = None if ago is None else v - ago
        ndir = risk_tone_dir("good" if diff is not None and diff < -0.02 else "bad" if diff is not None and diff > 0.02 else "flat")
        subs.append(make_sub(
            "r_nfci", "risk", "金融条件（NFCI）", nc,
            value=f"{v:+.2f}",
            summary=(f"芝加哥联储金融条件指数 {v:+.2f}（<−0.3 为宽松，>0 为偏紧）；"
                     + ("金融条件宽松。" if v < -0.3 else "金融条件偏紧。" if v > 0 else "金融条件中性偏松。")),
            series=nfci, direction=ndir, rule_up="< −0.3（宽松）", rule_down="> 0（偏紧）",
            source="FRED: NFCI", source_url="https://fred.stlouisfed.org/series/NFCI",
            extra={"data": {"value": v}},
        ))
        ctx["nfci"] = v
    else:
        subs.append(make_sub("r_nfci", "risk", "金融条件（NFCI）", 0, value="—", summary="NFCI 数据缺失，本项暂不计分。",
                             rule_up="< −0.3（宽松）", rule_down="> 0（偏紧）"))

    # 3.3 波动率期限结构 VIX / VXV
    vix_s, vxv_s = series.get("VIXCLS"), series.get("VXVCLS")
    if vix_s is not None and vxv_s is not None:
        vix_v, vxv_v = float(vix_s.iloc[-1]), float(vxv_s.iloc[-1])
        ratio = vix_v / vxv_v if vxv_v else 0.0
        vc = 1 if ratio < 0.9 else (-1 if ratio > 1.0 else 0)
        aligned = pd.concat([vix_s.rename("vix"), vxv_s.rename("vxv")], axis=1).dropna()
        ratio_hist = (aligned["vix"] / aligned["vxv"]).dropna()
        ago = value_ago(ratio_hist, 1) if len(ratio_hist) > 20 else None
        vdir = risk_tone_dir("good" if ago is not None and ratio < ago - 0.02 else "bad" if ago is not None and ratio > ago + 0.02 else "flat")
        subs.append(make_sub(
            "r_vix_term", "risk", "波动率期限结构（VIX/3M VIX）", vc,
            value=f"{ratio:.2f}",
            summary=(f"VIX {vix_v:.2f} / 3 个月 VIX {vxv_v:.2f} = {ratio:.2f}；"
                     + ("期限结构平静（<0.9）。" if ratio < 0.9 else "恐慌倒挂（>1.0），市场为短期风险定价更高。" if ratio > 1.0 else "处于中性区间。")),
            series=ratio_hist, direction=vdir, rule_up="< 0.9（平静）", rule_down="> 1.0（恐慌倒挂）",
            source="FRED: VIXCLS / VXVCLS", source_url="https://fred.stlouisfed.org/series/VIXCLS",
            extra={"data": {"vix": vix_v, "vxv": vxv_v, "ratio": ratio}},
        ))
        ctx.update({"vix": vix_v, "vxv": vxv_v, "vixRatio": ratio})
    else:
        subs.append(make_sub("r_vix_term", "risk", "波动率期限结构（VIX/3M VIX）", 0, value="—",
                             summary="VIX 期限结构数据缺失，本项暂不计分。", rule_up="< 0.9（平静）", rule_down="> 1.0（恐慌倒挂）"))

    # 3.4 净流动性（WALCL − WTREGEN − RRPONTSYD）13 周变化
    walcl, wtregen, rrp = series.get("WALCL"), series.get("WTREGEN"), series.get("RRPONTSYD")
    if walcl is not None and wtregen is not None and rrp is not None:
        try:
            w = walcl.resample("W-FRI").last().ffill() / 1000.0
            t = wtregen.resample("W-FRI").last().ffill() / 1000.0
            r = rrp.resample("W-FRI").last().ffill()
            net = (w - t - r).dropna()
            if len(net) >= 14:
                latest_net = float(net.iloc[-1])
                prior_net = float(net.iloc[-14])
                chg_pct = (latest_net / prior_net - 1.0) * 100.0 if prior_net else 0.0
                lc = 1 if latest_net > prior_net else (-1 if chg_pct < -3 else 0)
                ldir = risk_tone_dir("good" if chg_pct > 0.3 else "bad" if chg_pct < -0.3 else "flat")
                subs.append(make_sub(
                    "r_netliq", "risk", "净流动性（13 周变化）", lc,
                    value=f"{chg_pct:+.1f}%",
                    summary=(f"美联储总资产 − 财政部账户 − 隔夜逆回购 = ${latest_net:,.0f}B，13 周变化 {chg_pct:+.1f}%；"
                             + ("净流动性增加。" if latest_net > prior_net else "净流动性减少超过 3%。" if chg_pct < -3 else "净流动性小幅回落。")),
                    series=net, direction=ldir, rule_up="13 周增加", rule_down="13 周减少超过 3%",
                    source="FRED: WALCL / WTREGEN / RRPONTSYD", source_url="https://fred.stlouisfed.org/series/WALCL",
                    macro_id="walcl",
                    extra={"data": {"netBn": latest_net, "chg13wPct": chg_pct}},
                ))
                ctx.update({"netLiqBn": latest_net, "netLiqChg13wPct": chg_pct})
            else:
                raise RuntimeError("weekly net liquidity series too short")
        except Exception as exc:  # noqa: BLE001
            subs.append(make_sub("r_netliq", "risk", "净流动性（13 周变化）", 0, value="—",
                                 summary=f"net liquidity 序列不足，本项暂不计分（{exc}）。",
                                 rule_up="13 周增加", rule_down="13 周减少超过 3%"))
    else:
        subs.append(make_sub("r_netliq", "risk", "净流动性（13 周变化）", 0, value="—",
                             summary="净流动性序列缺失，本项暂不计分。", rule_up="13 周增加", rule_down="13 周减少超过 3%"))

    return subs, ctx


# ==================== 支柱 / 战术分 / 档位 ====================
def pillar_scores(subs: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for p in PILLARS:
        p_subs = [s for s in subs if s["pillar"] == p["id"]]
        if not p_subs:
            out[p["id"]] = {"score": 50, "mean": 0.0, "signalCount": 0}
            continue
        mean = sum(s["score"] for s in p_subs) / len(p_subs)
        score = int(round((mean + 1.0) / 2.0 * 100.0))
        out[p["id"]] = {"score": clamp(score, 0, 100), "mean": round(mean, 4), "signalCount": len(p_subs)}
    return out


def compute_tactical(scores: dict[str, dict[str, Any]]) -> int:
    total = 0.0
    for p in PILLARS:
        if p["weight"] > 0:
            total += scores[p["id"]]["score"] * p["weight"] / 100.0
    return int(round(total))


def build_pillar_reasons(scores: dict[str, dict[str, Any]], ctx: dict[str, Any],
                         subs_by_id: dict[str, dict[str, Any]], valuation: dict[str, Any]) -> dict[str, str]:
    reasons: dict[str, str] = {}
    # 趋势
    if "spyPctVsSma200" in ctx:
        t = f"标普{'高于' if ctx['spyPctVsSma200'] >= 0 else '低于'} 200 日均线 {abs(ctx['spyPctVsSma200']):.1f}%"
        t += f"，{ctx.get('breadthCount','—')}/{ctx.get('breadthTotal','—')} 个板块站上均线"
        t += f"，等权相对市值加权 {ctx.get('rel3mPp', 0):+.1f}pp"
        if ctx.get("spySlopePct", 0) < 0:
            t += "，但 200 日均线已走平转弱"
        reasons["trend"] = t + "。"
    else:
        reasons["trend"] = "标普日线数据缺失。"
    # 周期
    parts: list[str] = []
    if "pceDiffPp" in ctx:
        parts.append(f"核心 PCE 3 个月年化 {ctx['pceAnn3']:.2f}%（较 12 个月同比 {ctx['pceDiffPp']:+.2f}pp）")
    if "fedState" in ctx:
        fed_word = {"easing": "降息周期", "tightening": "加息中", "flat": "按兵不动"}[ctx["fedState"]]
        parts.append(f"联储{fed_word}，10Y−3M {ctx['curve10y3m']:+.2f}%")
    if "sahm" in ctx:
        parts.append(f"萨姆规则 {ctx['sahm']:.2f}")
    if "claimsRise" in ctx:
        parts.append(f"初请较 52 周低点 +{ctx['claimsRise']:.0f}%")
    if "cfnai" in ctx:
        parts.append(f"CFNAI {ctx['cfnai']:+.2f}")
    reasons["cycle"] = "；".join(parts) + "。" if parts else "周期数据缺失。"
    # 风险
    parts = []
    if "hyValue" in ctx:
        parts.append(f"HY OAS {ctx['hyValue']:.2f}%（3 个月 {ctx['hyChg3mBp']:+.0f}bp）")
    if "nfci" in ctx:
        parts.append(f"NFCI {ctx['nfci']:+.2f}")
    if "vixRatio" in ctx:
        parts.append(f"VIX/3M VIX {ctx['vixRatio']:.2f}")
    if "netLiqChg13wPct" in ctx:
        parts.append(f"净流动性 13 周 {ctx['netLiqChg13wPct']:+.1f}%")
    reasons["risk"] = "；".join(parts) + "。" if parts else "信用/流动性数据缺失。"
    # 估值
    reasons["valuation"] = (
        f"CAPE {valuation['cape']:.1f}x（1950 年以来 {valuation['percentile1950']}% 分位），"
        f"10 年预期实际回报约 {valuation['expected10yRealReturnPct']:.1f}%，ERP {valuation['erp']:+.2f}%。"
    )
    return reasons


def build_valuation(inputs: dict[str, Any], macro_items: dict[str, dict[str, Any]]) -> dict[str, Any]:
    cape_node = (inputs.get("shiller") or {}).get("CAPE") or {}
    s = to_series(cape_node)
    cape_macro = macro_items.get("cape") or {}
    cape = float(cape_macro.get("rawValue") or (float(s.iloc[-1]) if s is not None and len(s) else 0.0))
    pct1950, pct20 = 0, 0
    if s is not None and len(s) > 24:
        latest_idx = s.index[-1]
        sub50 = s[s.index >= pd.Timestamp("1950-01-01")]
        if len(sub50) == 0:
            sub50 = s
        pct1950 = int(round(float((sub50 <= cape).mean()) * 100))
        win20 = s[s.index >= latest_idx - pd.DateOffset(years=20)]
        if len(win20) >= 24:
            pct20 = int(round(float((win20 <= cape).mean()) * 100))
        else:
            pct20 = pct1950
    if pct1950 >= 90:
        water = "极贵"
    elif pct1950 >= 70:
        water = "偏贵"
    elif pct1950 >= 40:
        water = "中性"
    elif pct1950 >= 20:
        water = "偏低"
    else:
        water = "便宜"
    erp_macro = macro_items.get("erp") or {}
    erp = float(erp_macro.get("rawValue", 0.0))
    exp_ret = 100.0 / cape if cape > 0 else 0.0
    labels, values = monthly_payload(s, 12) if s is not None else ([], [])
    return {
        "cape": round(cape, 2),
        "capeValue": cape_macro.get("value") or f"{cape:.1f}x",
        "percentile1950": pct1950,
        "percentile20y": pct20,
        "expected10yRealReturnPct": round(exp_ret, 2),
        "erp": round(erp, 2),
        "erpValue": erp_macro.get("value") or f"{erp:+.2f}%",
        "water": water,
        "waterLabel": f"{water}（{pct1950}% 分位）",
        "series": values,
        "labels": labels,
    }


def build_quadrant(ctx: dict[str, Any]) -> dict[str, Any]:
    growth_parts = []
    if "sahm" in ctx:
        growth_parts.append(1 if ctx["sahm"] < 0.3 else -1 if ctx["sahm"] >= 0.5 else 0)
    if "claimsRise" in ctx:
        growth_parts.append(1 if ctx["claimsRise"] < 10 else -1 if ctx["claimsRise"] > 20 else 0)
    if "cfnai" in ctx:
        growth_parts.append(1 if ctx["cfnai"] > -0.35 else -1 if ctx["cfnai"] < -0.7 else 0)
    growth_score = sum(growth_parts) / len(growth_parts) if growth_parts else 0.0
    if growth_score >= 0.25:
        growth = "up"
    elif growth_score <= -0.25:
        growth = "down"
    else:
        growth = "flat"
    diff = ctx.get("pceDiffPp", 0.0)
    if diff > 0.25:
        inflation = "up"
    elif diff < -0.25:
        inflation = "down"
    else:
        inflation = "flat"
    # 归入四象限：增长平坦按通胀方向归类（通胀降温→复苏/衰退，升温→过热/滞胀）
    g_up = growth == "up" or (growth == "flat" and not (inflation == "down" and growth_score < 0))
    if growth == "flat":
        g_up = growth_score >= 0
    i_up = inflation == "up" or (inflation == "flat" and diff >= 0)
    if g_up and not i_up:
        key = "recovery"
    elif g_up and i_up:
        key = "overheat"
    elif not g_up and i_up:
        key = "stagflation"
    else:
        key = "recession"
    q = dict(QUADRANTS[key])
    q["shortLabel"] = {"recovery": "复苏", "overheat": "过热", "stagflation": "滞胀", "recession": "衰退"}[key]
    q.update({
        "growth": growth, "inflation": inflation, "growthScore": round(growth_score, 3),
        "inflationDiffPp": round(diff, 2),
        "growthLabel": {"up": "增长↑", "down": "增长↓", "flat": "增长→"}[growth],
        "inflationLabel": {"up": "通胀↑", "down": "通胀↓", "flat": "通胀→"}[inflation],
        "note": "象限由周期支柱中的增长与通胀子信号合成；历史风格/行业统计来自 1990 年以来回测口径。",
    })
    return q


# ==================== 历史状态 / 防抖 ====================
def week_id_of(friday_date) -> str:
    return friday_date.strftime("%Y-%m-%d")


def weekly_check_status(now_bj: datetime) -> tuple[str, bool]:
    """返回 (最近一个已收盘周五的 week_id, 当前是否已进入该周的确认窗口)。"""
    d = now_bj.date()
    days_since_fri = (d.weekday() - 4) % 7
    friday = d - timedelta(days=days_since_fri)
    window_start = datetime(friday.year, friday.month, friday.day, tzinfo=CST) + timedelta(days=1, hours=6)
    return week_id_of(friday), now_bj >= window_start


def next_confirm_label(now_bj: datetime) -> str:
    d = now_bj.date()
    days_since_fri = (d.weekday() - 4) % 7
    friday = d - timedelta(days=days_since_fri)
    window_start = datetime(friday.year, friday.month, friday.day, tzinfo=CST) + timedelta(days=1, hours=6)
    if now_bj < window_start:
        target = friday
    else:
        target = friday + timedelta(days=7)
    return f"{target.month}/{target.day}（周五）美股收盘后"


def apply_confirmation(raw_score: int, subs: list[dict[str, Any]], now_bj: datetime,
                       state: dict[str, Any], circuit: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    """根据防抖规则更新 state，返回 (确认档位 key, 结果信息)。"""
    st = json.loads(json.dumps(state)) if state else {}
    st.setdefault("confirmedRegime", None)
    st.setdefault("history", [])
    if st.get("confirmedRegime") is None:
        st["confirmedRegime"] = regime_for_score(raw_score)["key"]
        st["confirmedAt"] = week_id_of(now_bj.date())
        st["lastWeeklyCheck"] = None
        st["lastWeekRawScore"] = raw_score
        st["prevScore"] = raw_score
        st["pendingRegime"] = None
        st["pendingCount"] = 0
        st["prevSubSignals"] = {s["id"]: s["score"] for s in subs}
        st["prevPillarScores"] = {}

    wid, ready = weekly_check_status(now_bj)
    info: dict[str, Any] = {"weeklyDue": ready and st.get("lastWeeklyCheck") != wid, "changed": False}
    cur_key = st["confirmedRegime"]

    # 快速熔断：每天都可以触发
    if circuit.get("active") and cur_key != "defense":
        st["lastChange"] = {"from": cur_key, "to": "defense", "date": now_bj.strftime("%Y-%m-%d"),
                            "reason": "快速熔断：标普跌破 200 日均线 + HY 利差 1 个月走阔超 100bp + VIX 期限结构倒挂"}
        st["confirmedRegime"] = "defense"
        st["pendingRegime"] = None
        st["pendingCount"] = 0
        cur_key = "defense"
        info["changed"] = True
        info["reason"] = "circuit_breaker"
        st["circuitBreak"] = {"active": True, "date": now_bj.strftime("%Y-%m-%d"),
                              "reasons": circuit.get("reasons", [])}
    elif circuit.get("active"):
        st["circuitBreak"] = {"active": True, "date": now_bj.strftime("%Y-%m-%d"),
                              "reasons": circuit.get("reasons", [])}
    else:
        st["circuitBreak"] = {"active": False, "date": None, "reasons": []}

    if info["weeklyDue"]:
        prev_score = st.get("lastWeekRawScore")
        target = regime_for_score(raw_score)
        cur = regime_by_key(cur_key)
        moved = None
        reason = ""
        if target["key"] != cur["key"]:
            up = target["level"] > cur["level"]
            if up:
                threshold = target["min"]
                margin = raw_score - threshold
            else:
                threshold = cur["min"]
                margin = threshold - raw_score
            if margin >= 3:
                moved = target
                reason = f"分数越过阈值 {margin:+.0f} 分（≥3 分）"
            else:
                if st.get("pendingRegime") == target["key"]:
                    st["pendingCount"] = int(st.get("pendingCount") or 0) + 1
                else:
                    st["pendingRegime"] = target["key"]
                    st["pendingCount"] = 1
                if st["pendingCount"] >= 2:
                    moved = target
                    reason = "连续 2 周达到阈值"
                else:
                    reason = f"目标档位 {target['label']} 仅超过阈值 {margin:+.0f} 分，等待连续 2 周确认"
                    # 未满足 +3 且不足 2 周：保持原档位，但 pending 记录已在上方写入
        else:
            st["pendingRegime"] = None
            st["pendingCount"] = 0

        if moved is not None:
            st["lastChange"] = {"from": cur_key, "to": moved["key"], "date": now_bj.strftime("%Y-%m-%d"), "reason": reason}
            st["confirmedRegime"] = moved["key"]
            cur_key = moved["key"]
            st["pendingRegime"] = None
            st["pendingCount"] = 0
            info["changed"] = True
            info["reason"] = reason
        elif target["key"] != cur["key"]:
            info["pending"] = {"regime": target["key"], "label": target["label"],
                               "count": st.get("pendingCount", 0), "note": reason}

        st["lastWeeklyCheck"] = wid
        st["confirmedAt"] = wid
        st["prevScore"] = prev_score
        st["lastWeekRawScore"] = raw_score
        st["prevSubSignals"] = {s["id"]: s["score"] for s in subs}
        st["history"] = (st.get("history") or [])[-25:] + [{
            "date": wid, "score": raw_score, "regime": cur_key,
        }]
    return cur_key, {"state": st, "info": info}


# ==================== 文案与建议 ====================
def _sub_phrase(s: dict[str, Any], ctx: dict[str, Any]) -> str | None:
    """把一个子信号翻译成一句人话数据点（不判断好坏，只描述当前读数）。"""
    sid = s["id"]
    if sid == "t_spy_ma200":
        p = ctx.get("spyPctVsSma200")
        if p is None:
            return None
        return f"标普{'高于' if p >= 0 else '低于'} 200 日均线 {abs(p):.1f}%"
    if sid == "t_ma_slope":
        p = ctx.get("spySlopePct")
        if p is None:
            return None
        return "200 日均线向上" if p >= 0 else "200 日均线仍在下行"
    if sid == "t_breadth":
        c, t = ctx.get("breadthCount"), ctx.get("breadthTotal")
        if c is None:
            return None
        return f"{c}/{t} 个行业站上 200 日均线"
    if sid == "t_equal_weight":
        r = ctx.get("rel3mPp")
        if r is None:
            return None
        return f"等权近 3 个月{'跑赢' if r >= 0 else '落后'}市值加权 {abs(r):.1f}pp"
    if sid == "c_sahm":
        v = ctx.get("sahm")
        if v is None:
            return None
        tag = "（未触发衰退预警）" if v < 0.3 else ("（触发衰退预警）" if v >= 0.5 else "（警戒边缘）")
        return f"萨姆规则 {v:.2f}{tag}"
    if sid == "c_claims":
        r = ctx.get("claimsRise")
        if r is None:
            return None
        return "初请接近 52 周低点" if r < 1 else f"初请较 52 周低点 +{r:.0f}%"
    if sid == "c_cfnai":
        v = ctx.get("cfnai")
        return None if v is None else f"CFNAI {v:+.2f}"
    if sid == "c_inflation":
        d, a = ctx.get("pceDiffPp"), ctx.get("pceAnn3")
        if d is None or a is None:
            return None
        if d > 0.25:
            return f"核心 PCE 3 个月年化 {a:.1f}% 高于 12 个月同比 {d:+.1f}pp"
        if d < -0.25:
            return f"核心 PCE 3 个月年化 {a:.1f}% 低于 12 个月同比（通胀降温）"
        return f"核心 PCE 通胀动能 {d:+.1f}pp"
    if sid == "c_fed":
        state = ctx.get("fedState")
        last, bps, curve = ctx.get("fedLastMoveDate"), ctx.get("fedLastMoveBps"), ctx.get("curve10y3m")
        if state == "tightening":
            if bps and bps > 0 and last:
                return f"联储重启加息（{last} {bps:+d}bp）"
            return "联储处于紧缩方向"
        if state == "easing":
            return "联储处于降息周期"
        if ctx.get("invertedRecently") and curve is not None and curve > 0.25:
            return f"10Y−3M 倒挂后转正至 {curve:+.2f}%"
        return "联储按兵不动"
    if sid == "r_hy":
        c, v = ctx.get("hyChg3mBp"), ctx.get("hyValue")
        if c is None or v is None:
            return None
        if c > 50:
            return f"HY 利差 3 个月走阔 {c:.0f}bp（当前 {v:.2f}%）"
        if c < -5:
            return f"HY 利差 3 个月收窄 {abs(c):.0f}bp（当前 {v:.2f}%）"
        return f"HY 利差 3 个月基本持平（{v:.2f}%）"
    if sid == "r_nfci":
        v = ctx.get("nfci")
        return None if v is None else f"NFCI {v:+.2f}"
    if sid == "r_vix_term":
        r = ctx.get("vixRatio")
        return None if r is None else f"VIX/3M VIX {r:.2f}"
    if sid == "r_netliq":
        c = ctx.get("netLiqChg13wPct")
        return None if c is None else f"净流动性 13 周 {c:+.1f}%"
    return None


def build_narrative(subs: list[dict[str, Any]], scores: dict[str, dict[str, Any]], ctx: dict[str, Any],
                    valuation: dict[str, Any], regime: dict[str, Any], score: int) -> dict[str, Any]:
    """固定三段式结论文案：利空 / 利多 / 结论，每段一句话；估值规则单独一行，不混进多空。"""
    bears: list[str] = []
    bulls: list[str] = []
    for s in subs:
        phrase = _sub_phrase(s, ctx)
        if phrase is None:
            continue
        if s["score"] < 0:
            bears.append(phrase)
        elif s["score"] > 0:
            bulls.append(phrase)

    def join_items(items: list[str], limit: int = 4) -> str:
        if not items:
            return ""
        head = "、".join(items[:limit])
        if len(items) > limit:
            head += f"等 {len(items)} 项"
        return head

    b_txt = (join_items(bears) + "。") if bears else "暂无明显利空子信号。"
    g_txt = (join_items(bulls) + "。") if bulls else "暂无明显利多子信号。"
    n_bear, n_bull = len(bears), len(bulls)
    rk = regime["key"]
    tail = {
        "aggressive": "回调可加",
        "bullish": "不追高",
        "neutral": "不追高、按计划执行",
        "defensive": "降低进攻性、留足现金/短债",
        "defense": "优先保护本金",
    }[rk]
    if rk in ("aggressive", "bullish") and n_bear >= 3:
        action = f"已有 {n_bear} 项风险信号触发但未达降档阈值，按平时股票仓位的 {regime['pos']} 持有、{tail}"
    elif rk in ("defensive", "defense"):
        action = f"按平时股票仓位的 {regime['pos']} 执行、{tail}"
    else:
        action = f"按平时股票仓位的 {regime['pos']} 执行、{tail}"
    c_txt = f"战术分 {score}（{n_bull} 项利多 / {n_bear} 项利空），落在{regime['label']}档——{action}。"
    text = f"利空：{b_txt} 利多：{g_txt} 结论：{c_txt}"
    val_rule = ("估值只限制仓位上限、不参与择时（不计入战术分）："
                f"估值 {valuation['waterLabel']}，10 年预期实际回报约 {valuation['expected10yRealReturnPct']:.1f}%；"
                f"战术分由趋势 {scores['trend']['score']} / 周期 {scores['cycle']['score']} / 流动性与信用 {scores['risk']['score']} 加权得出。")
    return {
        "bearish": b_txt,
        "bullish": g_txt,
        "conclusion": c_txt,
        "text": text,
        "counts": {"bull": n_bull, "bear": n_bear, "neutral": len(subs) - n_bull - n_bear},
        "valuationRule": val_rule,
    }


def build_investor_advice(regime: dict[str, Any], valuation: dict[str, Any], quadrant: dict[str, Any],
                          narrative: dict[str, Any]) -> list[dict[str, Any]]:
    pct = valuation["percentile1950"]
    cape_txt = f"CAPE {valuation['cape']:.1f}x（1950 年以来 {pct}% 分位，近 20 年 {valuation['percentile20y']}% 分位）"
    ret_txt = f"10 年预期实际回报约 {valuation['expected10yRealReturnPct']:.1f}%（≈1/CAPE，粗略估计）"
    erp_txt = f"股债性价比 ERP {valuation['erp']:+.2f}%"
    if pct >= 90:
        dca_short = f"估值极贵（{pct}% 分位）：定投不停，新增金额降到平时的 60–80%。"
        dca = (f"估值处于历史极高位（{cape_txt}，{ret_txt}）：定投不要停，"
               "但可把新增金额降到平时的 60–80%，或把一部分转入短债/货币等待更好赔率。")
    elif pct >= 70:
        dca_short = f"估值偏贵（{pct}% 分位）：定投照常，金额可略降至 80–90%。"
        dca = (f"估值偏贵（{cape_txt}，{ret_txt}）：定投照常但金额可略降至 80–90%，不额外加杠杆。")
    elif pct >= 40:
        dca_short = f"估值中性（{pct}% 分位）：按原计划定投即可。"
        dca = (f"估值中性（{cape_txt}，{ret_txt}）：按原计划定投即可，无需因为短期档位改变定投节奏。")
    elif pct >= 20:
        dca_short = f"估值偏低（{pct}% 分位）：保持或略加大定投金额。"
        dca = (f"估值偏低（{cape_txt}，{ret_txt}）：可保持或略加大定投金额（1.1–1.3 倍）。")
    else:
        dca_short = f"估值便宜（{pct}% 分位）：可加大定投金额至 1.2–1.5 倍。"
        dca = (f"估值便宜（{cape_txt}，{ret_txt}）：历史赔率占优，可加大定投金额（1.2–1.5 倍）。")

    swing_short = f"{regime['emoji']} {regime['label']}档：按平时股票仓位的 {regime['pos']} 执行。"
    swing = (f"当前结论：{narrative['conclusion']} "
             f"档位每周五美股收盘后确认一次，只在档位变化或触发快速熔断时调整，避免日内频繁交易。"
             f"相对仓位以“你平时正常的股票仓位”为 100% 基准，不是绝对仓位建议。")

    qlabel = quadrant.get("shortLabel") or quadrant["label"].split("（")[0]
    pick_short = f"{qlabel}象限：占优 {'、'.join(quadrant['winners'][:3])}；避开 {'、'.join(quadrant['losers'][:2])}。"
    pick = (f"增长 × 通胀落在「{quadrant['label']}」象限：历史上相对占优 {('、'.join(quadrant['winners']))}；"
            f"相对落后 {('、'.join(quadrant['losers']))}。可用档位控制总仓位，在占优方向里挑 ETF / 个股，"
            "当前避开落后方向；四象限为风格倾向框架，只到行业/风格层面，不构成个股买卖指令。")

    return [
        {"key": "dca", "title": "定投 / 长期持有", "subtitle": "看长期水位",
         "short": dca_short, "body": dca,
         "points": [cape_txt, ret_txt, erp_txt,
                    "估值只限制仓位上限，不参与短期择时；档位变化不改变长期定投计划本身。"]},
        {"key": "swing", "title": "调仓位 / 波段", "subtitle": "按档位执行",
         "short": swing_short, "body": swing,
         "points": [narrative["conclusion"],
                    f"相对仓位：平时股票仓位的 {regime['pos']}（档位 {regime['label']}）。",
                    "确认频率：每周五美股收盘后；快速熔断条件同时满足时当天降档。",
                    "升/降档防抖：超过阈值 3 分或连续 2 周达到阈值。"]},
        {"key": "pick", "title": "挑 ETF / 个股", "subtitle": "看增长 × 通胀象限",
         "short": pick_short, "body": pick,
         "points": [f"当前象限：{quadrant['label']}（{quadrant['growthLabel']} / {quadrant['inflationLabel']}）。",
                    f"历史相对占优：{('、'.join(quadrant['winners']))}。",
                    f"历史相对落后：{('、'.join(quadrant['losers']))}。",
                    "只到行业/风格层面；不提供个股买卖指令。"]},
    ]


def build_changes(subs: list[dict[str, Any]], prev_map: dict[str, int]) -> list[dict[str, Any]]:
    changes: list[dict[str, Any]] = []
    score_word_map = {1: "+1", 0: "0", -1: "−1"}
    for s in subs:
        prev = prev_map.get(s["id"])
        if prev is None:
            continue
        if prev != s["score"]:
            changes.append({
                "id": s["id"], "pillar": s["pillar"], "name": s["name"],
                "from": prev, "to": s["score"],
                "fromLabel": score_word_map.get(prev, str(prev)), "toLabel": score_word_map.get(s["score"], str(s["score"])),
                "text": f"{s['name']}：{score_word_map.get(prev, prev)} → {score_word_map.get(s['score'], s['score'])}",
                "detail": s["summary"],
            })
    return changes


def build_triggers(subs: list[dict[str, Any]], ctx: dict[str, Any], regime: dict[str, Any]) -> list[dict[str, Any]]:
    by_id = {s["id"]: s for s in subs}
    out: list[dict[str, Any]] = []
    lower = regime["level"] > 0
    upper = regime["level"] < 4

    # ---- 降档 / 风险条件 ----
    pct = ctx.get("spyPctVsSma200")
    if pct is not None:
        out.append({
            "direction": "down", "target": "降档风险", "signalId": "t_spy_ma200",
            "label": "标普 500 跌破 200 日均线", "met": pct <= 0,
            "current": f"当前{('高于' if pct >= 0 else '低于')} {abs(pct):.2f}%",
            "distance": "已触发" if pct <= 0 else f"距离 −{pct:.2f}%",
        })
    cnt, tot = ctx.get("breadthCount"), ctx.get("breadthTotal")
    if cnt is not None:
        out.append({
            "direction": "down", "target": "降档风险", "signalId": "t_breadth",
            "label": f"板块广度降至 ≤4/{tot} 个站上均线", "met": cnt <= 4,
            "current": f"当前 {cnt}/{tot}",
            "distance": "已触发" if cnt <= 4 else f"还需 −{cnt - 4} 个板块",
        })
    chg3, chg1 = ctx.get("hyChg3mBp"), ctx.get("hyChg1mBp")
    if chg3 is not None:
        out.append({
            "direction": "down", "target": "熔断条件", "signalId": "r_hy",
            "label": "HY 利差 3 个月走阔超 100bp（快速熔断为 1 个月 >100bp）", "met": chg3 > 100,
            "current": f"3 个月 {chg3:+.0f}bp / 1 个月 {chg1:+.0f}bp",
            "distance": "已触发" if chg3 > 100 else (f"3 个月还差 {100 - chg3:.0f}bp" if chg1 is None or chg1 <= 100 else "3 个月未触发，但 1 个月已超 100bp"),
        })
    ratio = ctx.get("vixRatio")
    if ratio is not None:
        out.append({
            "direction": "down", "target": "熔断条件", "signalId": "r_vix_term",
            "label": "VIX / 3M VIX > 1.0（恐慌倒挂）", "met": ratio > 1.0,
            "current": f"当前 {ratio:.2f}",
            "distance": "已触发" if ratio > 1.0 else f"距离 +{1.0 - ratio:.2f}",
        })
    if "pceDiffPp" in ctx:
        diff = ctx["pceDiffPp"]
        out.append({
            "direction": "down", "target": "通胀再加速", "signalId": "c_inflation",
            "label": "核心 PCE 3 个月年化高出 12 个月同比 0.5pp 以上", "met": diff > 0.5,
            "current": f"当前高出 {diff:+.2f}pp" if diff >= 0 else f"当前低 {abs(diff):.2f}pp",
            "distance": "已触发" if diff > 0.5 else (f"还差 {0.5 - diff:.2f}pp" if diff >= 0 else "未触发"),
        })

    # ---- 升档 / 改善条件 ----
    if "pceDiffPp" in ctx:
        diff = ctx["pceDiffPp"]
        out.append({
            "direction": "up", "target": "升档改善", "signalId": "c_inflation",
            "label": "核心 PCE 3 个月年化回落到 12 个月同比以下", "met": diff < 0,
            "current": f"当前{'高出' if diff >= 0 else '低于'} {abs(diff):.2f}pp",
            "distance": "已满足" if diff < 0 else f"需回落 −{diff:.2f}pp",
        })
    fed_state = ctx.get("fedState")
    curve = ctx.get("curve10y3m")
    if fed_state is not None and curve is not None:
        met = fed_state == "easing" and curve > 0
        out.append({
            "direction": "up", "target": "升档改善", "signalId": "c_fed",
            "label": "联储处于降息周期且 10Y−3M > 0（曲线正常）", "met": met,
            "current": f"联储{ {'easing':'降息周期','tightening':'加息/收紧','flat':'按兵不动'}[fed_state] }，10Y−3M {curve:+.2f}%",
            "distance": "已满足" if met else ("需等待联储转向降息" if curve > 0 else f"曲线需回升 +{abs(curve):.2f}%"),
        })
    if "nfci" in ctx:
        n = ctx["nfci"]
        out.append({
            "direction": "up", "target": "升档改善", "signalId": "r_nfci",
            "label": "金融条件 NFCI < −0.3（宽松）", "met": n < -0.3,
            "current": f"当前 {n:+.2f}",
            "distance": "已满足" if n < -0.3 else f"需回落 {n + 0.3:.2f}",
        })
    if "spyPctVsSma200" in ctx:
        p = ctx["spyPctVsSma200"]
        slope = ctx.get("spySlopePct", 0)
        met = p > 0 and slope >= 0
        out.append({
            "direction": "up", "target": "升档改善", "signalId": "t_spy_ma200",
            "label": "标普站上 200 日均线且均线斜率向上", "met": met,
            "current": f"均线 {p:+.2f}%，斜率 {slope:+.2f}%",
            "distance": "已满足" if met else (f"需上涨 +{abs(p):.2f}%" if p <= 0 else "均线斜率需转正"),
        })

    # 未满足的排在前面；同一方向内保持规则顺序
    out.sort(key=lambda t: (t["met"], 0 if t["direction"] == "down" else 1))
    return out


# ==================== 证据卡片 ====================
PILLAR_OF_MACRO = {
    "pce": "cycle", "cpi": "cycle", "unrate": "cycle", "fedfunds": "cycle",
    "dgs10": "cycle", "t10y2y": "cycle",
    "hyoas": "risk", "vix": "risk", "walcl": "risk",
    "cape": "valuation", "pe": "valuation", "erp": "valuation",
}

SCORE_CONTRIB_TEXT = {1: "+1", 0: "0", -1: "−1"}


def build_evidence(subs: list[dict[str, Any]], macro_items: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    cards: list[dict[str, Any]] = []
    for s in subs:
        cards.append({
            "id": "sig_" + s["id"], "kind": "signal", "pillar": s["pillar"], "subId": s["id"],
            "name": s["name"], "value": s["value"], "change": s.get("change", ""),
            "changeTone": "flat",
            "series": s["series"], "labels": s["labels"], "unit": s.get("unit", ""),
            "status": None, "statusText": "",
            "directionLabel": s["direction"]["label"], "directionTone": s["direction"]["tone"],
            "contribution": s["score"], "contributionText": SCORE_CONTRIB_TEXT.get(s["score"], str(s["score"])),
            "summary": s["summary"], "detail": s["summary"],
            "source": s["source"], "sourceUrl": s["sourceUrl"],
            "macroId": s.get("macroId"),
        })
    for mid, it in macro_items.items():
        pillar = PILLAR_OF_MACRO.get(mid)
        if not pillar:
            continue
        t3 = it.get("trend3m") or {}
        tone = t3.get("tone", "flat")
        cards.append({
            "id": "macro_" + mid, "kind": "reference", "pillar": pillar, "macroId": mid,
            "name": it["name"], "value": it["value"], "change": it["change"],
            "changeTone": it.get("changeTone", "flat"),
            "unit": it.get("unit", ""), "series": it.get("series", []), "labels": it.get("seriesLabels", []),
            "status": it.get("status"), "statusText": it.get("statusText", ""),
            "percentile": it.get("percentile"), "percentileWindow": it.get("percentileWindow", 20),
            "longRef": it.get("longRef"),
            "trend3m": t3,
            "directionLabel": risk_tone_dir(tone)["label"], "directionTone": risk_tone_dir(tone)["tone"],
            "contribution": None, "contributionText": "参考",
            "summary": it.get("summary", ""), "detail": it.get("detail", ""),
            "source": it.get("source", ""), "sourceUrl": it.get("sourceUrl", ""),
        })
    return cards


# ==================== 每日底稿（结论在最前） ====================
def build_brief(macro: dict[str, Any], signal: dict[str, Any]) -> str:
    meta = macro.get("meta", {})
    live = meta.get("mode") == "live"
    s = signal
    lines = [
        "【MacroRadar 决策雷达 · 每日核实底稿】" + ("" if live else "（模拟演示）"),
        f"更新时间：{meta.get('updatedLabel', '—')} · 下次档位确认：{s['meta']['nextConfirmLabel']}",
        "",
        "== 结论（先看这里） ==",
        f"本周档位：{s['regime']['emoji']} {s['regime']['label']} ｜ 战术分 {s['score']} / 100"
        + (f"（上周 {s['prevWeekScore']}，{s['scoreChange']:+d}）" if s.get("prevWeekScore") is not None else ""),
        "利空：" + s["narrative"]["bearish"],
        "利多：" + s["narrative"]["bullish"],
        "结论：" + s["narrative"]["conclusion"],
        f"相对仓位：你平时股票仓位的 {s['regime']['pos']}",
        f"长期水位：{s['valuation']['waterLabel']}（CAPE {s['valuation']['cape']:.1f}x，1950 年以来 {s['valuation']['percentile1950']}% 分位，"
        f"近 20 年 {s['valuation']['percentile20y']}% 分位；10 年预期实际回报约 {s['valuation']['expected10yRealReturnPct']:.1f}%）",
        "规则：估值只限制仓位上限，不参与择时（不计入战术分）。",
        f"增长 × 通胀象限：{s['quadrant']['label']}（占优：{('、'.join(s['quadrant']['winners']))}；落后：{('、'.join(s['quadrant']['losers']))}）",
        "",
        "四大支柱：",
    ]
    for p in s["pillars"]:
        w = f"（权重 {p['weight']}%）" if p.get("weight") else "（不计入战术分）"
        lines.append(f"- {p['name']} {p['score']}/100 {w}：{p['reason']}")
    lines.append("")
    lines.append("本周变化：" + ("无变化" if not s["changes"] else "；".join(c["text"] for c in s["changes"])))
    lines.append("")
    lines.append("触发条件（下一步看什么）：")
    for t in s["triggers"]:
        mark = "✔" if t["met"] else "·"
        lines.append(f"{mark} [{t['target']}] {t['label']} —— {t['current']}，{t['distance']}")
    lines.append("")
    lines.append("分人群参考：")
    for a in s["investorAdvice"]:
        lines.append(f"- {a['title']}：{a['body']}")
    lines.append("")
    lines.append("模型信号说明：规则公开、有回测；所有档位按每周五美股收盘后确认，快速熔断除外。")
    lines.append("")
    lines.append("== 指标速览 ==")
    idx = 1
    for sec in macro.get("sections", []):
        for it in sec.get("items", []):
            lines.append(
                f"{idx}. {it['name']}：{it['value']}（{it['change']}，{it['caliber']}，"
                f"近{it['percentileWindow']}年 {it['percentile']}% 分位，来源：{it['source']}）"
            )
            idx += 1
    lines += [
        "",
        "数据说明：以上数值由 MacroRadar ETL 抓取自 FRED / Robert Shiller / Yahoo Finance 公开数据并自动计算；"
        "模型信号为规则输出，不构成任何投资建议。",
        "免责声明：" + meta.get("disclaimer", "本站仅聚合公开官方统计数据与历史分位计算，不构成任何投资建议。"),
        "",
    ]
    return "\n".join(lines)


# ==================== 主计算入口（纯函数） ====================
def compute_signal(inputs: dict[str, Any], prices: dict[str, Any], macro: dict[str, Any],
                   state: dict[str, Any] | None, now: datetime | None = None) -> tuple[dict[str, Any], dict[str, Any], str]:
    now_bj = now.astimezone(CST) if now else datetime.now(CST)
    macro_items: dict[str, dict[str, Any]] = {}
    for sec in macro.get("sections", []):
        for it in sec.get("items", []):
            macro_items[it["id"]] = it
    series = {sid: to_series(node) for sid, node in (inputs.get("series") or {}).items()}

    subs, ctx = evaluate_subsignals(inputs, prices or {}, macro_items, series)
    scores = pillar_scores(subs)
    raw_score = compute_tactical(scores)
    valuation = build_valuation(inputs, macro_items)
    quadrant = build_quadrant(ctx)

    # 快速熔断判定（每日检查）
    cb_conditions = {
        "spy_below_200dma": ("t_spy_ma200" in {s["id"] for s in subs} and ctx.get("spyPctVsSma200") is not None
                             and ctx["spyPctVsSma200"] < 0),
        "hy_1m_widen_100bp": ctx.get("hyChg1mBp") is not None and ctx["hyChg1mBp"] > 100,
        "vix_term_inverted": ctx.get("vixRatio") is not None and ctx["vixRatio"] > 1.0,
    }
    cb_reasons = []
    if cb_conditions["spy_below_200dma"]:
        cb_reasons.append(f"标普跌破 200 日均线（{ctx.get('spyPctVsSma200', 0):+.2f}%）")
    if cb_conditions["hy_1m_widen_100bp"]:
        cb_reasons.append(f"HY 利差 1 个月走阔 {ctx.get('hyChg1mBp', 0):+.0f}bp")
    if cb_conditions["vix_term_inverted"]:
        cb_reasons.append(f"VIX/3M VIX {ctx.get('vixRatio', 0):.2f} 倒挂")
    circuit = {"active": all(cb_conditions.values()), "reasons": cb_reasons, "conditions": cb_conditions}

    confirmed_key, res = apply_confirmation(raw_score, subs, now_bj, state or {}, circuit)
    new_state = res["state"]
    info = res["info"]
    regime = regime_by_key(confirmed_key)

    reasons = build_pillar_reasons(scores, ctx, {s["id"]: s for s in subs}, valuation)
    pillars_out: list[dict[str, Any]] = []
    for p in PILLARS:
        ps = scores[p["id"]]
        is_val = p["id"] == "valuation"
        pillars_out.append({
            "id": p["id"], "name": p["name"], "weight": p["weight"], "desc": p["desc"],
            "score": valuation["percentile1950"] if is_val else ps["score"],
            "signalCount": ps["signalCount"],
            "scoreWord": valuation["water"] if is_val else score_word(ps["score"]),
            "reason": reasons[p["id"]],
        })

    # 展示“上周分数”：周度确认时先保存 prevScore=上周分数，再更新 lastWeekRawScore；非确认日沿用 prevScore
    prev_week_score = new_state.get("prevScore")
    if prev_week_score is None:
        prev_week_score = new_state.get("lastWeekRawScore")
    score_change = None if prev_week_score is None else raw_score - int(prev_week_score)

    changes = build_changes(subs, new_state.get("prevSubSignals") or {})
    triggers = build_triggers(subs, ctx, regime)
    narrative = build_narrative(subs, scores, ctx, valuation, regime, raw_score)
    one_liner = narrative["text"]
    advice = build_investor_advice(regime, valuation, quadrant, narrative)
    evidence = build_evidence(subs, macro_items)

    last_change = new_state.get("lastChange")
    if last_change:
        to_reg = regime_by_key(last_change["to"])
        last_change = dict(last_change)
        last_change["toLabel"] = to_reg["label"]
        last_change["toEmoji"] = to_reg["emoji"]
        last_change["fromLabel"] = regime_by_key(last_change["from"])["label"]

    signal_time = now_bj
    signal: dict[str, Any] = {
        "meta": {
            "version": VERSION,
            "mode": macro.get("meta", {}).get("mode", "live"),
            "generatedAt": signal_time.isoformat(timespec="seconds"),
            "updatedLabel": macro.get("meta", {}).get("updatedLabel", signal_time.strftime("%Y-%m-%d %H:%M")),
            "asOf": macro.get("meta", {}).get("asOf", ""),
            "nextConfirmLabel": next_confirm_label(now_bj),
            "confirmedWeek": new_state.get("lastWeeklyCheck"),
            "weeklyDue": info.get("weeklyDue", False),
            "circuitBreak": new_state.get("circuitBreak", {"active": False}),
            "disclaimer": macro.get("meta", {}).get("disclaimer", "本站仅聚合公开官方统计数据与历史分位计算，不构成任何投资建议。"),
        },
        "score": raw_score,
        "prevWeekScore": prev_week_score,
        "scoreChange": score_change,
        "regime": {
            "key": regime["key"], "label": regime["label"], "emoji": regime["emoji"], "level": regime["level"],
            "pos": regime["pos"], "posMin": regime["posMin"], "posMax": regime["posMax"],
            "oneLiner": regime["oneLiner"],
        },
        "oneLiner": one_liner,
        "narrative": narrative,
        "valuation": valuation,
        "quadrant": quadrant,
        "pillars": pillars_out,
        "subSignals": subs,
        "changes": changes,
        "triggers": triggers,
        "investorAdvice": advice,
        "evidence": evidence,
        "pending": info.get("pending"),
        "lastChange": last_change,
        "history": new_state.get("history") or [],
        "lastSnapshot": {s["id"]: s["score"] for s in subs},
        "rules": RULE_BOOK,
        "context": {k: v for k, v in ctx.items() if k != "breadthSectors"},
    }

    meta = macro.get("meta", {})
    brief = build_brief(macro, signal)
    # 仅保留运行状态，不把临时计算中间量写入 state
    clean_state = new_state
    return signal, clean_state, brief


# ==================== 文件 I/O 与 CLI ====================
def atomic_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def load_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return default


def build_weekly_report(signal: dict[str, Any]) -> str:
    s = signal
    lines = [
        f"【MacroRadar 决策雷达周报】{s['meta'].get('confirmedWeek') or s['meta'].get('updatedLabel')}",
        f"本周档位：{s['regime']['emoji']} {s['regime']['label']} ｜ 战术分 {s['score']} / 100"
        + (f"（上周 {s['prevWeekScore']}，{s['scoreChange']:+d}）" if s.get('prevWeekScore') is not None else ""),
        "利空：" + s["narrative"]["bearish"],
        "利多：" + s["narrative"]["bullish"],
        "结论：" + s["narrative"]["conclusion"],
        f"相对仓位：你平时股票仓位的 {s['regime']['pos']}",
        "估值规则：只限制仓位上限、不参与择时（不计入战术分）",
        f"长期水位：{s['valuation']['waterLabel']} · 10 年预期实际回报约 {s['valuation']['expected10yRealReturnPct']:.1f}%",
        f"增长 × 通胀象限：{s['quadrant']['label']}",
        "",
        "本周变化：" + ("无变化" if not s["changes"] else "；".join(c["text"] for c in s["changes"])),
        "",
        "下一步看什么：",
    ]
    for t in s["triggers"]:
        lines.append(("✔ " if t["met"] else "· ") + f"[{t['target']}] {t['label']} —— {t['current']}，{t['distance']}")
    lines += ["", f"下次确认：{s['meta']['nextConfirmLabel']}", "模型信号为规则输出，不构成投资建议。", ""]
    return "\n".join(lines)


def build_social_post(signal: dict[str, Any]) -> str:
    """把每周结论自动转成一篇可直接发布的短文（公众号 / 小红书 / X 通用底稿）。"""
    s = signal
    n = s["narrative"]
    week = s["meta"].get("confirmedWeek") or s["meta"].get("updatedLabel", "")
    lines = [
        f"【美股决策雷达｜{week}】{s['regime']['emoji']} {s['regime']['label']} · 战术分 {s['score']}/100",
        "",
        "这周模型给出的三句话：",
        "📉 利空：" + n["bearish"],
        "📈 利多：" + n["bullish"],
        "🧭 结论：" + n["conclusion"],
        "",
        f"估值放在另一本账：{s['valuation']['waterLabel']}，只限制长期仓位上限、不参与择时。",
        f"相对你平时的股票仓位：{s['regime']['pos']}；下次确认：{s['meta'].get('nextConfirmLabel', '—')}。",
        "",
        "完整规则、分档历史统计与回测：https://xhly92.github.io/MacroRadar/",
        "（模型信号为规则输出，不构成投资建议）",
        "",
        "#美股 #宏观 #ETF #定投 #MacroRadar",
        "",
    ]
    return "\n".join(lines)


def build_feed_xml(signal: dict[str, Any], state: dict[str, Any]) -> str:
    from email.utils import format_datetime
    base = os.environ.get("SITE_URL", "").strip()
    if not base:
        base = "https://xhly92.github.io/MacroRadar/"
    if not base.endswith("/"):
        base += "/"

    def rfc822(date_str: str) -> str:
        try:
            dt = datetime.strptime(date_str, "%Y-%m-%d").replace(tzinfo=timezone.utc)
            return format_datetime(dt)
        except Exception:  # noqa: BLE001
            return format_datetime(datetime.now(timezone.utc))

    items: list[tuple[str, str, str, str]] = []  # (pubDate, title, desc, guid)
    now_rfc = format_datetime(datetime.now(CST))
    if signal.get("lastChange"):
        lc = signal["lastChange"]
        items.append((
            rfc822(lc.get("date", "")),
            f"档位变化：{lc.get('fromLabel', lc.get('from'))} → {lc.get('toLabel', lc.get('to'))}",
            f"{lc.get('reason', '')}。战术分 {signal['score']}。{signal['oneLiner']}",
            f"change-{lc.get('date', '')}-{lc.get('to', '')}",
        ))
    for h in reversed(state.get("history") or []):
        reg = regime_by_key(h.get("regime", "neutral"))
        desc = signal["oneLiner"] if h.get("date") == signal["meta"].get("confirmedWeek") else reg["oneLiner"]
        items.append((
            rfc822(h["date"]),
            f"周报 {h['date']}：{reg['emoji']} {reg['label']}（战术分 {h['score']}）",
            desc,
            f"week-{h['date']}",
        ))
    if not items:
        items.append((now_rfc, f"决策雷达：{signal['regime']['label']}（战术分 {signal['score']}）", signal["oneLiner"], "latest"))
    item_xml = "".join(
        f"<item><title>{escape(title)}</title><link>{base}</link><guid isPermaLink=\"false\">{escape(guid)}</guid>"
        f"<pubDate>{pub}</pubDate><description>{escape(desc)}</description></item>"
        for pub, title, desc, guid in items[:20]
    )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<rss version="2.0"><channel>'
        f"<title>MacroRadar 决策雷达 · 档位变化与周报</title><link>{base}</link>"
        "<description>只在档位变化或每周确认时推送：档位、战术分、一句话结论与下一步触发条件。模型信号为规则输出，不构成投资建议。</description>"
        "<language>zh-CN</language>"
        f"{item_xml}</channel></rss>\n"
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="MacroRadar decision signal engine")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--state", type=Path, default=DEFAULT_STATE)
    parser.add_argument("--now", type=str, default="", help="ISO 时间（默认当前北京时间），便于复现")
    parser.add_argument("--dry-run", action="store_true", help="不写 signal.json / state / brief，仅打印结果")
    args = parser.parse_args(argv)
    out_dir: Path = args.out.resolve()
    state_path: Path = args.state.resolve()

    macro = load_json(out_dir / "macro.json", None)
    if not macro:
        print(f"[error] 缺少 {out_dir / 'macro.json'}，请先运行 fetch_macro.py", file=sys.stderr)
        return 1
    inputs = load_json(out_dir / "inputs.json", {"series": {}, "shiller": {}, "long_ref": {}})
    prices = load_json(out_dir / "prices.json", {})
    state = load_json(state_path, None)
    now = datetime.fromisoformat(args.now) if args.now else datetime.now(CST)
    if now.tzinfo is None:
        now = now.replace(tzinfo=CST)

    signal, new_state, brief = compute_signal(inputs, prices, macro, state, now)

    print(f"[signal] 档位 {signal['regime']['emoji']} {signal['regime']['label']}  战术分 {signal['score']} "
          f"(上周 {signal['prevWeekScore']}, {signal['scoreChange']:+d})  确认周 {signal['meta']['confirmedWeek']}")
    for p in signal["pillars"]:
        print(f"[pillar] {p['id']:<9} {p['score']:>3}  {p['reason']}")
    for s in signal["subSignals"]:
        print(f"[sub]    {s['id']:<14} {s['score']:>+d}  {s['value']:>12}  {s['summary'][:60]}")
    print(f"[changes] {'无变化' if not signal['changes'] else '；'.join(c['text'] for c in signal['changes'])}")
    print(f"[quadrant] {signal['quadrant']['label']}")
    print("[oneLiner]", signal["oneLiner"])
    if signal["meta"]["circuitBreak"].get("active"):
        print("[circuitBreaker] ACTIVE:", signal["meta"]["circuitBreak"].get("reasons"))

    if args.dry_run:
        return 0
    atomic_write(out_dir / "signal.json", json.dumps(signal, ensure_ascii=False, indent=2) + "\n")
    atomic_write(out_dir / "daily_brief.txt", brief)
    atomic_write(out_dir / "weekly_report.txt", build_weekly_report(signal))
    atomic_write(out_dir / "social_post.txt", build_social_post(signal))
    atomic_write(out_dir.parent / "feed.xml", build_feed_xml(signal, new_state))
    atomic_write(state_path, json.dumps(new_state, ensure_ascii=False, indent=2) + "\n")
    print(f"[done] 已写入 {out_dir / 'signal.json'}、daily_brief.txt、weekly_report.txt、social_post.txt、{out_dir.parent / 'feed.xml'} 与 {state_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
