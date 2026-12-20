#!/usr/bin/env python3
"""
MacroRadar 信息面板 ETL（V5.0）— 生成「美股宏观与市场水位面板」所需的 panel.json 与客观文字底稿。

定位：只展示公开数据与历史分位标尺（体检报告），不输出买卖建议、目标价、仓位建议或策略预测。

数据源：
  * FRED（美联储经济数据库，官方 API，需要 FRED_API_KEY）
  * Robert Shiller ie_data.xls（CAPE / 静态 PE / 股息率 / ERP）
  * CNN Business Fear & Greed Index（公开 JSON 接口）
  * Yahoo Finance ETF 日线（由 fetch_prices.py 写入 prices.json，本脚本读取其中长期序列）
  * SEC EDGAR 13F（由 fetch_13f.py 单独生成，不属于本面板）

输出：
  * site/data/panel.json         20 张指标卡 + 4 项水位概览 + 指标清单
  * site/data/daily_brief.txt    全部指标的客观底稿（复制给 AI / 笔记）
  * site/data/weekly_report.txt  周报版底稿
  * site/data/social_post.txt    可直接发布的客观数据短文
  * site/feed.xml                RSS 数据快照

设计要点：
  * 所有分位、区间统计（最低/中位/最高）均基于同一时间窗口；
  * 单个指标失败时沿用上一次 panel.json 中该卡片，并在 meta.failed 中记录；
  * 写入前先写 .tmp 再原子替换。
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable
from xml.sax.saxutils import escape

import numpy as np
import pandas as pd
import requests

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = ROOT / "site" / "data"
sys.path.insert(0, str(ROOT / "etl"))

import fetch_macro as fm  # noqa: E402  复用 FRED / Shiller / 重试逻辑

CST = timezone(timedelta(hours=8))
HEADERS = dict(fm.HEADERS)
HEADERS["Accept"] = "application/json,text/plain,*/*"

SITE_URL = os.environ.get("SITE_URL", "").strip() or "https://xhly92.github.io/MacroRadar/"

GROUPS: list[dict[str, Any]] = [
    {"id": "valuation", "label": "估值水位", "en": "Valuation", "short": "估值", "cards": ["cape", "erp", "pe", "divyield"]},
    {"id": "rates", "label": "利率与流动性", "en": "Rates & Liquidity", "short": "利率", "cards": ["dgs10", "netliq", "t10y3m", "realff"]},
    {"id": "economy", "label": "宏观景气", "en": "Economy", "short": "景气", "cards": ["corecpi", "nfp", "claims", "cfnai", "sahm"]},
    {"id": "sentiment", "label": "情绪与走势", "en": "Sentiment & Trend", "short": "情绪", "cards": ["fng", "drawdown", "vix", "above200", "baa", "breadth", "equalweight"]},
]

# ==================== 人话标题 / 精选 8 项（每组 2 张） ====================
PLAIN_META: dict[str, dict[str, Any]] = {
    "cape": {"question": "美股长期看贵不贵？", "featured": True},
    "erp": {"question": "买美股比拿美债划算吗？", "featured": True},
    "pe": {"question": "按近一年利润看贵不贵？", "featured": False},
    "divyield": {"question": "买标普靠分红能拿多少？", "featured": False},
    "dgs10": {"question": "无风险利率现在有多高？", "featured": True},
    "netliq": {"question": "市场里的“水”充不充足？", "featured": True},
    "t10y3m": {"question": "债市利率倒挂了吗？", "featured": False},
    "realff": {"question": "扣除通胀后利率紧不紧？", "featured": False},
    "corecpi": {"question": "物价涨得还快吗？", "featured": True},
    "nfp": {"question": "企业新招的人多不多？", "featured": True},
    "claims": {"question": "被裁员领救济的人多吗？", "featured": False},
    "cfnai": {"question": "美国整体经济冷不冷？", "featured": False},
    "sahm": {"question": "失业率触发衰退警报了吗？", "featured": False},
    "fng": {"question": "市场现在是贪婪还是害怕？", "featured": True},
    "drawdown": {"question": "大盘从最高点跌了多少？", "featured": True},
    "vix": {"question": "华尔街现在慌不慌？", "featured": False},
    "above200": {"question": "大盘还在牛熊线上方吗？", "featured": False},
    "baa": {"question": "债市担心企业违约吗？", "featured": False},
    "breadth": {"question": "是普涨还是少数板块硬撑？", "featured": False},
    "equalweight": {"question": "大科技独涨还是中小盘更强？", "featured": False},
}

CARD_META: dict[str, dict[str, Any]] = {
    # ---------------- 估值水位 ----------------
    "cape": {
        "name": "标普500 席勒市盈率", "en": "Shiller PE", "fmt": "x", "digits": 1,
        "definition": "由诺奖得主 Robert Shiller 提出，用经通胀调整的过去 10 年平均盈利计算市盈率（CAPE），平滑经济周期波动。",
        "historyNote": "高分位仅代表估值处于历史偏高位置、对盈利下修更敏感，不等于短期必然下跌。",
        "source": "FRED / Robert Shiller", "sourceUrl": "https://shillerdata.com/", "seriesId": "Shiller CAPE", "freq": "M",
    },
    "divyield": {
        "name": "标普500 股息率", "en": "Dividend Yield", "fmt": "pct", "digits": 2,
        "definition": "标普 500 成分股过去 12 个月现金股息除以指数点位，衡量持有指数可获得的现金回报率。",
        "historyNote": "股息率越低通常对应价格相对股息越高；低分位只说明现金回报率处于历史低位。",
        "source": "FRED / Robert Shiller", "sourceUrl": "https://shillerdata.com/", "seriesId": "Shiller D / P", "freq": "M",
    },
    "erp": {
        "name": "股权风险溢价", "en": "ERP", "fmt": "pct", "digits": 2, "signed": True,
        "definition": "用标普 500 盈利收益率（静态 PE 的倒数）减去 10 年期美债收益率，衡量股票相对国债的额外补偿。",
        "historyNote": "ERP 越低，股票相对债券的额外补偿越薄；负值表示盈利收益率低于 10 年期美债收益率。",
        "source": "FRED / Robert Shiller", "sourceUrl": "https://shillerdata.com/", "seriesId": "E/P − DGS10", "freq": "M",
    },
    "pe": {
        "name": "标普500 静态市盈率", "en": "S&P 500 P/E", "fmt": "x", "digits": 1,
        "definition": "指数点位除以最近 12 个月已披露每股盈利（Shiller 数据中的静态 PE），是最常用的估值指标。",
        "historyNote": "高 PE 可能来自价格高或盈利低，需结合盈利周期看；2020–2021 年盈利低谷曾推高读数。",
        "source": "FRED / Robert Shiller", "sourceUrl": "https://shillerdata.com/", "seriesId": "Shiller P/E", "freq": "M",
    },
    # ---------------- 利率与流动性 ----------------
    "dgs10": {
        "name": "10年期美债收益率", "en": "10Y Treasury", "fmt": "pct", "digits": 2,
        "definition": "美国 10 年期国债到期收益率，是全球资产定价的无风险利率基准，也影响股票估值分母。",
        "historyNote": "收益率上行通常会压低高估值资产；高利率同时提高企业与居民的融资成本。",
        "source": "FRED", "sourceUrl": "https://fred.stlouisfed.org/series/DGS10", "seriesId": "DGS10", "freq": "D",
    },
    "netliq": {
        "name": "美联储净流动性", "en": "Fed Net Liquidity", "fmt": "t", "digits": 2,
        "definition": "美联储总资产（WALCL）减去财政部一般账户（TGA）与隔夜逆回购（RRP）余额，近似衡量金融体系可用流动性。",
        "historyNote": "净流动性上升通常对应金融体系资金边际转松；该指标不包含银行信贷与私人部门杠杆。",
        "source": "FRED", "sourceUrl": "https://fred.stlouisfed.org/series/WALCL", "seriesId": "WALCL − WTREGEN − RRPONTSYD", "freq": "W",
    },
    "t10y3m": {
        "name": "3M-10Y 期限利差", "en": "Yield Curve", "fmt": "pct", "digits": 2, "signed": True,
        "definition": "10 年期美债收益率减去 3 个月期收益率，是纽约联储常用的经济衰退预警指标之一。",
        "historyNote": "利差转负（倒挂）历史上常被视为衰退前兆，但时滞较长且不同周期表现分化，仅作风险提示。",
        "source": "FRED", "sourceUrl": "https://fred.stlouisfed.org/series/T10Y3M", "seriesId": "T10Y3M", "freq": "D",
    },
    "realff": {
        "name": "联邦基金实际利率", "en": "Real Fed Funds", "fmt": "pct", "digits": 2,
        "definition": "联邦基金有效利率减去核心 PCE 同比，衡量经通胀调整后的政策利率松紧程度。",
        "historyNote": "正值越高代表货币政策越具限制性；为负通常对应实际融资条件相对宽松。",
        "source": "FRED", "sourceUrl": "https://fred.stlouisfed.org/series/DFF", "seriesId": "DFF − PCEPILFE YoY", "freq": "M",
    },
    # ---------------- 宏观景气 ----------------
    "cfnai": {
        "name": "芝加哥联储全国活动指数", "en": "CFNAI", "fmt": "num", "digits": 2, "signed": True,
        "definition": "综合 85 项全国经济活动指标（生产、就业、消费、住房等）的月度景气指数，0 代表经济按长期趋势增长。",
        "historyNote": "持续低于 -0.35 往往对应增长动能明显走弱；0 以上通常代表扩张。",
        "source": "FRED", "sourceUrl": "https://fred.stlouisfed.org/series/CFNAIMA3", "seriesId": "CFNAIMA3", "freq": "M",
    },
    "corecpi": {
        "name": "核心 CPI 同比", "en": "Core CPI YoY", "fmt": "pct", "digits": 2,
        "definition": "剔除食品和能源后的消费者物价指数同比增速，是观察通胀黏性的常用指标。",
        "historyNote": "核心通胀黏性越强，央行降息空间越受限；单月读数会受基数效应影响。",
        "source": "FRED", "sourceUrl": "https://fred.stlouisfed.org/series/CPILFESL", "seriesId": "CPILFESL YoY", "freq": "M",
    },
    "nfp": {
        "name": "非农新增就业", "en": "Non-farm Payrolls", "fmt": "k", "digits": 0,
        "definition": "美国非农业部门每月新增就业人数（取 3 个月均值以平滑单月波动），反映劳动力市场景气。",
        "historyNote": "单月波动较大，3 个月均值更能反映趋势；2020 年疫情期曾出现 ±数千 K 的异常值，增幅放缓也不等于立即衰退。",
        "source": "FRED", "sourceUrl": "https://fred.stlouisfed.org/series/PAYEMS", "seriesId": "PAYEMS 3M Avg Chg", "freq": "M",
    },
    "claims": {
        "name": "初请失业金人数", "en": "Jobless Claims", "fmt": "k", "digits": 0,
        "definition": "每周首次申请失业救济人数，是发布频率最高、反应最快的就业市场高频指标。",
        "historyNote": "数值越低代表裁员越少；单周数据噪声较大，需结合 4 周均值观察趋势。",
        "source": "FRED", "sourceUrl": "https://fred.stlouisfed.org/series/ICSA", "seriesId": "ICSA", "freq": "W",
    },
    # ---------------- 市场情绪 ----------------
    "fng": {
        "name": "CNN 恐慌贪婪指数", "en": "Fear & Greed", "fmt": "score", "digits": 0,
        "definition": "CNN Business 综合股价动量、市场广度、期权、波动率与信用利差等 7 项指标编制的 0–100 市场情绪指数。",
        "historyNote": "极端情绪常被讨论为反向指标，但历史上极端情绪可以持续较长时间；0 为极度恐惧、100 为极度贪婪。",
        "source": "CNN Business", "sourceUrl": "https://www.cnn.com/markets/fear-and-greed", "seriesId": "Fear & Greed", "freq": "D",
    },
    "vix": {
        "name": "芝加哥 VIX 波动率", "en": "VIX Index", "fmt": "num", "digits": 2,
        "definition": "标普 500 期权隐含的 30 天预期波动率，常被称为“市场恐慌指数”。",
        "historyNote": "VIX 反映期权市场对未来波动的定价；低位不等于不会突然上升。",
        "source": "FRED", "sourceUrl": "https://fred.stlouisfed.org/series/VIXCLS", "seriesId": "VIXCLS", "freq": "D",
    },
    "above200": {
        "name": "标普500 距 200 日均线", "en": "S&P 500 vs 200DMA", "fmt": "pct", "digits": 2, "signed": True,
        "definition": "标普 500 指数相对 200 日移动均线的偏离度，用于观察中长期趋势位置。",
        "historyNote": "跌破 200 日均线表示中期趋势转弱，但均线信号在震荡市中容易出现反复；正偏离过大也可能意味着短期过热。",
        "source": "Yahoo Finance / FRED", "sourceUrl": "https://fred.stlouisfed.org/series/SP500", "seriesId": "SP500 vs 200DMA", "freq": "D",
    },
    "baa": {
        "name": "美国企业债信用利差", "en": "Baa OAS", "fmt": "pct", "digits": 2,
        "definition": "穆迪 Baa 级企业债收益率与 10 年期美债收益率之差，衡量信用市场对违约风险的定价。",
        "historyNote": "利差走阔通常对应风险偏好下降与融资条件收紧；低位说明市场对信用风险定价较乐观。",
        "source": "FRED", "sourceUrl": "https://fred.stlouisfed.org/series/BAA10Y", "seriesId": "BAA10Y", "freq": "D",
    },
    # ---------------- 涨跌与背离 ----------------
    "breadth": {
        "name": "行业广度", "en": "Sector Breadth", "fmt": "count", "digits": 0, "denom": 11,
        "definition": "11 个 SPDR 行业 ETF 中收盘价站上各自 200 日均线的数量，衡量上涨是否被多数行业参与。",
        "historyNote": "广度改善说明上涨参与面更广；广度走弱时指数可能仍靠少数权重股维持。",
        "source": "Yahoo Finance", "sourceUrl": "https://finance.yahoo.com/quote/SPY/", "seriesId": "11 Sector ETFs vs 200DMA", "freq": "D",
    },
    "equalweight": {
        "name": "等权 vs 市值加权", "en": "RSP / SPY 3M", "fmt": "pp", "digits": 1, "signed": True,
        "definition": "等权标普 500 ETF（RSP）相对市值加权标普 500 ETF（SPY）近 3 个月的收益率差，衡量行情是否由权重股主导。",
        "historyNote": "差值转正表示等权跑赢、行情更广泛；转负表示市值权重股领涨。",
        "source": "Yahoo Finance", "sourceUrl": "https://finance.yahoo.com/quote/RSP/", "seriesId": "RSP / SPY 3M", "freq": "D",
    },
    "drawdown": {
        "name": "标普500 距历史高点", "en": "S&P 500 Drawdown", "fmt": "pct", "digits": 1, "signed": True,
        "definition": "标普 500 当前点位相对历史最高收盘价的回撤幅度。",
        "historyNote": "回撤幅度描述当前距历史高点的距离，不等于见底信号；历史新高后仍可能继续创新高。",
        "source": "FRED", "sourceUrl": "https://fred.stlouisfed.org/series/SP500", "seriesId": "SP500 Drawdown", "freq": "D",
    },
    "sahm": {
        "name": "萨姆规则衰退指标", "en": "Sahm Rule", "fmt": "num", "digits": 2, "signed": True,
        "definition": "美国失业率 3 个月均值相对过去 12 个月最低值的上升幅度；≥ 0.50 个百分点通常被视为衰退信号。",
        "historyNote": "0.50 是常用触发阈值；该指标是同步/略滞后确认指标，而非精准预测工具。",
        "source": "FRED", "sourceUrl": "https://fred.stlouisfed.org/series/SAHMREALTIME", "seriesId": "SAHMREALTIME", "freq": "M",
    },
}


# ==================== 通用工具 ====================
def atomic_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def fmt_metric(v: float, fmt: str, digits: int = 2, denom: int = 11, signed: bool = False) -> str:
    if v is None or (isinstance(v, float) and not math.isfinite(v)):
        return "—"
    if fmt == "x":
        return f"{v:.{digits}f}x"
    if fmt == "pct":
        return f"{v:+.{digits}f}%" if signed else f"{v:.{digits}f}%"
    if fmt == "num":
        return f"{v:+.{digits}f}" if signed else f"{v:.{digits}f}"
    if fmt == "k":
        return f"{v:.0f}K"
    if fmt == "t":
        return f"${v:.{digits}f}T"
    if fmt == "score":
        return f"{v:.0f} / 100"
    if fmt == "count":
        return f"{v:.0f} / {denom}"
    if fmt == "pp":
        return f"{v:+.{digits}f}pp" if signed else f"{v:.{digits}f}pp"
    return f"{v:.{digits}f}"


def fmt_delta(v: float, fmt: str, digits: int = 2) -> str:
    if abs(v) < 10 ** (-(digits + 2)):
        return "0"
    if fmt == "x":
        return f"{v:+.{digits}f}x"
    if fmt == "pp":
        return f"{v:+.{digits}f}pp"
    if fmt == "pct":
        return f"{v:+.{digits}f}%"
    if fmt == "bps":
        return f"{v * 100:+.0f}bps"
    if fmt == "k":
        return f"{v:+.0f}K"
    if fmt == "t":
        sign = "+" if v > 0 else ("-" if v < 0 else "")
        return f"{sign}${abs(v):.{digits}f}T"
    if fmt == "count":
        return f"{v:+.0f}"
    return f"{v:+.{digits}f}"


def trend_word(d1: float, d3: float, eps: float) -> str:
    if abs(d1) <= eps and abs(d3) <= eps:
        return "基本持平"
    if d1 > eps and d3 > eps:
        return "持续抬升"
    if d1 < -eps and d3 < -eps:
        return "持续回落"
    if d1 > eps >= d3:
        return "止跌回升"
    if d1 < -eps <= d3:
        return "转头回落"
    return "区间震荡"


def monthly_resample(s: pd.Series) -> pd.Series:
    try:
        return s.resample("ME").last().dropna()
    except (ValueError, KeyError):
        return s.resample("M").last().dropna()


def to_monthly(s: pd.Series) -> pd.Series:
    return monthly_resample(s)


def history_bundle(s: pd.Series, freq: str, years: int = 20) -> dict[str, Any]:
    """生成迷你图、近 1 年、近 20 年（月末）三组数据。"""
    s = s.dropna().sort_index()
    m = monthly_resample(s)
    m_long = m[m.index >= m.index[-1] - pd.DateOffset(years=years)] if len(m) else m
    if freq == "M":
        recent = m.tail(13)
        spark = m.tail(24)
        spark_labels = [d.strftime("%Y-%m") for d in spark.index]
        spark_vals = [round(float(v), 4) for v in spark.values]
    else:
        if freq == "D":
            recent_ser = s.resample("W-FRI").last().dropna().tail(52)
            spark_ser = s.resample("W-FRI").last().dropna().tail(24)
        else:
            recent_ser = s.tail(52)
            spark_ser = s.tail(24)
        recent = recent_ser
        spark_labels = [d.strftime("%Y-%m-%d") for d in spark_ser.index]
        spark_vals = [round(float(v), 4) for v in spark_ser.values]
    return {
        "hist": {
            "labels": [d.strftime("%Y-%m") for d in m_long.index],
            "values": [round(float(v), 4) for v in m_long.values],
        },
        "recent": {
            "labels": [d.strftime("%Y-%m") if freq == "M" else d.strftime("%Y-%m-%d") for d in recent.index],
            "values": [round(float(v), 4) for v in recent.values],
        },
        "spark": spark_vals,
        "sparkLabels": spark_labels,
        "coverageYears": max(1, int(round((s.index[-1] - s.index[0]).days / 365.25))),
    }


def window_stats(s: pd.Series, requested_years: int, latest: float) -> dict[str, Any]:
    s = s.dropna().sort_index()
    end = s.index[-1]
    coverage = (end - s.index[0]).days / 365.25
    years = requested_years if coverage >= requested_years - 1.0 else max(1, int(round(coverage)))
    cutoff = end - pd.DateOffset(years=years)
    w = s[s.index >= cutoff]
    if len(w) < 6:
        w = s
        years = max(1, int(round((end - s.index[0]).days / 365.25)))
    pct = float((w <= latest).mean() * 100.0)
    return {
        "pct": pct,
        "years": years,
        "min": float(w.min()),
        "p10": float(w.quantile(0.10)),
        "median": float(w.median()),
        "p90": float(w.quantile(0.90)),
        "max": float(w.max()),
        "minDate": w.idxmin().strftime("%Y-%m-%d"),
        "maxDate": w.idxmax().strftime("%Y-%m-%d"),
        "start": w.index[0],
        "end": end,
    }


def fmt_delta_plain(v: float, fmt: str, digits: int = 2) -> str:
    """卡片正面用的“人话版”环比变化：把 bps / pp 翻译成普通人看得懂的写法。"""
    if abs(v) < 10 ** (-(digits + 2)):
        return "0"
    if fmt == "x":
        return f"{v:+.{digits}f}x"
    if fmt in ("pp", "pct"):
        return f"{v:+.{digits}f}%"
    if fmt == "bps":
        return f"{v:+.2f}%"
    if fmt == "k":
        return f"{v:+.0f}K"
    if fmt == "t":
        sign = "+" if v > 0 else ("-" if v < 0 else "")
        return f"{sign}${abs(v):.{digits}f}T"
    if fmt == "count":
        return f"{v:+.0f} 个"
    return f"{v:+.{digits}f}"


def build_delta(s: pd.Series, delta_fmt: str, delta_digits: int, eps: float) -> dict[str, Any]:
    s = s.dropna().sort_index()
    end = s.index[-1]
    old1 = s[s.index <= end - pd.DateOffset(months=1)]
    prior = float(old1.iloc[-1]) if len(old1) else float(s.iloc[0])
    d1 = float(s.iloc[-1]) - prior
    old3 = s[s.index <= end - pd.DateOffset(months=3)]
    prior3 = float(old3.iloc[-1]) if len(old3) else float(s.iloc[0])
    d3 = float(s.iloc[-1]) - prior3
    text = fmt_delta(d1, delta_fmt, delta_digits)
    plain = fmt_delta_plain(d1, delta_fmt, delta_digits)
    trend = trend_word(d1, d3, eps)
    return {"text": text, "plain": plain, "trend": trend, "abs": abs(d1)}


def make_card(cid: str, group: str, s: pd.Series, window: int, zone_fn: Callable[..., tuple[str, str]],
              delta_fmt: str, delta_digits: int, eps: float, notes: dict[str, Any] | None = None,
              value_label: str | None = None) -> dict[str, Any]:
    info = CARD_META[cid]
    s = s.dropna().sort_index()
    if len(s) < 12:
        raise RuntimeError(f"{cid} series too short ({len(s)})")
    latest = float(s.iloc[-1])
    latest_date = s.index[-1]
    ws = window_stats(s, window, latest)
    pct = ws["pct"]
    zone, tone = zone_fn(latest, pct, ws, s)
    hist = history_bundle(s, info["freq"])
    delta = build_delta(s, delta_fmt, delta_digits, eps)
    fmt, digits, denom, signed = info["fmt"], info.get("digits", 2), info.get("denom", 11), info.get("signed", False)
    cur_label = value_label or fmt_metric(latest, fmt, digits, denom, signed)
    st = ws
    stats = {
        "low": round(st["p10"], 4), "median": round(st["median"], 4), "high": round(st["p90"], 4),
        "lowLabel": fmt_metric(st["p10"], fmt, digits, denom, signed),
        "medianLabel": fmt_metric(st["median"], fmt, digits, denom, signed),
        "highLabel": fmt_metric(st["p90"], fmt, digits, denom, signed),
        "currentLabel": cur_label,
        "min": round(st["min"], 4), "max": round(st["max"], 4),
        "minLabel": fmt_metric(st["min"], fmt, digits, denom, signed),
        "maxLabel": fmt_metric(st["max"], fmt, digits, denom, signed),
        "minDate": st["minDate"], "maxDate": st["maxDate"],
    }
    years = ws["years"]
    start_txt = st["start"].strftime("%Y-%m")
    end_txt = latest_date.strftime("%Y-%m")
    if pct < 1:
        rank_txt = f"处于近 {years} 年最低区间（<1% 分位；{start_txt} 至 {end_txt}）"
    elif pct > 99:
        rank_txt = f"处于近 {years} 年最高区间（>99% 分位；{start_txt} 至 {end_txt}）"
    else:
        rank_txt = f"处于近 {years} 年（{start_txt} 至 {end_txt}）{pct:.0f}% 分位"
    stats_note = (
        f"当前 {cur_label}，{rank_txt}；"
        f"同窗口 10%–90% 区间为 {stats['lowLabel']}–{stats['highLabel']}，中位 {stats['medianLabel']}。"
    )
    if info["freq"] == "M":
        as_of = latest_date.strftime("%Y-%m-01")
        caliber = f"{latest_date.year}年{latest_date.month}月 · 月度"
    elif info["freq"] == "W":
        as_of = latest_date.strftime("%Y-%m-%d")
        caliber = f"截至 {latest_date.strftime('%Y-%m-%d')} · 周度"
    else:
        as_of = latest_date.strftime("%Y-%m-%d")
        caliber = f"{latest_date.strftime('%Y-%m-%d')} · 日度"
    pm = PLAIN_META.get(cid, {})
    pct_i = int(round(pct))
    badge_fn = BADGE_OVERRIDE.get(cid)
    badge = badge_fn(latest, pct_i, zone, stats, info) if badge_fn else None
    take_fn = PLAIN_TAKE.get(cid)
    take = take_fn(latest, pct_i, zone, delta, info) if take_fn else ""
    out = {
        "id": cid, "group": group,
        "name": info["name"], "enName": info["en"],
        "question": pm.get("question") or info["name"],
        "featured": bool(pm.get("featured")),
        "take": take, "badge": badge,
        "value": cur_label, "raw": round(latest, 4),
        "fmt": fmt, "digits": digits, "signed": signed, "denom": denom,
        "percentile": pct_i, "percentileWindow": int(years),
        "zone": zone, "tone": tone,
        "delta": delta,
        "asOf": as_of, "caliber": caliber, "frequency": {"D": "日度", "W": "周度", "M": "月度"}[info["freq"]],
        "definition": info["definition"], "historyNote": info["historyNote"], "statsNote": stats_note,
        "stats": stats,
        "spark": hist["spark"], "sparkLabels": hist["sparkLabels"],
        "hist": hist["hist"], "recent": hist["recent"],
        "historyYears": min(20, max(1, hist["coverageYears"])),
        "source": info["source"], "sourceUrl": info["sourceUrl"], "seriesId": info["seriesId"],
    }
    if notes:
        out.update(notes)
    return out


# ==================== 数据准备 ====================
def fred_series(sid: str) -> pd.Series:
    dates, values = fm.fetch_fred_series(sid)
    s = pd.Series(values, index=pd.to_datetime(dates)).sort_index()
    s = s[~s.index.duplicated(keep="last")].dropna()
    if len(s) < 24:
        raise RuntimeError(f"{sid} history too short ({len(s)})")
    return s


def load_shiller_series() -> dict[str, pd.Series]:
    path = fm.fetch_shiller_file()
    raw = pd.read_excel(path, sheet_name="Data", header=None)
    rows = raw.iloc[8:].copy()
    dnum = pd.to_numeric(rows.iloc[:, 0], errors="coerce")
    base = pd.DataFrame({
        "dnum": dnum,
        "P": pd.to_numeric(rows.iloc[:, 1], errors="coerce"),
        "D": pd.to_numeric(rows.iloc[:, 2], errors="coerce"),
        "E": pd.to_numeric(rows.iloc[:, 3], errors="coerce"),
        "GS10": pd.to_numeric(rows.iloc[:, 6], errors="coerce"),
        "CAPE": pd.to_numeric(rows.iloc[:, 12], errors="coerce"),
    }).dropna(subset=["dnum"])
    year = base["dnum"].floordiv(1).astype(int)
    month = ((base["dnum"] - year) * 100).round().astype(int)
    ok = month.between(1, 12)
    base = base[ok]
    year = year[ok]
    month = month[ok]
    base["date"] = pd.to_datetime({"year": year.to_numpy(), "month": month.to_numpy(), "day": 1})
    base = base.sort_values("date").drop_duplicates(subset=["date"], keep="last")
    base["D"] = base["D"].ffill()
    base["E"] = base["E"].ffill()
    base["GS10"] = base["GS10"].ffill()
    base["DIVY"] = base["D"] / base["P"] * 100.0
    base["PE"] = base["P"] / base["E"]
    base = base[base["date"] >= pd.Timestamp("1950-01-01")].set_index("date")
    return {
        "CAPE": base["CAPE"].dropna(),
        "PE": base.loc[(base["PE"] > 3) & (base["PE"] < 200), "PE"].dropna(),
        "DIVY": base["DIVY"].dropna(),
        "P": base["P"].dropna(), "E": base["E"].dropna(),
    }


def fetch_cnn_fng(previous: dict[str, Any] | None) -> pd.Series:
    url = "https://production.dataviz.cnn.io/index/fearandgreed/graphdata"
    last_err: Exception | None = None
    for attempt in range(3):
        try:
            r = requests.get(url, headers=HEADERS, timeout=25)
            if r.status_code != 200:
                raise RuntimeError(f"HTTP {r.status_code}")
            js = r.json()
            data = (js.get("fear_and_greed_historical") or {}).get("data") or []
            if len(data) < 30:
                raise RuntimeError("history too short")
            idx = pd.to_datetime([d["x"] for d in data], unit="ms", utc=True).tz_convert("America/New_York").normalize().tz_localize(None)
            ser = pd.Series([float(d["y"]) for d in data], index=idx).sort_index()
            ser = ser[~ser.index.duplicated(keep="last")].dropna()
            if len(ser) < 30:
                raise RuntimeError("history too short")
            return ser
        except Exception as exc:  # noqa: BLE001
            last_err = exc
            time.sleep(2 + attempt * 2)
    # 降级：沿用上次 panel.json 中的 FNG 历史（若存在）
    if previous and previous.get("cards", {}).get("fng"):
        prev = previous["cards"]["fng"]
        vals = (prev.get("hist") or {}).get("values") or []
        labels = (prev.get("hist") or {}).get("labels") or []
        if vals and labels:
            idx = pd.to_datetime([s + "-01" for s in labels]) + pd.offsets.MonthEnd(0)
            print(f"[warn] CNN 恐慌贪婪指数抓取失败，沿用上次快照：{last_err}", file=sys.stderr)
            return pd.Series(vals, index=idx)
    raise RuntimeError(f"CNN Fear & Greed fetch failed: {last_err}")


def load_previous(out_dir: Path) -> dict[str, Any]:
    path = out_dir / "panel.json"
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {}


# ==================== 区间分区（客观刻度词） ====================
def zone_pct_high(pct: float, high: str = "偏高区间", mid: str = "中性偏高") -> tuple[str, str]:
    if pct >= 90:
        return high, "red"
    if pct >= 70:
        return mid, "amber"
    if pct >= 35:
        return "合理区间", "slate"
    if pct >= 15:
        return "偏低区间", "green"
    return "低位区间", "green"


def zone_cape(v, pct, ws, s):
    if pct >= 95: return "极高区间", "red"
    if pct >= 85: return "偏高区间", "red"
    if pct >= 65: return "中性偏高", "amber"
    if pct >= 35: return "合理区间", "slate"
    if pct >= 15: return "偏低区间", "green"
    return "低位区间", "green"


def zone_divyield(v, pct, ws, s):
    if pct <= 10: return "极低区间", "red"
    if pct <= 30: return "偏低区间", "amber"
    if pct <= 70: return "中性区间", "slate"
    if pct <= 90: return "偏高区间", "green"
    return "高位区间", "green"


def zone_erp(v, pct, ws, s):
    if pct <= 10: return "极低区间", "red"
    if pct <= 30: return "偏低区间", "amber"
    if pct <= 70: return "中性区间", "slate"
    if pct <= 90: return "偏高区间", "green"
    return "高位区间", "green"


def zone_pe(v, pct, ws, s):
    if pct >= 95: return "极高区间", "red"
    if pct >= 85: return "偏高区间", "red"
    if pct >= 65: return "中性偏高", "amber"
    if pct >= 35: return "合理区间", "slate"
    if pct >= 15: return "偏低区间", "green"
    return "低位区间", "green"


def zone_dgs10(v, pct, ws, s):
    if v >= 5.0: return "高位区间", "red"
    if v >= 4.0: return "中高位", "amber"
    if v >= 2.5: return "中性区间", "slate"
    if v >= 1.0: return "偏低区间", "green"
    return "低位区间", "green"


def zone_netliq(v, pct, ws, s):
    if pct >= 75: return "偏宽松", "green"
    if pct >= 55: return "中性偏松", "green"
    if pct >= 45: return "中性", "slate"
    if pct >= 25: return "偏紧", "amber"
    return "紧张", "red"


def zone_t10y3m(v, pct, ws, s):
    if v < 0: return "倒挂", "red"
    if v < 0.5: return "平坦区间", "amber"
    if v < 1.5: return "正常区间", "green"
    return "陡峭区间", "slate"


def zone_realff(v, pct, ws, s):
    if v >= 2.0: return "限制性高位", "red"
    if v >= 1.0: return "偏紧区间", "amber"
    if v >= 0.0: return "中性偏紧", "amber"
    if v >= -1.0: return "中性偏松", "green"
    return "宽松区间", "green"


def zone_cfnai(v, pct, ws, s):
    if v >= 0.5: return "扩张偏强", "green"
    if v >= 0.0: return "温和扩张", "green"
    if v >= -0.35: return "中性偏弱", "amber"
    if v >= -0.7: return "收缩信号", "red"
    return "明显收缩", "red"


def zone_corecpi(v, pct, ws, s):
    if v >= 4.0: return "高位区间", "red"
    if v >= 2.5: return "中高位", "amber"
    if v >= 1.5: return "温和区间", "green"
    if v >= 0.5: return "偏低区间", "slate"
    return "低位区间", "green"


def zone_nfp(v, pct, ws, s):
    if v >= 150: return "稳健扩张", "green"
    if v >= 50: return "温和扩张", "green"
    if v >= 0: return "增长放缓", "amber"
    if v >= -50: return "轻微收缩", "amber"
    return "就业收缩", "red"


def zone_claims(v, pct, ws, s):
    if pct <= 15: return "劳动力强劲", "green"
    if pct <= 35: return "就业稳健", "green"
    if pct <= 65: return "中性区间", "slate"
    if pct <= 85: return "边际走弱", "amber"
    return "裁员压力", "red"


def zone_fng(v, pct, ws, s):
    if v <= 25: return "极度恐惧", "amber"
    if v <= 45: return "偏向恐惧", "amber"
    if v <= 55: return "中性", "slate"
    if v <= 75: return "偏向贪婪", "amber"
    return "极度贪婪", "red"


def zone_vix(v, pct, ws, s):
    if v < 15: return "低波区间", "green"
    if v < 20: return "中性偏低", "green"
    if v < 25: return "波动抬升", "amber"
    if v < 35: return "恐慌区间", "red"
    return "极度恐慌", "red"


def zone_above200(v, pct, ws, s):
    if v >= 5: return "偏强偏离", "red"
    if v >= 0: return "均线上方", "green"
    if v >= -5: return "均线下方", "amber"
    return "明显偏弱", "red"


def zone_baa(v, pct, ws, s):
    if pct <= 15: return "低位区间", "green"
    if pct <= 40: return "中性偏低", "green"
    if pct <= 70: return "中性区间", "slate"
    if pct <= 90: return "走阔", "amber"
    return "压力区间", "red"


def zone_breadth(v, pct, ws, s):
    if v >= 10: return "广度健康", "green"
    if v >= 7: return "中性偏强", "green"
    if v >= 4: return "广度分化", "amber"
    return "广度走弱", "red"


def zone_equalweight(v, pct, ws, s):
    if v >= 3: return "等权领先", "green"
    if v >= 0: return "小幅领先", "green"
    if v > -3: return "小幅落后", "amber"
    return "权重股主导", "amber"


def zone_drawdown(v, pct, ws, s):
    if v >= -2: return "接近新高", "green"
    if v >= -5: return "温和回撤", "green"
    if v >= -10: return "明显回调", "amber"
    if v >= -20: return "深度回撤", "red"
    return "熊市区间", "red"


def zone_sahm(v, pct, ws, s):
    if v >= 0.5: return "触发衰退信号", "red"
    if v >= 0.3: return "接近触发", "amber"
    if v >= 0.1: return "小幅抬升", "amber"
    return "未触发", "green"


# ==================== 卡片正面“客观人话解读”与状态胶囊 ====================
def _delta_sign(delta: dict[str, Any]) -> int:
    t = str(delta.get("text", "0"))
    if t.startswith("+"):
        return 1
    if t.startswith("-"):
        return -1
    return 0


def _take_netliq(v, pct, zone, d, info):
    base = ("美元流动性处于近年偏宽裕区间" if pct >= 75 else
            "美元流动性中性偏松" if pct >= 55 else
            "美元流动性处于中性水平" if pct >= 45 else
            "美元流动性偏紧" if pct >= 25 else "美元流动性紧张")
    if _delta_sign(d) > 0:
        return base + "，较上月回升"
    if _delta_sign(d) < 0:
        return base + "，较上月回落"
    return base


def _take_fng(v, pct, zone, d, info):
    mood = ("极度恐惧" if v <= 25 else "偏向谨慎/轻度恐惧" if v <= 45 else "情绪中性" if v <= 55 else
            "偏向贪婪" if v <= 75 else "极度贪婪")
    sign, mag = _delta_sign(d), float(d.get("abs", 0.0))
    if sign > 0:
        return mood + ("，较上月明显回暖" if mag >= 10 else "，较上月有所回暖")
    if sign < 0:
        return mood + ("，较上月明显降温" if mag >= 10 else "，较上月有所降温")
    return mood + "，较上月基本持平"


def _take_breadth(v, pct, zone, d, info):
    denom = info.get("denom", 11)
    tail = ("普涨格局较健康" if v >= 10 else "多数板块参与，参与度尚可" if v >= 7 else
            "涨势分化，参与度一般" if v >= 4 else "多数行业走弱，广度不足")
    return f"{int(round(v))} / {denom} 个行业站上 200 日线，{tail}"


# 每张卡一句 15–25 字的客观事实翻译：只根据当前读数分支，不给买卖建议
PLAIN_TAKE: dict[str, Callable[..., str]] = {
    "cape": lambda v, pct, zone, d, info: (
        f"比历史上 {pct}% 的时候都贵，长期估值偏高" if pct >= 85 else
        "比历史上多数时候贵，估值偏高" if pct >= 65 else
        "估值处于历史合理区间" if pct >= 35 else
        f"比历史上 {100 - pct}% 的时候都便宜，估值偏低"
    ),
    "divyield": lambda v, pct, zone, d, info: (
        "分红回报接近历史最低，股息偏薄" if pct <= 10 else
        "分红回报低于历史多数时候" if pct <= 30 else
        "分红回报处于历史中性水平" if pct <= 70 else
        "分红回报高于历史多数时候"
    ),
    "erp": lambda v, pct, zone, d, info: (
        "股票盈利回报低于美债利率，性价比偏低" if v < 0 else
        "股票相对美债的额外补偿偏薄" if v < 1.5 else
        "股票相对美债有合理补偿" if v < 3.5 else
        "股票相对美债的额外补偿较厚"
    ),
    "pe": lambda v, pct, zone, d, info: (
        f"约 {v:.0f} 倍年利润，" + ("高于历史常态水平" if pct >= 70 else ("处于历史合理水平" if pct >= 35 else "低于历史常态水平"))
    ),
    "dgs10": lambda v, pct, zone, d, info: (
        "站上 5% 关口，无风险利率处于高位" if v >= 5 else
        "逼近 5% 关口，资金成本与估值压力偏高" if v >= 4.5 else
        "处于 4% 上方，资金成本偏高" if v >= 4 else
        "处于中性区间，资金成本适中" if v >= 2.5 else
        "处于低位区间，资金成本较低"
    ),
    "netliq": _take_netliq,
    "t10y3m": lambda v, pct, zone, d, info: (
        "短债利率高于长债，曲线已倒挂" if v < 0 else
        "期限利差很窄，接近倒挂" if v < 0.5 else
        "长债利率高于短债，未倒挂" if v < 1.5 else
        "长债利率明显高于短债，曲线陡峭"
    ),
    "realff": lambda v, pct, zone, d, info: (
        "扣除通胀后利率很高，限制性强" if v >= 2 else
        "实际利率偏高，货币环境偏紧" if v >= 1 else
        "实际利率略高于零，中性偏紧" if v >= 0 else
        "实际利率为负，环境偏松" if v >= -1 else
        "实际利率明显为负，环境宽松"
    ),
    "cfnai": lambda v, pct, zone, d, info: (
        "明显高于趋势线，经济扩张偏强" if v >= 0.5 else
        "高于趋势线，经济温和扩张" if v >= 0 else
        "略低于长期均值，扩张动能偏弱" if v >= -0.35 else
        "明显走弱，出现收缩信号" if v >= -0.7 else
        "显著低于趋势，经济明显收缩"
    ),
    "corecpi": lambda v, pct, zone, d, info: (
        "通胀明显偏高，远离 2% 目标" if v >= 4 else
        "高于 2% 目标，通胀仍有黏性" if v >= 2.5 else
        "略高于 2% 目标，通胀较温和" if v >= 2 else
        "接近 2% 目标，通胀温和" if v >= 1.5 else
        "通胀低于 2% 目标"
    ),
    "nfp": lambda v, pct, zone, d, info: (
        f"月均新增约 {v / 10:.0f} 万人，就业增长稳健" if v >= 150 else
        f"月均新增约 {v / 10:.1f} 万人，就业温和增长" if v >= 50 else
        f"月均仅增约 {v / 10:.1f} 万人，招工节奏放缓" if v >= 0 else
        f"月均减少约 {abs(v) / 10:.1f} 万人，就业转弱" if v >= -50 else
        "月均大幅减少，就业明显收缩"
    ),
    "claims": lambda v, pct, zone, d, info: (
        "申请人数极少，未见裁员潮" if pct <= 15 else
        "申请人数偏少，就业市场稳健" if pct <= 35 else
        "申请人数处于常态水平" if pct <= 65 else
        "申请人数偏高，就业边际走弱" if pct <= 85 else
        "申请人数激增，裁员压力上升"
    ),
    "fng": _take_fng,
    "vix": lambda v, pct, zone, d, info: (
        "低于 15，市场很平静" if v < 15 else
        "低于 20 关口，波动温和" if v < 20 else
        "站上 20 关口，市场波动偏大" if v < 25 else
        "明显走高，市场恐慌升温" if v < 35 else
        "处于极高波动，恐慌情绪浓厚"
    ),
    "above200": lambda v, pct, zone, d, info: (
        "明显高于 200 日均线，中期偏强" if v >= 5 else
        "运行在 200 日均线上方，中期趋势向上" if v >= 0 else
        "刚跌破 200 日均线，中期形态转弱" if v >= -5 else
        "明显低于 200 日均线，中期趋势走弱"
    ),
    "baa": lambda v, pct, zone, d, info: (
        "信用利差处历史低位，债市定价乐观" if pct <= 15 else
        "信用利差偏低，信用环境平稳" if pct <= 40 else
        "信用利差处于历史常态" if pct <= 70 else
        "信用利差走阔，违约担忧升温" if pct <= 90 else
        "信用利差高企，信用压力较大"
    ),
    "breadth": _take_breadth,
    "equalweight": lambda v, pct, zone, d, info: (
        "近 3 个月等权大幅跑赢，行情更广泛" if v >= 3 else
        "近 3 个月等权小幅跑赢，行情较均衡" if v >= 0 else
        "近 3 个月等权小幅落后，权重股略占优" if v > -3 else
        "近 3 个月等权明显落后，靠权重股撑指数"
    ),
    "drawdown": lambda v, pct, zone, d, info: (
        "距历史高点不到 2%，接近新高" if v >= -2 else
        f"距高点回撤 {abs(v):.1f}%，属于小幅回调" if v >= -5 else
        f"已从高点回撤 {abs(v):.1f}%，处于常规回调区间" if v >= -10 else
        f"已从高点回撤 {abs(v):.1f}%，属于深度回撤" if v >= -20 else
        f"已从高点回撤 {abs(v):.1f}%，处于熊市区间"
    ),
    "sahm": lambda v, pct, zone, d, info: (
        "已越过 0.50 警戒线，触发衰退信号" if v >= 0.5 else
        "接近 0.50 警戒线，需要留意" if v >= 0.3 else
        "小幅抬升，仍低于 0.50 警戒线" if v >= 0.1 else
        "远低于 0.50 警戒线，未触发衰退信号"
    ),
}


def _badge_claims(v, pct, zone, st, info):
    word = "极低" if pct <= 15 else ("偏低" if pct <= 35 else "中性" if pct <= 65 else "偏高" if pct <= 85 else "极高")
    return f"{word} · {zone}"


def _badge_drawdown(v, pct, zone, st, info):
    return f"已回调 {abs(v):.1f}%" if v <= -0.5 else f"距高点 {abs(v):.1f}%"


def _badge_sahm(v, pct, zone, st, info):
    return "未触发（警戒线 0.50）" if v < 0.5 else "已触发衰退信号（≥0.50）"


def _badge_breadth(v, pct, zone, st, info):
    return f"{int(round(v))}/{info.get('denom', 11)} 个行业走强"


# 反直觉指标不再硬套“历史 X% 分位”，卡片正面只给一种直观口径；分位仍保留在详情里
BADGE_OVERRIDE: dict[str, Callable[..., str]] = {
    "claims": _badge_claims,
    "drawdown": _badge_drawdown,
    "sahm": _badge_sahm,
    "breadth": _badge_breadth,
    "fng": lambda v, pct, zone, st, info: zone,
}


# ==================== 各指标构建 ====================
def build_cards(out_dir: Path, prev: dict[str, Any]) -> tuple[dict[str, dict], list[str]]:
    failed: list[str] = []
    cards: dict[str, dict] = {}
    cache: dict[str, Any] = {}
    prev_cards = prev.get("cards", {})

    def reg(sid: str) -> pd.Series:
        if sid not in cache:
            cache[sid] = fred_series(sid)
        return cache[sid]

    def add(cid: str, fn: Callable[[], dict[str, Any]]) -> None:
        try:
            cards[cid] = fn()
            print(f"[ok]   {cid:<12} {cards[cid]['value']:<12} pct={cards[cid]['percentile']:>3}% ({cards[cid]['percentileWindow']}y) {cards[cid]['zone']}")
        except Exception as exc:  # noqa: BLE001
            if cid in prev_cards:
                cards[cid] = prev_cards[cid]
                failed.append(cid)
                print(f"[warn] {cid} 构建失败，沿用上次快照：{exc}", file=sys.stderr)
            else:
                raise RuntimeError(f"指标 {cid} 构建失败且无历史快照：{exc}") from exc

    # ---- 估值：Shiller ----
    shiller = load_shiller_series()

    add("cape", lambda: make_card("cape", "valuation", shiller["CAPE"], 30, zone_cape, "x", 1, 0.05))
    add("divyield", lambda: make_card("divyield", "valuation", shiller["DIVY"], 30, zone_divyield, "pp", 2, 0.005))
    add("pe", lambda: make_card("pe", "valuation", shiller["PE"], 30, zone_pe, "x", 1, 0.05))

    def _erp():
        dgs_m = to_monthly(reg("DGS10"))
        dgs_key = dgs_m.copy()
        dgs_key.index = dgs_key.index.to_period("M")
        df = pd.DataFrame({"P": shiller["P"], "E": shiller["E"]})
        df["ym"] = df.index.to_period("M")
        df = df.merge(pd.DataFrame({"DGS10": dgs_key.values}, index=dgs_key.index), left_on="ym", right_index=True, how="inner")
        erp = (df["E"] / df["P"]) * 100.0 - df["DGS10"]
        erp.index = df.index
        return make_card("erp", "valuation", erp.dropna(), 30, zone_erp, "pp", 2, 0.005)
    add("erp", _erp)

    # ---- 利率与流动性 ----
    add("dgs10", lambda: make_card("dgs10", "rates", reg("DGS10"), 30, zone_dgs10, "bps", 0, 0.01))

    def _netliq():
        wal = reg("WALCL").rename("wal")
        tga = reg("WTREGEN").rename("tga")
        rrp = reg("RRPONTSYD").rename("rrp")
        df = pd.concat([wal, tga, rrp], axis=1).sort_index()
        idx = pd.date_range(df.index.min(), df.index.max(), freq="D")
        daily = df.reindex(idx).ffill().dropna()
        weekly = daily.resample("W-FRI").last().dropna()
        nl = (weekly["wal"] - weekly["tga"]) / 1e6 - weekly["rrp"] / 1e3   # 万亿美元
        return make_card("netliq", "rates", nl[nl > 0], 20, zone_netliq, "t", 2, 0.005)
    add("netliq", _netliq)
    add("t10y3m", lambda: make_card("t10y3m", "rates", reg("T10Y3M"), 30, zone_t10y3m, "bps", 0, 0.01))

    def _realff():
        dff = to_monthly(reg("DFF"))
        pce = to_monthly(reg("PCEPILFE"))
        yoy = (pce / pce.shift(12) - 1.0) * 100.0
        dff_key = dff.copy()
        dff_key.index = dff_key.index.to_period("M")
        yoy_key = yoy.copy()
        yoy_key.index = yoy_key.index.to_period("M")
        df = pd.concat([dff_key.rename("ff"), yoy_key.rename("yoy")], axis=1).dropna()
        real = (df["ff"] - df["yoy"]).dropna()
        real.index = real.index.to_timestamp("M")
        return make_card("realff", "rates", real, 30, zone_realff, "bps", 0, 0.01)
    add("realff", _realff)

    # ---- 宏观景气 ----
    add("cfnai", lambda: make_card("cfnai", "economy", reg("CFNAIMA3"), 30, zone_cfnai, "num", 2, 0.01))
    add("corecpi", lambda: make_card("corecpi", "economy", ((to_monthly(reg("CPILFESL")) / to_monthly(reg("CPILFESL")).shift(12)) - 1.0) * 100.0, 30, zone_corecpi, "pp", 2, 0.005))

    def _nfp():
        pay = to_monthly(reg("PAYEMS"))
        mom = pay.diff().dropna()
        avg3 = mom.rolling(3).mean().dropna()
        return make_card("nfp", "economy", avg3, 30, zone_nfp, "k", 0, 1.0)
    add("nfp", _nfp)
    add("claims", lambda: make_card("claims", "economy", reg("ICSA") / 1000.0, 30, zone_claims, "k", 0, 1.0))

    # ---- 市场情绪与资金 ----
    fng = fetch_cnn_fng(prev)
    def _fng():
        card = make_card("fng", "sentiment", fng, 1, zone_fng, "num", 1, 0.3)
        st = card["stats"]
        card["statsNote"] = (
            f"当前 {card['raw']:.0f} / 100，处于近 1 年 {card['percentile']}% 分位；"
            f"同窗口 10%–90% 区间为 {st['low']:.0f}–{st['high']:.0f}，中位 {st['median']:.0f}。"
        )
        return card
    add("fng", _fng)
    add("vix", lambda: make_card("vix", "sentiment", reg("VIXCLS"), 30, zone_vix, "num", 2, 0.05))

    def _above200():
        prices = json.loads((out_dir / "prices.json").read_text(encoding="utf-8"))
        hist = prices.get("spy", {}).get("pctVsSma200History") or {}
        labels, vals = hist.get("labels") or [], hist.get("values") or []
        if len(vals) < 24:
            # 降级：用 FRED SP500 计算
            sp = reg("SP500")
            dev = (sp / sp.rolling(200).mean() - 1.0) * 100.0
            return make_card("above200", "sentiment", dev.dropna(), 10, zone_above200, "pp", 2, 0.05)
        idx = pd.to_datetime([x + "-01" for x in labels]) + pd.offsets.MonthEnd(0)
        ser = pd.Series(vals, index=idx).dropna()
        card = make_card("above200", "sentiment", ser, 20, zone_above200, "pp", 2, 0.05)
        card["asOf"] = prices.get("spy", {}).get("asOf", card["asOf"])
        card["caliber"] = f"{card['asOf']} · 日度"
        card["frequency"] = "日度"
        return card
    add("above200", _above200)
    add("baa", lambda: make_card("baa", "sentiment", reg("BAA10Y"), 30, zone_baa, "bps", 0, 0.01))

    # ---- 情绪与走势（含原「涨跌与背离」的广度 / 等权 / 回撤） ----
    def _breadth():
        prices = json.loads((out_dir / "prices.json").read_text(encoding="utf-8"))
        b = prices["breadth"]
        hist = b.get("history") or {}
        labels, vals = hist.get("labels") or [], hist.get("values") or []
        if len(vals) < 24:
            raise RuntimeError("breadth history too short")
        idx = pd.to_datetime([x + "-01" for x in labels]) + pd.offsets.MonthEnd(0)
        ser = pd.Series([float(x) for x in vals], index=idx)
        latest = float(b["count"])
        if idx[-1].strftime("%Y-%m") == pd.Timestamp(prices["meta"]["updatedLabel"]).strftime("%Y-%m"):
            ser.iloc[-1] = latest
        else:
            ser = pd.concat([ser, pd.Series([latest], index=[pd.Timestamp(prices["meta"]["updatedLabel"])])])
        card = make_card("breadth", "sentiment", ser, 20, zone_breadth, "count", 0, 0.5,
                         value_label=f"{int(latest)} / {int(b['total'])}")
        st = card["stats"]
        card["statsNote"] = (
            f"当前 {int(latest)} / {int(b['total'])} 个行业站上 200 日均线，处于近 {card['percentileWindow']} 年 {card['percentile']}% 分位；"
            f"同窗口 10%–90% 区间为 {st['low']:.0f}–{st['high']:.0f} 个行业，中位 {st['median']:.0f} 个。"
        )
        card["asOf"] = prices["meta"].get("updatedLabel", card["asOf"])
        card["caliber"] = f"{card['asOf']} · 日度"
        return card
    add("breadth", _breadth)

    def _equalweight():
        prices = json.loads((out_dir / "prices.json").read_text(encoding="utf-8"))
        eq = prices["equalWeight"]
        hist = eq.get("rel3mHistory") or {}
        labels, vals = hist.get("labels") or [], hist.get("values") or []
        if len(vals) < 24:
            raise RuntimeError("equal-weight history too short")
        idx = pd.to_datetime([x + "-01" for x in labels]) + pd.offsets.MonthEnd(0)
        ser = pd.Series([float(x) for x in vals], index=idx)
        latest = float(eq["rel3mPp"])
        if idx[-1].strftime("%Y-%m") == pd.Timestamp(prices["meta"]["updatedLabel"]).strftime("%Y-%m"):
            ser.iloc[-1] = latest
        else:
            ser = pd.concat([ser, pd.Series([latest], index=[pd.Timestamp(prices["meta"]["updatedLabel"])])])
        card = make_card("equalweight", "sentiment", ser, 20, zone_equalweight, "pp", 1, 0.1)
        card["asOf"] = prices["meta"].get("updatedLabel", card["asOf"])
        card["caliber"] = f"{card['asOf']} · 日度"
        return card
    add("equalweight", _equalweight)

    def _drawdown():
        sp = reg("SP500")
        dd = (sp / sp.cummax() - 1.0) * 100.0
        return make_card("drawdown", "sentiment", dd.dropna(), 10, zone_drawdown, "pp", 1, 0.1)
    add("drawdown", _drawdown)
    add("sahm", lambda: make_card("sahm", "economy", reg("SAHMREALTIME"), 30, zone_sahm, "num", 2, 0.005))

    # 按分组顺序输出 & 校验 20 张
    ordered: dict[str, dict] = {}
    for g in GROUPS:
        for cid in g["cards"]:
            if cid not in cards:
                raise RuntimeError(f"缺少指标卡片：{cid}")
            ordered[cid] = cards[cid]
    return ordered, failed


# ==================== 水位概览 / 文字底稿 ====================
def build_overview(cards: dict[str, dict]) -> list[dict[str, Any]]:
    def p(cid: str, invert: bool = False) -> float:
        v = float(cards[cid]["percentile"])
        return 100.0 - v if invert else v

    val_score = float(np.mean([p("cape"), p("pe"), p("divyield", True), p("erp", True)]))
    if val_score >= 85: val_zone, val_tone = "偏贵", "red"
    elif val_score >= 65: val_zone, val_tone = "中性偏贵", "amber"
    elif val_score >= 40: val_zone, val_tone = "合理", "green"
    else: val_zone, val_tone = "偏低", "green"

    rate_score = float(np.mean([p("dgs10"), p("realff"), p("netliq", True), p("t10y3m", True)]))
    if rate_score >= 70: rate_zone, rate_tone = "偏紧", "red"
    elif rate_score >= 55: rate_zone, rate_tone = "中性偏紧", "amber"
    elif rate_score >= 40: rate_zone, rate_tone = "中性", "slate"
    elif rate_score >= 25: rate_zone, rate_tone = "偏松", "green"
    else: rate_zone, rate_tone = "宽松", "green"

    econ_score = float(np.mean([p("cfnai"), p("nfp"), p("claims", True)]))
    if econ_score >= 70: econ_zone, econ_tone = "稳健扩张", "green"
    elif econ_score >= 50: econ_zone, econ_tone = "温和扩张", "green"
    elif econ_score >= 35: econ_zone, econ_tone = "增长放缓", "amber"
    else: econ_zone, econ_tone = "收缩信号", "red"

    sent_score = float(np.mean([p("fng"), p("vix", True), p("above200"), p("baa", True)]))
    if sent_score >= 70: sent_zone, sent_tone = "偏向贪婪", "amber"
    elif sent_score >= 55: sent_zone, sent_tone = "偏乐观", "amber"
    elif sent_score >= 40: sent_zone, sent_tone = "中性", "slate"
    elif sent_score >= 25: sent_zone, sent_tone = "偏谨慎", "slate"
    else: sent_zone, sent_tone = "偏向恐惧", "green"

    return [
        {"key": "valuation", "label": "美股估值", "percentile": int(round(val_score)), "zone": val_zone, "tone": val_tone},
        {"key": "rates", "label": "利率与流动性", "percentile": int(round(rate_score)), "zone": rate_zone, "tone": rate_tone},
        {"key": "economy", "label": "宏观景气", "percentile": int(round(econ_score)), "zone": econ_zone, "tone": econ_tone},
        {"key": "sentiment", "label": "市场情绪", "percentile": int(round(sent_score)), "zone": sent_zone, "tone": sent_tone},
    ]


def _card_brief(card: dict[str, Any]) -> list[str]:
    d = card["delta"]
    delta_txt = f"较上月 {d['text']}（{d['trend']}）" if d["text"] != "0" else "较上月基本持平"
    head = f"- {card['name']}（{card['enName']}）"
    if card.get("question"):
        head += f"「{card['question']}」"
    lines = [f"{head}：{card['value']} ｜ 近 {card['percentileWindow']} 年 {card['percentile']}% 分位 · {card['zone']} ｜ {delta_txt} ｜ 截至 {card['asOf']}"]
    if card.get("take"):
        lines.append(f"  一句话解读：{card['take']}")
    return lines


def build_brief(meta: dict[str, Any], groups: list[dict[str, Any]], cards: dict[str, dict], overview: list[dict[str, Any]]) -> str:
    lines = [
        "【MacroRadar 美股宏观与市场水位 · 数据底稿】",
        f"更新时间：{meta['updatedLabel']} · 数据截至：{meta['asOf']}",
        "定位：仅整理公开数据与历史分位（体检报告），不构成任何买卖建议、目标价或投资预测。",
        "",
        "== 全局客观水位概览 ==",
    ]
    for o in overview:
        lines.append(f"- {o['label']}：历史 {o['percentile']}% 分位（{o['zone']}）")
    lines.append("")
    lines.append("== 分项指标 ==")
    for g in groups:
        lines.append(f"[{g['label']} · {g['en']}]")
        for cid in g["cards"]:
            card = cards[cid]
            lines.extend(_card_brief(card))
            lines.append(f"  说明：{card['definition']}")
            lines.append(f"  标尺：{card['statsNote']} {card['historyNote']}")
        lines.append("")
    lines += [
        "== 数据源与口径 ==",
        "FRED（美联储经济数据库）、Robert Shiller（ie_data.xls）、CNN Business Fear & Greed Index、Yahoo Finance ETF 日线；",
        "分位 = 当前值在最近 30 年（数据不足 30 年或仅可得较短历史时按可得历史，卡片上标注实际窗口）内的百分位排名；",
        "区间最低/中位/最高与分位使用同一窗口。部分指标使用绝对阈值区间，卡片与数据说明页均有标注。",
        "",
        "免责声明：本站仅聚合公开数据与历史分位计算，不构成任何买卖建议或投资预测，决策完全由您自主判断。",
    ]
    return "\n".join(lines) + "\n"


def build_social_post(meta: dict[str, Any], cards: dict[str, dict], overview: list[dict[str, Any]]) -> str:
    lines = [
        f"【美股宏观与市场水位｜{meta['updatedLabel']}】",
        "",
        "四个客观水位：",
    ]
    for o in overview:
        lines.append(f"· {o['label']}：历史 {o['percentile']}% 分位（{o['zone']}）")
    lines += ["", "5 个值得留意的读数："]
    picks = ["cape", "dgs10", "corecpi", "vix", "equalweight"]
    for cid in picks:
        c = cards[cid]
        if c.get("take"):
            lines.append(f"· {c.get('question') or c['name']} {c['value']}：{c['take']}")
        else:
            lines.append(f"· {c['name']}：{c['value']}（近 {c['percentileWindow']} 年 {c['percentile']}% 分位 · {c['zone']}）")
    lines += [
        "",
        f"完整 20 项指标、历史走势与数据来源：{SITE_URL}",
        "（只整理公开数据与历史分位，不构成投资建议；决策留给你）",
        "",
        "#美股 #宏观 #估值 #ETF #MacroRadar",
        "",
    ]
    return "\n".join(lines)


def build_feed(meta: dict[str, Any], overview: list[dict[str, Any]], brief: str) -> str:
    from email.utils import format_datetime
    base = SITE_URL if SITE_URL.endswith("/") else SITE_URL + "/"
    try:
        pub_dt = datetime.strptime(meta["updatedLabel"][:10], "%Y-%m-%d").replace(tzinfo=CST)
        pub = format_datetime(pub_dt)
    except Exception:  # noqa: BLE001
        pub = format_datetime(datetime.now(CST))
    title = "美股宏观水位｜" + " · ".join(f"{o['label']} {o['percentile']}%" for o in overview)
    desc = "\n".join(f"{o['label']}：历史 {o['percentile']}% 分位（{o['zone']}）" for o in overview)
    desc += "\n仅整理公开数据与历史分位，不构成投资建议。"
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<rss version="2.0"><channel>'
        f"<title>MacroRadar 美股宏观与市场水位 · 数据快照</title><link>{base}</link>"
        "<description>每日同步 FRED、Robert Shiller、CNN Business 与 Yahoo Finance 的公开数据与历史分位；不输出买卖建议。</description>"
        "<language>zh-CN</language>"
        f"<item><title>{escape(title)}</title><link>{base}</link>"
        f'<guid isPermaLink="false">panel-{escape(meta["updatedLabel"][:10])}</guid>'
        f"<pubDate>{pub}</pubDate><description>{escape(desc)}</description></item>"
        "</channel></rss>\n"
    )


def build_notes(meta: dict[str, Any], cards: dict[str, dict]) -> dict[str, Any]:
    sources = [
        {"name": "FRED（美联储经济数据库）", "use": "利率、流动性、通胀、就业、景气、信用利差、VIX 等日/周/月序列", "url": "https://fred.stlouisfed.org/"},
        {"name": "Robert Shiller（ie_data.xls）", "use": "席勒市盈率 CAPE、静态 PE、股息率与 ERP 的长期月度数据", "url": "https://shillerdata.com/"},
        {"name": "CNN Business Fear & Greed", "use": "0–100 市场情绪综合指数（公开 JSON 接口，仅可得约 1 年历史）", "url": "https://www.cnn.com/markets/fear-and-greed"},
        {"name": "Yahoo Finance", "use": "SPY / RSP 与 11 个 SPDR 行业 ETF 日线（用于行业广度、等权相对强弱与 200 日均线偏离）", "url": "https://finance.yahoo.com/"},
        {"name": "SEC EDGAR", "use": "机构 13F-HR 持仓（仅用于「机构 13F」页，不参与本面板）", "url": "https://www.sec.gov/edgar/search/"},
    ]
    return {
        "positioning": "本站是一个客观数据面板：把散落在多个官方来源的宏观与市场指标整理到同一屏，并在每个读数旁附上历史分位与区间标尺。本站不输出买卖建议、目标价、仓位建议或策略预测；如何解读与决策完全由您自主判断。",
        "percentile": "分位 = 当前值在最近 30 年（数据不足 30 年按可得历史，卡片标注实际窗口）内的百分位排名，使用日/周/月度观测；区间最低/中位/最高与分位使用同一窗口。分位只描述当前值在历史中的相对位置，不代表概率或未来预测。",
        "zones": "状态胶囊使用客观刻度词（如偏高区间、低位区间、中性偏紧）描述读数位置；部分指标（如期限利差、萨姆规则、VIX）使用常用绝对阈值，不涉及买卖判断。反直觉指标（初请失业金、距高点回撤、萨姆规则、行业广度、CNN 情绪）卡片正面改用客观状态词，历史分位与刻度条在详情弹窗中查看。",
        "updates": "GitHub Actions 每个交易日运行：抓取 FRED / Shiller / CNN / Yahoo 数据并生成 panel.json。单一数据源失败时沿用上一次快照，并在数据状态中提示；页面顶部显示最近同步时间。",
        "sources": sources,
        "columns": ["指标", "分组", "数据源与代码", "频率", "分位窗口", "数据截至"],
    }


def run(out_dir: Path) -> int:
    fm.load_dotenv()
    prev = load_previous(out_dir)
    cards, failed = build_cards(out_dir, prev)
    overview = build_overview(cards)
    now = datetime.now(CST)
    latest_as_of = max(c.get("asOf", "") for c in cards.values())
    meta = {
        "mode": "live",
        "version": "5.2.0",
        "brand": "MacroRadar 美股宏观与市场水位面板",
        "tagline": "一手数据源分类聚合 · 历史分位标尺 · 决策留给你",
        "updatedLabel": now.strftime("%Y-%m-%d"),
        "updatedAt": now.strftime("%Y-%m-%d %H:%M"),
        "generatedAt": now.isoformat(timespec="seconds"),
        "asOf": latest_as_of,
        "sourceNote": "FRED / Robert Shiller / CNN Business / Yahoo Finance",
        "disclaimer": "本站仅聚合公开数据与历史分位计算，不构成任何买卖建议或投资预测，决策完全由您自主判断。",
        "failed": sorted(failed),
    }
    groups = [dict(g, count=len(g["cards"])) for g in GROUPS]
    brief = build_brief(meta, groups, cards, overview)
    payload = {
        "meta": meta,
        "overview": overview,
        "groups": groups,
        "cards": cards,
        "notes": build_notes(meta, cards),
    }
    atomic_write(out_dir / "panel.json", json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
    atomic_write(out_dir / "daily_brief.txt", brief)
    atomic_write(out_dir / "weekly_report.txt", brief.replace("数据底稿", "周报底稿"))
    atomic_write(out_dir / "social_post.txt", build_social_post(meta, cards, overview))
    atomic_write(out_dir.parent / "feed.xml", build_feed(meta, overview, brief))
    print(f"[done] 已写入 {out_dir / 'panel.json'}（20 张卡片，概览 " +
          " / ".join(f"{o['label']} {o['percentile']}%" for o in overview) + f"，沿用旧值 {len(failed)} 项）")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="MacroRadar objective data panel ETL")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args(argv)
    return run(args.out.resolve())


if __name__ == "__main__":
    sys.exit(main())
