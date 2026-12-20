#!/usr/bin/env python3
"""
MacroRadar ETL — 从 FRED 与 Robert Shiller 官方数据源生成看板所需的 macro.json 与 daily_brief.txt

用法：
    python etl/fetch_macro.py --demo          # 生成演示数据（不访问外网）
    python etl/fetch_macro.py                 # 抓取真实官方数据（推荐配置 FRED_API_KEY）
    FRED_API_KEY=xxx python etl/fetch_macro.py --out site/data

设计要点：
  * 只使用免费官方数据源：FRED（API 或 fredgraph.csv）与 Shiller ie_data.xls
  * 自动计算近 20 年历史分位、红绿灯状态、边际变化、规则化人话解读
  * 熔断保护：任何单个指标抓取失败时沿用上一次 macro.json 中的旧值，不写入 null；
    若全部失败则不改动现有文件并以非零状态退出，便于 GitHub Actions 告警。
"""
from __future__ import annotations

import argparse
import io
import json
import os
import shutil
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pandas as pd
import requests

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = ROOT / "site" / "data"
CACHE_DIR = ROOT / "etl" / ".cache"
SAMPLE_PATH = ROOT / "etl" / "sample_macro.json"

CST = timezone(timedelta(hours=8))

SHILLER_URLS = [
    "https://img1.wsimg.com/blobby/go/e5e77e0b-59d1-44d9-ab25-4763ac982e53/downloads/0d0587e6-7cac-4f90-aca1-314aab25f4ae/ie_data.xls?ver=1796408277969",
    "http://www.econ.yale.edu/~shiller/data/ie_data.xls",
]
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Accept": "text/csv,application/json,text/plain,*/*",
    "Accept-Language": "en-US,en;q=0.9",
}

STATUS_ORDER = ["green", "yellow", "orange", "red"]
STATUS_NAMES = {"green": "绿灯", "yellow": "黄灯", "orange": "橙灯", "red": "红灯"}

SECTIONS = [
    {
        "id": "inflation",
        "title": "一、通胀与就业",
        "subtitle": "美联储货币政策的双重锚点，直接决定降息节奏与终端利率",
    },
    {
        "id": "rates",
        "title": "二、利率与流动性",
        "subtitle": "决定全市场无风险利率（估值分母）与宏观水龙头松紧",
    },
    {
        "id": "credit",
        "title": "三、信用与恐慌",
        "subtitle": "系统性风险的“金丝雀”，信用利差飙升往往领先股市暴跌",
    },
    {
        "id": "valuation",
        "title": "四、美股估值水位",
        "subtitle": "回答核心问题：“当前位置买大盘到底贵不贵，安全边际在哪”",
    },
]

# ==================== 指标配置 ====================
# kind: fred / shiller_cape / shiller_pe / shiller_erp
# rule.type: absolute（低于 bounds 依次为 green/yellow/orange，否则 red）
#            percentile（按 high_bad / low_bad 方向的 20 年分位风险值切分）
#            t10y2y / erp（特殊阈值规则）
INDICATORS: list[dict[str, Any]] = [
    {
        "id": "pce", "section": "inflation", "name": "核心 PCE 同比",
        "kind": "fred", "series_id": "PCEPILFE", "transform": "yoy",
        "freq": "M", "value_fmt": "pct", "change_fmt": "pp", "direction": "high_bad",
        "rule": {"type": "absolute", "bounds": [2.2, 2.8, 3.2]},
        "source": "FRED: PCEPILFE", "source_url": "https://fred.stlouisfed.org/series/PCEPILFE",
        "caliber_suffix": "季调同比", "unit": "%",
        "labels": {"green": "通胀达标", "yellow": "粘性犹存", "orange": "回落受阻", "red": "通胀反弹"},
        "summaries": {
            "green": "核心通胀已回到 2% 目标附近（{value}），为降息打开空间。",
            "yellow": "通胀回落斜率趋缓，距离 2% 目标仍有最后一公里阻力。",
            "orange": "核心通胀粘性偏强（{value}），市场需下调对快速降息的押注。",
            "red": "核心通胀重新抬头（{value}），美联储宽松空间受到明显约束。",
        },
        "detail_base": "核心 PCE 剔除了波动较大的食品与能源，是美联储最看重的通胀指标。",
    },
    {
        "id": "cpi", "section": "inflation", "name": "CPI 同比",
        "kind": "fred", "series_id": "CPIAUCSL", "transform": "yoy",
        "freq": "M", "value_fmt": "pct", "change_fmt": "pp", "direction": "high_bad",
        "rule": {"type": "absolute", "bounds": [2.5, 3.0, 3.5]},
        "source": "FRED: CPIAUCSL", "source_url": "https://fred.stlouisfed.org/series/CPIAUCSL",
        "caliber_suffix": "季调同比", "unit": "%",
        "labels": {"green": "通胀温和", "yellow": "小幅反复", "orange": "压力抬头", "red": "通胀高企"},
        "summaries": {
            "green": "名义通胀温和可控（{value}），居民通胀预期保持稳定。",
            "yellow": "受基数效应与住房项支撑，名义通胀出现小幅反复。",
            "orange": "名义通胀反弹至 {value}，需警惕二次通胀叙事升温。",
            "red": "名义通胀高企（{value}），对居民购买力与短端利率形成双重压力。",
        },
        "detail_base": "名义 CPI 对居民通胀预期和美债短端定价影响显著。",
    },
    {
        "id": "unrate", "section": "inflation", "name": "美国失业率",
        "kind": "fred", "series_id": "UNRATE", "transform": "level",
        "freq": "M", "value_fmt": "pct", "change_fmt": "pp", "direction": "high_bad",
        "rule": {"type": "absolute", "bounds": [4.2, 4.6, 5.2]},
        "source": "FRED: UNRATE", "source_url": "https://fred.stlouisfed.org/series/UNRATE",
        "caliber_suffix": "季调", "unit": "%",
        "labels": {"green": "充分就业", "yellow": "温和降温", "orange": "就业转弱", "red": "衰退警报"},
        "summaries": {
            "green": "劳动力市场温和降温但未失速，经济仍具软着陆韧性。",
            "yellow": "失业率处于 {value}，就业市场降温但尚未失速。",
            "orange": "失业率处于 {value} 高位，劳动力市场裂痕扩大，衰退风险上升。",
            "red": "失业率处于 {value} 高位，若触发萨姆规则，美联储将被迫加快宽松。",
        },
        "detail_base": "失业率是判断就业市场松紧与萨姆规则衰退信号的核心指标。",
    },
    {
        "id": "fedfunds", "section": "rates", "name": "联邦基金利率上限",
        "kind": "fred", "series_id": "DFEDTARU", "transform": "level",
        "freq": "D", "value_fmt": "pct", "change_fmt": "last_step_bps", "direction": "high_bad",
        "rule": {"type": "percentile", "bands": [35, 55, 75]},
        "source": "FRED: DFEDTARU", "source_url": "https://fred.stlouisfed.org/series/DFEDTARU",
        "caliber_suffix": "目标上限", "unit": "%",
        "labels": {"green": "宽松友好", "yellow": "中性区间", "orange": "偏高承压", "red": "高位限制"},
        "summaries": {
            "green": "政策利率处于宽松区间（{value}），对风险资产估值友好。",
            "yellow": "政策利率处于中性区间，美联储保留双向操作空间。",
            "orange": "政策利率 {value} 仍高于中性水平，对估值构成持续约束。",
            # 文案随最近一次操作方向（加息/降息/按兵不动）动态取词，避免与边际变化方向矛盾
            "red": "政策利率处于 {value} 高位，{move_phrase}。",
        },
        "move_phrases": {
            "up": "近期重启加息，限制性立场进一步加强",
            "down": "虽已开启渐进式降息，但实际利率仍处限制性区间",
            "flat": "最近一次会议按兵不动，限制性立场尚未松动",
        },
        "detail_base": "联邦基金利率上限是短端无风险利率的锚，直接决定市场流动性价格。",
    },
    {
        "id": "dgs10", "section": "rates", "name": "10Y 美债收益率",
        "kind": "fred", "series_id": "DGS10", "transform": "level",
        "freq": "D", "value_fmt": "pct", "change_fmt": "bps", "direction": "high_bad",
        "rule": {"type": "percentile", "bands": [35, 55, 75]},
        "source": "FRED: DGS10", "source_url": "https://fred.stlouisfed.org/series/DGS10",
        "caliber_suffix": "定价之锚", "unit": "%",
        "labels": {"green": "利率友好", "yellow": "中性区间", "orange": "分母承压", "red": "高位压制"},
        "summaries": {
            "green": "10Y 美债收益率处于 {value} 低位，对成长股估值形成支撑。",
            "yellow": "10Y 美债收益率处于中性区间（{value}），估值分母压力可控。",
            "orange": "10Y 美债收益率处于 {value}，财政赤字预期推高期限溢价，对成长股估值形成阻力。",
            "red": "10Y 美债收益率处于 {value} 高位，全球风险资产估值分母持续承压。",
        },
        "detail_base": "10 年期美债收益率是全球风险资产定价之锚，突破前高往往触发高估值板块调整。",
    },
    {
        "id": "t10y2y", "section": "rates", "name": "10Y-2Y 美债利差",
        "kind": "fred", "series_id": "T10Y2Y", "transform": "level",
        "freq": "D", "value_fmt": "signed_pct", "change_fmt": "bps", "direction": "low_bad",
        "rule": {"type": "t10y2y"},
        "source": "FRED: T10Y2Y", "source_url": "https://fred.stlouisfed.org/series/T10Y2Y",
        "caliber_suffix": "衰退指标", "unit": "%",
        "labels": {"green": "曲线正常化", "yellow": "温和陡峭化", "orange": "平坦化预警", "red": "曲线倒挂"},
        "summaries": {
            "green": "收益率曲线解除倒挂并温和陡峭化，银行净息差压力缓解。",
            "yellow": "期限利差处于 {value}，曲线形态修复但仍需观察经济动能。",
            "orange": "期限利差处于 {value} 低位，曲线平坦化提示增长预期走弱。",
            "red": "10Y-2Y 利差处于倒挂区间（{value}），历史上是衰退的领先信号。",
        },
        "detail_base": "10Y-2Y 美债利差是最受关注的衰退领先指标，倒挂后需观察解除倒挂的斜率。",
    },
    {
        "id": "walcl", "section": "rates", "name": "美联储总资产",
        "kind": "fred", "series_id": "WALCL", "transform": "trillions",
        "freq": "W", "value_fmt": "trillions", "change_fmt": "billions", "direction": "low_bad",
        "rule": {"type": "percentile", "bands": [35, 55, 75]},
        "source": "FRED: WALCL", "source_url": "https://fred.stlouisfed.org/series/WALCL",
        "caliber_suffix": "水龙头", "unit": "$T",
        "labels": {"green": "流动性充裕", "yellow": "缩表减速", "orange": "持续收缩", "red": "流动性偏紧"},
        "summaries": {
            "green": "美联储资产负债表维持高位，银行体系准备金充裕。",
            "yellow": "量化紧缩（QT）仍在温和推进，需盯紧逆回购余额与准备金下限。",
            "orange": "资产负债表规模处于 {value} 偏低水平，流动性边际收紧。",
            "red": "资产负债表规模处于 {value} 低位，货币市场流动性风险上升。",
        },
        "detail_base": "美联储总资产反映基础货币投放与水龙头松紧，缩表过快易引发准备金短缺。",
    },
    {
        "id": "hyoas", "section": "credit", "name": "高收益债信用利差",
        "kind": "fred", "series_id": "BAMLH0A0HYM2", "transform": "level",
        "freq": "D", "value_fmt": "pct", "change_fmt": "bps", "direction": "high_bad",
        # 该序列官方只提供约 3 年历史，分位参考意义有限，因此灯色改用绝对利差阈值
        "rule": {"type": "absolute", "bounds": [3.5, 4.2, 5.0]},
        "source": "FRED: BAMLH0A0HYM2", "source_url": "https://fred.stlouisfed.org/series/BAMLH0A0HYM2",
        "caliber_suffix": "HY OAS", "unit": "%",
        "labels": {"green": "极度平稳", "yellow": "低位波动", "orange": "走阔预警", "red": "信用承压"},
        "summaries": {
            "green": "垃圾债违约风险定价极低，信用市场未见任何系统性裂痕。",
            "yellow": "信用利差{trend} {value}，融资环境仍属宽松但需留意边际变化。",
            "orange": "高收益债利差{trend_strong} {value}，信用风险补偿开始抬升。",
            "red": "高收益债利差{trend_strong} {value}，系统性信用风险进入预警区间。",
        },
        "trend_words": {"up": "小幅走阔至", "down": "小幅收窄至", "flat": "持平于"},
        "trend_strong_words": {"up": "升至", "down": "回落至", "flat": "持平于"},
        "detail_base": "高收益债期权调整利差（HY OAS）是信用市场的“金丝雀”，往往领先股市见顶。",
    },
    {
        "id": "vix", "section": "credit", "name": "VIX 恐慌指数",
        "kind": "fred", "series_id": "VIXCLS", "transform": "level",
        "freq": "D", "value_fmt": "points", "change_fmt": "points", "direction": "high_bad",
        "rule": {"type": "absolute", "bounds": [19, 24, 32]},
        "source": "FRED: VIXCLS", "source_url": "https://fred.stlouisfed.org/series/VIXCLS",
        "caliber_suffix": "隐含波动率", "unit": "pt",
        "labels": {"green": "情绪平稳", "yellow": "波动抬升", "orange": "避险升温", "red": "恐慌抛售"},
        "summaries": {
            "green": "期权市场对未来 30 天波动预期温和，处于典型牛市低波区间。",
            "yellow": "VIX {trend} {value}，波动预期仍高于平静区间，需控制仓位波动。",
            "orange": "VIX 处于 {value}，避险情绪明显升温，风险资产承压。",
            "red": "VIX 处于 {value}，市场进入恐慌抛售区间，波动率风险极高。",
        },
        "trend_words": {"up": "升至", "down": "回落至", "flat": "持平于"},
        "detail_base": "VIX 衡量标普 500 期权隐含的 30 天波动率预期，低位对应安逸、高位对应恐慌与机会并存。",
    },
    {
        "id": "cape", "section": "valuation", "name": "标普500 席勒市盈率 CAPE",
        "kind": "shiller_cape", "freq": "M", "value_fmt": "x", "change_fmt": "x",
        "direction": "high_bad",
        "rule": {"type": "absolute", "bounds": [22, 28, 34]},
        "source": "Shiller Data", "source_url": "https://shillerdata.com/",
        "caliber_suffix": "10年通胀调整", "unit": "x",
        "labels": {"green": "估值合理", "yellow": "中性偏贵", "orange": "明显偏贵", "red": "历史极贵"},
        "summaries": {
            "green": "CAPE 处于历史合理区间（{value}），长期赔率占优。",
            "yellow": "CAPE 为 {value}，估值中性偏贵，需盈利增长持续消化。",
            "orange": "估值处于历史高位（{value}），容错率明显下降。",
            "red": "估值处于百年历史极端高位（{value}），隐含未来 10 年年化回报率偏低。",
        },
        "detail_base": "CAPE 平滑了 10 年通胀调整后盈利，能过滤短期周期噪音；高分位不代表立刻暴跌，但意味着容错率极低、对盈利增速极其敏感。",
    },
    {
        "id": "pe", "section": "valuation", "name": "标普500 静态 PE",
        "kind": "shiller_pe", "freq": "M", "value_fmt": "x", "change_fmt": "x",
        "direction": "high_bad",
        "rule": {"type": "absolute", "bounds": [19, 23, 28]},
        "source": "Shiller Data", "source_url": "https://shillerdata.com/",
        "caliber_suffix": "TTM", "unit": "x",
        "labels": {"green": "估值合理", "yellow": "中性偏贵", "orange": "明显偏贵", "red": "历史极贵"},
        "summaries": {
            "green": "标普 500 静态 PE 处于历史合理区间（{value}）。",
            "yellow": "标普 500 静态 PE 为 {value}，估值开始计入乐观盈利预期。",
            "orange": "标普 500 静态 PE 处于 {value} 高位，需要盈利持续兑现才能消化。",
            "red": "标普 500 静态 PE 处于历史极高位（{value}），对盈利不及预期极为敏感。",
        },
        "detail_base": "标普 500 静态 PE 是市场最常用的估值锚，过去 20 年中枢约 18-19x。",
    },
    {
        "id": "erp", "section": "valuation", "name": "股债性价比 ERP",
        "kind": "shiller_erp", "freq": "M", "value_fmt": "signed_pct", "change_fmt": "pp",
        "direction": "low_bad",
        "rule": {"type": "erp"},
        "source": "FRED + Shiller", "source_url": "https://shillerdata.com/",
        "caliber_suffix": "盈利收益率(1/PE) - 10Y美债", "unit": "%",
        "labels": {"green": "股优于债", "yellow": "性价比中性", "orange": "性价比偏低", "red": "性价比极低"},
        "summaries": {
            "green": "股权风险溢价 {value}，股票相对美债具备明显赔率优势。",
            "yellow": "ERP 为 {value}，股债性价比处于中性区间。",
            "orange": "ERP 处于 {value} 偏低区间，股票相对无风险美债的吸引力下降。",
            "red": "ERP 处于 {value}，标普盈利收益率已低于无风险 10Y 美债，债券配置吸引力上升。",
        },
        "detail_base": "ERP = 标普 500 盈利收益率（1/静态PE）− 10Y 美债收益率（FRED DGS10，取同一月份最新交易日）；与页面「静态 PE」和「10Y 美债收益率」两张卡片同源对齐，保证口径自洽。",
    },
]


# ==================== 扩展 FRED 序列（供信号引擎 inputs.json） ====================
# (FRED 代码, 频率, inputs.json 中保留年数)
EXTRA_SERIES: list[tuple[str, str, int]] = [
    ("SP500", "D", 3),
    ("SAHMREALTIME", "M", 4),
    ("ICSA", "W", 3),
    ("CFNAIMA3", "M", 4),
    ("PCEPILFE", "M", 4),
    ("DFEDTARU", "D", 3),
    ("T10Y3M", "D", 2),
    ("BAMLH0A0HYM2", "D", 1),
    ("NFCI", "W", 2),
    ("VIXCLS", "D", 1),
    ("VXVCLS", "D", 2),
    ("WALCL", "W", 2),
    ("WTREGEN", "W", 2),
    ("RRPONTSYD", "D", 2),
    ("BAA10Y", "D", 1),
]


# ==================== 通用工具 ====================
def worse_status(a: str, b: str) -> str:
    return a if STATUS_ORDER.index(a) >= STATUS_ORDER.index(b) else b


def eval_status(ind: dict[str, Any], value: float, pct: int) -> str:
    rule = ind["rule"]
    rtype = rule["type"]
    if rtype == "absolute":
        b = rule["bounds"]
        if value < b[0]:
            status = "green"
        elif value < b[1]:
            status = "yellow"
        elif value < b[2]:
            status = "orange"
        else:
            status = "red"
    elif rtype == "percentile":
        risk = pct if ind["direction"] == "high_bad" else 100 - pct
        b = rule.get("bands", [35, 55, 75])
        if risk < b[0]:
            status = "green"
        elif risk < b[1]:
            status = "yellow"
        elif risk < b[2]:
            status = "orange"
        else:
            status = "red"
    elif rtype == "t10y2y":
        v = value
        status = "red" if v < 0 else "orange" if v < 0.2 else "yellow" if v < 0.6 else "green"
    elif rtype == "erp":
        v = value
        status = "red" if v < 0 else "orange" if v < 0.5 else "yellow" if v < 1.5 else "green"
    else:
        raise ValueError(f"unknown rule type: {rtype}")
    for op, threshold, override in rule.get("overrides", []):
        hit = (value > threshold) if op == ">" else (value < threshold)
        if hit:
            status = worse_status(status, override)
    return status


def fmt_value(ind: dict[str, Any], value: float) -> str:
    fmt = ind["value_fmt"]
    if fmt == "pct":
        return f"{value:.2f}%"
    if fmt == "signed_pct":
        return f"{value:+.2f}%"
    if fmt == "x":
        return f"{value:.1f}x"
    if fmt == "trillions":
        return f"${value:.2f}T"
    if fmt == "points":
        return f"{value:.2f}"
    raise ValueError(f"unknown value_fmt: {fmt}")


def fmt_change(ind: dict[str, Any], diff: float) -> tuple[str, bool]:
    """返回 (格式化后的边际变化文本, 是否为 0)"""
    fmt = ind["change_fmt"]
    if fmt == "bps":
        rounded = int(round(diff * 100))
        return (f"{rounded:+d}bps" if rounded else "0bps"), rounded == 0
    if fmt == "pp":
        rounded = round(diff, 2)
        return (f"{rounded:+.2f}%" if abs(rounded) >= 0.005 else "0.00%"), abs(rounded) < 0.005
    if fmt == "points":
        rounded = round(diff, 2)
        return (f"{rounded:+.2f}" if abs(rounded) >= 0.005 else "0.00"), abs(rounded) < 0.005
    if fmt == "x":
        rounded = round(diff, 1)
        return (f"{rounded:+.1f}x" if abs(rounded) >= 0.05 else "0.0x"), abs(rounded) < 0.05
    if fmt == "billions":
        rounded = int(round(diff * 1000))
        sign = "+" if rounded > 0 else "-" if rounded < 0 else ""
        return f"{sign}${abs(rounded)}B", rounded == 0
    if fmt == "last_step_bps":
        rounded = int(round(diff * 100))
        return (f"{rounded:+d}bps" if rounded else "0bps"), rounded == 0
    raise ValueError(f"unknown change_fmt: {fmt}")


def tone_for(ind: dict[str, Any], diff: float, is_zero: bool) -> str:
    if is_zero:
        return "flat"
    high_bad = ind["direction"] == "high_bad"
    return "bad" if (diff > 0) == high_bad else "good"


def period_label(freq: str, dt: pd.Timestamp) -> str:
    if freq == "M":
        return f"{dt.year}年{dt.month}月"
    if freq == "W":
        return f"截至{dt.strftime('%Y-%m-%d')}当周"
    return dt.strftime("%Y-%m-%d")


def resample_month_end(series: pd.Series) -> pd.Series:
    try:
        return series.resample("ME").last().dropna()
    except (ValueError, KeyError):
        return series.resample("M").last().dropna()


# ==================== 网络请求 ====================
def _curl_get(url: str, timeout: int) -> bytes:
    exe = shutil.which("curl")
    if not exe:
        raise RuntimeError("curl not available")
    proc = subprocess.run(
        [exe, "-m", str(timeout), "-sS", "--compressed", "-A", HEADERS["User-Agent"], url],
        capture_output=True, timeout=timeout + 10,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"curl exit {proc.returncode}: {proc.stderr.decode('utf-8', 'replace')[:160]}")
    return proc.stdout


def http_get(url: str, params: dict[str, str] | None = None, timeout: int = 45,
             retries: int = 4, binary: bool = False) -> bytes | str:
    """带重试与退避的 GET；requests 失败时降级 curl，并识别 FRED 的 Akamai 限流页。"""
    last_err: Exception | None = None
    full_url = url
    if params:
        from urllib.parse import urlencode
        full_url = url + ("&" if "?" in url else "?") + urlencode(params)
    for attempt in range(retries):
        try:
            resp = requests.get(url, params=params, headers=HEADERS, timeout=timeout)
            content = resp.content
            ctype = resp.headers.get("Content-Type", "")
            if resp.status_code != 200 or b"Access Denied" in content[:2000] or (
                (not binary) and "text/html" in ctype and "json" not in ctype
            ):
                raise RuntimeError(f"HTTP {resp.status_code} {ctype} ({len(content)} bytes)")
            if binary:
                return content
            return content.decode("utf-8", "replace")
        except Exception as exc:  # noqa: BLE001
            last_err = exc
            try:
                content = _curl_get(full_url, timeout)
                if b"Access Denied" in content[:2000]:
                    raise RuntimeError("curl got an Access Denied page")
                return content if binary else content.decode("utf-8", "replace")
            except Exception as exc2:  # noqa: BLE001
                last_err = exc2
            if attempt < retries - 1:
                # 退避：6s → 14s → 30s，避免连续重试加重官方源限流
                time.sleep(min(30, 6 * (2 ** attempt)))
    raise RuntimeError(f"request failed after {retries} attempts: {last_err}")


def _fred_observations(sid: str) -> tuple[list[pd.Timestamp], list[float]]:
    """从 FRED 取原始序列（有 Key 走官方 API，无 Key 走公开 CSV）。"""
    api_key = os.environ.get("FRED_API_KEY", "").strip()
    dates: list[pd.Timestamp] = []
    values: list[float] = []
    if api_key:
        js = http_get(
            "https://api.stlouisfed.org/fred/series/observations",
            params={
                "series_id": sid, "api_key": api_key, "file_type": "json",
                "limit": "100000", "sort_order": "asc",
            },
            timeout=40,
        )
        data = json.loads(js)
        if "observations" not in data:
            raise RuntimeError(f"FRED API error: {str(data)[:160]}")
        for ob in data["observations"]:
            if ob.get("value") not in (".", "", None):
                dates.append(pd.Timestamp(ob["date"]))
                values.append(float(ob["value"]))
        return dates, values
    text = http_get(
        "https://fred.stlouisfed.org/graph/fredgraph.csv",
        params={"id": sid},
        timeout=25,
        retries=2,
    )
    df = pd.read_csv(io.StringIO(text))
    if df.shape[1] < 2:
        raise RuntimeError(f"unexpected FRED CSV format for {sid}: {str(text)[:80]}")
    df = df.iloc[:, :2].copy()
    df.columns = ["date", "value"]
    df["date"] = pd.to_datetime(df["date"], errors="coerce")
    df["value"] = pd.to_numeric(df["value"], errors="coerce")
    df = df.dropna()
    return list(df["date"]), [float(v) for v in df["value"]]


def fetch_fred_series(sid: str) -> tuple[list[pd.Timestamp], list[float]]:
    """通用：取任意 FRED 序列原始值（供 inputs.json 扩展指标使用）。"""
    return _fred_observations(sid)


def fetch_fred(ind: dict[str, Any]) -> tuple[list[pd.Timestamp], list[float]]:
    """返回 (dates, values)，已按 transform 处理（level / yoy / trillions）。"""
    sid = ind["series_id"]
    dates, values = _fred_observations(sid)
    if len(values) < 24:
        raise RuntimeError(f"{sid} history too short ({len(values)} rows)")

    transform = ind.get("transform", "level")
    if transform == "level":
        return dates, values
    if transform == "trillions":
        return dates, [v / 1e6 for v in values]
    if transform == "yoy":
        s = pd.Series(values, index=pd.to_datetime(dates)).sort_index()
        s.index = s.index.to_period("M")
        s = s[~s.index.duplicated(keep="last")].asfreq("M")
        yoy = ((s / s.shift(12)) - 1.0) * 100.0
        yoy = yoy.dropna()
        if len(yoy) < 24:
            raise RuntimeError(f"{sid} YoY history too short ({len(yoy)} rows)")
        return [p.to_timestamp(how="start") for p in yoy.index], [float(v) for v in yoy.values]
    raise ValueError(f"unknown transform: {transform}")


def fetch_shiller_file() -> Path:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    cache = CACHE_DIR / "ie_data.xls"
    errors: list[str] = []
    for url in SHILLER_URLS:
        try:
            data = http_get(url, timeout=60, binary=True)
            if isinstance(data, str):
                data = data.encode("utf-8")
            if len(data) < 200_000:
                raise RuntimeError(f"unexpected file size ({len(data)} bytes)")
            cache.write_bytes(data)
            return cache
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{url.split('/')[2]}: {exc}")
    if cache.exists() and cache.stat().st_size > 200_000:
        print(f"[warn] Shiller 下载失败，使用本地缓存 {cache}（{'; '.join(errors)}）", file=sys.stderr)
        return cache
    raise RuntimeError("无法下载 Shiller ie_data.xls: " + "; ".join(errors))


def load_shiller() -> pd.DataFrame:
    path = fetch_shiller_file()
    raw = pd.read_excel(path, sheet_name="Data", header=None)
    rows = raw.iloc[8:].copy()
    dnum = pd.to_numeric(rows.iloc[:, 0], errors="coerce")
    price = pd.to_numeric(rows.iloc[:, 1], errors="coerce")
    earnings = pd.to_numeric(rows.iloc[:, 3], errors="coerce")
    gs10 = pd.to_numeric(rows.iloc[:, 6], errors="coerce")
    cape = pd.to_numeric(rows.iloc[:, 12], errors="coerce")

    base = pd.DataFrame({
        "dnum": dnum, "P": price, "E": earnings, "GS10": gs10, "CAPE": cape,
    }).dropna(subset=["dnum"])
    year = base["dnum"].floordiv(1).astype(int)
    month = ((base["dnum"] - year) * 100).round().astype(int)
    valid = month.between(1, 12)
    base = base[valid]
    year = year[valid]
    month = month[valid]
    dates = pd.to_datetime({"year": year.to_numpy(), "month": month.to_numpy(), "day": 1})
    out = pd.DataFrame({
        "date": dates,
        "P": base["P"].to_numpy(),
        "E": base["E"].to_numpy(),
        "GS10": base["GS10"].to_numpy(),
        "CAPE": base["CAPE"].to_numpy(),
    })
    out = out.dropna(subset=["date"])
    out = out[(out["date"].dt.year >= 1871) & (out["date"] <= pd.Timestamp.today() + pd.offsets.MonthEnd(2))]
    out = out.drop_duplicates(subset=["date"], keep="last").sort_values("date")
    # 近月盈利数据在 Shiller 文件中为插值占位（NaN），沿用最近一期已披露盈利
    out["E"] = out["E"].ffill()
    out["GS10"] = out["GS10"].ffill()
    out["PE"] = out["P"] / out["E"]
    return out


def fetch_shiller_series(kind: str, cache: dict[str, Any]) -> tuple[list[pd.Timestamp], list[float]]:
    if "df" not in cache:
        cache["df"] = load_shiller()
    df = cache["df"]
    if kind == "shiller_erp":
        # ERP = Shiller 盈利收益率(1/静态PE) − FRED DGS10（取同一月份最新交易日），
        # 与页面上的「静态 PE」和「10Y 美债收益率」两张卡片同源对齐，避免用 Shiller 月均 GS10 造成口径错位
        if "dgs10" in cache:
            dgs_dates, dgs_vals = cache["dgs10"]
        else:
            dgs_ind = next(i for i in INDICATORS if i["id"] == "dgs10")
            dgs_dates, dgs_vals = fetch_fred(dgs_ind)
        dgs = pd.Series(dgs_vals, index=pd.to_datetime(dgs_dates)).sort_index().dropna()
        dgs_m = resample_month_end(dgs)
        dgs_m.index = dgs_m.index.to_period("M")
        m = df[["date", "P", "E"]].dropna().copy()
        m["ym"] = m["date"].dt.to_period("M")
        m = m.merge(dgs_m.rename("DGS10"), left_on="ym", right_index=True, how="inner")
        m["ERP"] = (m["E"] / m["P"]) * 100.0 - m["DGS10"]
        m = m.sort_values("date")
        if len(m) < 24:
            raise RuntimeError(f"Shiller ERP history too short ({len(m)} rows)")
        return list(m["date"]), [float(v) for v in m["ERP"]]
    col_map = {"shiller_cape": "CAPE", "shiller_pe": "PE"}
    col = col_map[kind]
    sub = df[["date", col]].dropna()
    if col == "PE":
        sub = sub[(sub[col] > 3) & (sub[col] < 500)]
    if len(sub) < 24:
        raise RuntimeError(f"Shiller {col} history too short ({len(sub)} rows)")
    return list(sub["date"]), [float(v) for v in sub[col]]


# ==================== 单指标计算 ====================
def build_item(ind: dict[str, Any], dates: list[pd.Timestamp], values: list[float]) -> dict[str, Any]:
    s = pd.Series(values, index=pd.to_datetime(dates)).sort_index()
    s = s[~s.index.duplicated(keep="last")].dropna()
    if len(s) < 2:
        raise RuntimeError("series too short")

    latest_val = float(s.iloc[-1])
    latest_date = s.index[-1]

    # 历史分位：以最近 20 年为默认窗口；若官方序列本身覆盖不足 20 年，则按实际覆盖年限计算并如实标注
    coverage_years = max(1, int(round((latest_date - s.index[0]).days / 365.25)))
    window_years = min(20, coverage_years)
    cutoff = latest_date - pd.DateOffset(years=window_years)
    window = s[s.index >= cutoff]
    if len(window) < 24:
        window = s
    pct = int(round(float((window <= latest_val).mean()) * 100))
    pct = max(0, min(100, pct))

    status = eval_status(ind, latest_val, pct)

    # 边际变化
    if ind["change_fmt"] == "last_step_bps":
        prior = s[s < latest_val - 1e-9]
        prev_val = float(prior.iloc[-1]) if len(prior) else latest_val
        diff = latest_val - prev_val
    else:
        diff = latest_val - float(s.iloc[-2])
    change_txt, is_zero = fmt_change(ind, diff)
    tone = tone_for(ind, diff, is_zero)

    # 近 3 个月方向（供信号引擎与前端“方向”标签使用）
    target3 = latest_date - pd.DateOffset(months=3)
    older3 = s[s.index <= target3]
    prior3_val = float(older3.iloc[-1]) if len(older3) else float(s.iloc[0])
    diff3 = latest_val - prior3_val
    ch3_txt, ch3_zero = fmt_change(ind, diff3)
    tone3 = tone_for(ind, diff3, ch3_zero)
    dir3 = "flat" if ch3_zero else ("up" if diff3 > 0 else "down")
    pct3 = round((latest_val / prior3_val - 1.0) * 100.0, 2) if abs(prior3_val) > 1e-9 else None

    # 近 12 个月用于迷你图 / 弹窗放大图
    monthly = resample_month_end(s).tail(12)
    series_labels = [f"{d.year}-{d.month:02d}" for d in monthly.index]
    series_vals = [round(float(v), 4) for v in monthly.values]

    period = period_label(ind["freq"], latest_date)
    caliber = f"{period} · {ind['caliber_suffix']}"
    value_txt = fmt_value(ind, latest_val)
    label = ind["labels"][status]
    status_text = f"{STATUS_NAMES[status]} · {label}"
    summary = ind["summaries"][status].replace("{value}", value_txt).replace("{pct}", str(pct))
    trend_dir = "flat" if is_zero else ("up" if diff > 0 else "down")
    if "{trend_strong}" in summary:
        summary = summary.replace("{trend_strong}", ind.get("trend_strong_words", {}).get(trend_dir, "处于"))
    if "{trend}" in summary:
        summary = summary.replace("{trend}", ind.get("trend_words", {}).get(trend_dir, "处于"))
    if "{move_phrase}" in summary:
        summary = summary.replace("{move_phrase}", ind.get("move_phrases", {}).get(trend_dir, ""))
    detail = (
        f"{ind['detail_base']}当前读数处于近 {window_years} 年 {pct}% 分位（{status_text}），"
        f"较上期变化 {change_txt}，统计期 {period}，数据来源 {ind['source']}。"
    )

    as_of = latest_date.strftime("%Y-%m-%d") if ind["freq"] != "M" else latest_date.strftime("%Y-%m-01")
    return {
        "id": ind["id"],
        "name": ind["name"],
        "value": value_txt,
        "change": change_txt,
        "changeTone": tone,
        "caliber": caliber,
        "percentile": pct,
        "percentileWindow": window_years,
        "status": status,
        "statusText": status_text,
        "source": ind["source"],
        "sourceUrl": ind["source_url"],
        "summary": summary,
        "detail": detail,
        "series": series_vals,
        "seriesLabels": series_labels,
        "unit": ind["unit"],
        "asOf": as_of,
        "rawValue": round(latest_val, 4),
        "trend3m": {
            "direction": dir3,
            "change": ch3_txt,
            "changePct": pct3,
            "tone": tone3,
            "lookbackMonths": 3,
        },
    }


def build_overview(items: dict[str, dict[str, Any]]) -> list[dict[str, str]]:
    def worst(ids: list[str]) -> str:
        statuses = [items[i]["status"] for i in ids if i in items]
        if not statuses:
            return "green"
        return max(statuses, key=lambda st: STATUS_ORDER.index(st))

    rates_status = worst(["fedfunds", "dgs10", "t10y2y"])
    rates_label = {"red": "高位限制区", "orange": "偏高承压区", "yellow": "中性偏紧区", "green": "宽松友好区"}[rates_status]

    credit_status = worst(["hyoas", "vix"])
    credit_label = {"red": "风险升温", "orange": "走弱预警", "yellow": "局部承压", "green": "平稳健康"}[credit_status]

    cape = items.get("cape")
    if cape:
        val_status = worst(["cape", "pe", "erp"])
        word = {"red": "极贵", "orange": "偏贵", "yellow": "中性", "green": "便宜"}[val_status]
        val_label = f"估值水位：{word} · {cape['percentile']}%分位"
    else:
        val_status, val_label = "yellow", "估值水位：暂无数据"

    return [
        {"key": "rates", "label": f"利率环境：{rates_label}", "status": rates_status},
        {"key": "credit", "label": f"信用风险：{credit_label}", "status": credit_status},
        {"key": "valuation", "label": val_label, "status": val_status},
    ]


def build_macro(items: dict[str, dict[str, Any]], meta: dict[str, Any]) -> dict[str, Any]:
    sections = []
    for sec in SECTIONS:
        sec_items = [items[ind["id"]] for ind in INDICATORS if ind["section"] == sec["id"] and ind["id"] in items]
        sections.append({
            "id": sec["id"], "title": sec["title"], "subtitle": sec["subtitle"], "items": sec_items,
        })
    return {"meta": meta, "overview": build_overview(items), "sections": sections}


def build_daily_brief(macro: dict[str, Any]) -> str:
    meta = macro["meta"]
    live = meta.get("mode") == "live"
    lines = [
        "【MacroRadar 每日宏观核实底稿】" + ("" if live else "（模拟演示）"),
        f"更新时间：{meta['updatedLabel']}",
        "综合温度：" + " | ".join(o["label"] for o in macro["overview"]),
        "",
        "核心指标速览：",
    ]
    idx = 1
    for sec in macro["sections"]:
        for it in sec["items"]:
            lines.append(
                f"{idx}. {it['name']}：{it['value']}（{it['change']}，{it['caliber']}，"
                f"近{it['percentileWindow']}年 {it['percentile']}% 分位，来源：{it['source']}）"
            )
            idx += 1
    lines += [
        "",
        "数据说明：以上数值由 MacroRadar ETL 抓取自 FRED / Robert Shiller 官方数据并自动计算历史分位。"
        if live else "数据说明：以上为演示数据；接入 FRED API Key 后将由 ETL 自动替换为官方一手数据。",
        "免责声明：" + meta.get("disclaimer", "本站仅聚合公开官方统计数据与历史分位计算，不构成任何投资建议。"),
        "",
    ]
    return "\n".join(lines)


# ==================== 输出 ====================
def atomic_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def write_outputs(out_dir: Path, macro: dict[str, Any], with_bootstrap: bool) -> None:
    macro_json = json.dumps(macro, ensure_ascii=False, indent=2)
    atomic_write(out_dir / "macro.json", macro_json + "\n")
    atomic_write(out_dir / "daily_brief.txt", build_daily_brief(macro))
    if with_bootstrap:
        atomic_write(
            out_dir / "demo-bootstrap.js",
            "/* 由 etl/fetch_macro.py --demo 生成：file:// 直接打开时的离线兜底数据 */\n"
            "window.__MACRORADAR_BOOTSTRAP__ = " + json.dumps({"macro": macro}, ensure_ascii=False) + ";\n",
        )


def run_demo(out_dir: Path) -> int:
    macro = json.loads(SAMPLE_PATH.read_text(encoding="utf-8"))
    write_outputs(out_dir, macro, with_bootstrap=True)
    print(f"[demo] 已生成演示数据 → {out_dir / 'macro.json'}")
    print(f"[demo] 已生成每日底稿 → {out_dir / 'daily_brief.txt'}")
    return 0


def load_previous(out_dir: Path) -> dict[str, dict[str, Any]]:
    path = out_dir / "macro.json"
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {}
    # 仅当上一次是真实数据时才允许失败沿用，避免把演示数据混入 live 快照
    if data.get("meta", {}).get("mode") != "live":
        return {}
    out: dict[str, dict[str, Any]] = {}
    for sec in data.get("sections", []):
        for it in sec.get("items", []):
            if it.get("id"):
                out[it["id"]] = it
    return out


def build_inputs(extra_series: dict[str, Any], long_ref: dict[str, Any],
                 shiller_cache: dict[str, Any], meta: dict[str, Any]) -> dict[str, Any]:
    """组装信号引擎输入快照 inputs.json。"""
    cape_payload: dict[str, Any] = {"dates": [], "values": []}
    try:
        if "df" not in shiller_cache:
            shiller_cache["df"] = load_shiller()
        df = shiller_cache["df"][["date", "CAPE"]].dropna()
        cape_payload = {
            "dates": [d.strftime("%Y-%m") for d in df["date"]],
            "values": [round(float(v), 2) for v in df["CAPE"]],
        }
    except Exception as exc:  # noqa: BLE001
        print(f"[warn] Shiller CAPE 历史读取失败，inputs.json 中估值分位将缺失：{exc}", file=sys.stderr)
    return {
        "meta": meta,
        "series": extra_series,
        "shiller": {"CAPE": cape_payload},
        "long_ref": long_ref,
    }


def run_live(out_dir: Path) -> int:
    previous = load_previous(out_dir)
    items: dict[str, dict[str, Any]] = {}
    errors: dict[str, str] = {}
    shiller_cache: dict[str, Any] = {}
    has_fred_key = bool(os.environ.get("FRED_API_KEY", "").strip())
    fred_fail_streak = 0

    for ind in INDICATORS:
        iid = ind["id"]
        kind = ind["kind"]
        try:
            if kind == "fred":
                dates, values = fetch_fred(ind)
            else:
                dates, values = fetch_shiller_series(kind, shiller_cache)
            item = build_item(ind, dates, values)
            items[iid] = item
            if kind == "fred":
                fred_fail_streak = 0
                if iid == "dgs10":
                    # 供 ERP 使用：与 10Y 卡片同源的 DGS10 日频序列，避免重复请求 FRED
                    shiller_cache["dgs10"] = (list(dates), list(values))
            print(f"[ok]   {iid:<9} {item['value']:>8}  {item['change']:>8}  {item['statusText']}  pct={item['percentile']}  asOf={item['asOf']}")
        except Exception as exc:  # noqa: BLE001
            errors[iid] = f"{type(exc).__name__}: {exc}"
            if kind == "fred":
                fred_fail_streak += 1
                if not has_fred_key and fred_fail_streak >= 2:
                    print(
                        "[error] FRED 免 Key CSV 连续 2 个指标失败，判定为被限流，提前中止以保留线上旧数据。"
                        " 建议在仓库 Secrets 配置 FRED_API_KEY。",
                        file=sys.stderr,
                    )
                    return 1
            if iid in previous:
                items[iid] = previous[iid]
                print(f"[warn] {iid:<9} 抓取失败，沿用旧值（{previous[iid].get('asOf', '?')}）：{errors[iid]}", file=sys.stderr)
            else:
                print(f"[fail] {iid:<9} 抓取失败且无历史值：{errors[iid]}", file=sys.stderr)
        # 官方源控频：免 Key 的 CSV 端点 8 秒/次（易被限流）；官方 API 有 Key 时 0.6 秒/次
        if ind["kind"] == "fred":
            time.sleep(0.6 if os.environ.get("FRED_API_KEY", "").strip() else 8.0)
        else:
            time.sleep(1.0)

    missing = [ind["id"] for ind in INDICATORS if ind["id"] not in items]
    if missing:
        print(f"[error] 缺少指标 {missing}，放弃写入以保留上一次可用数据。", file=sys.stderr)
        return 1

    now = datetime.now(CST)
    meta = {
        "mode": "live",
        "version": "4.0.0",
        "updatedLabel": now.strftime("%Y-%m-%d %H:%M"),
        "generatedAt": now.isoformat(timespec="seconds"),
        "asOf": max(it.get("asOf", "") for it in items.values()),
        "disclaimer": "本站仅聚合公开官方统计数据、历史分位计算与规则化模型信号，不构成任何投资建议。",
        "failed": sorted(errors.keys()),
    }

    # ---------- 扩展 FRED 序列：供信号引擎（inputs.json） ----------
    prev_inputs: dict[str, Any] = {}
    prev_inputs_path = out_dir / "inputs.json"
    if prev_inputs_path.exists():
        try:
            prev_inputs = json.loads(prev_inputs_path.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            prev_inputs = {}
    prev_series = prev_inputs.get("series", {})
    extra_series: dict[str, Any] = {}
    extra_failed: dict[str, str] = {}
    long_ref: dict[str, Any] = dict(prev_inputs.get("long_ref", {}))
    for sid, freq, years in EXTRA_SERIES:
        try:
            raw_dates, raw_values = fetch_fred_series(sid)
            s = pd.Series(raw_values, index=pd.to_datetime(raw_dates)).sort_index().dropna()
            s = s[~s.index.duplicated(keep="last")]
            if len(s) < 24:
                raise RuntimeError(f"history too short ({len(s)} rows)")
            if sid == "BAA10Y":
                # 长期参照：BAA-10Y 利差近 30 年分位（HY OAS 官方序列仅约 3 年，不能用来算长期分位）
                latest_baa = float(s.iloc[-1])
                cut = s.index[-1] - pd.DateOffset(years=30)
                win = s[s.index >= cut]
                pct_baa = int(round(float((win <= latest_baa).mean()) * 100))
                label_baa = "偏低" if pct_baa < 30 else ("正常" if pct_baa < 70 else "偏高")
                long_ref["BAA10Y"] = {
                    "percentile": pct_baa, "windowYears": 30, "current": round(latest_baa, 3),
                    "label": label_baa, "asOf": s.index[-1].strftime("%Y-%m-%d"),
                    "basis": "Moody's BAA 企业债利差（BAA10Y）近 30 年分位",
                }
            cutoff = s.index[-1] - pd.DateOffset(years=years)
            s = s[s.index >= cutoff]
            extra_series[sid] = {
                "freq": freq,
                "dates": [d.strftime("%Y-%m-%d") for d in s.index],
                "values": [round(float(v), 4) for v in s.values],
            }
            print(f"[extra] {sid:<14} rows={len(s):<5} last={s.index[-1].date()} val={float(s.iloc[-1]):.4f}")
        except Exception as exc:  # noqa: BLE001
            extra_failed[sid] = f"{type(exc).__name__}: {exc}"
            if sid in prev_series:
                extra_series[sid] = prev_series[sid]
                print(f"[warn] 扩展序列 {sid} 抓取失败，沿用旧值：{exc}", file=sys.stderr)
            else:
                print(f"[warn] 扩展序列 {sid} 抓取失败且无历史值：{exc}", file=sys.stderr)
        time.sleep(0.4 if has_fred_key else 8.0)

    # HY OAS 卡片改用“长期参照（BAA 利差分位）+ 3 个月变化”，去掉“近 3 年 96% 分位”的误导表达
    if "hyoas" in items and "BAA10Y" in long_ref:
        baa = long_ref["BAA10Y"]
        hy = items["hyoas"]
        hy["longRef"] = {
            "label": baa["label"], "percentile": baa["percentile"], "windowYears": baa["windowYears"],
            "basis": baa["basis"], "current": baa["current"],
        }
        hy["detail"] = (
            f"高收益债期权调整利差（HY OAS）是信用市场的“金丝雀”，往往领先股市见顶。"
            f"FRED 官方高收益序列仅约 3 年历史，分位参考意义有限，因此长期参照改用 Moody's BAA 企业债利差近 30 年分位："
            f"当前 BAA 利差 {baa['current']:.2f}%，处于 {baa['percentile']}% 分位（{baa['label']}）；"
            f"同时重点观察 HY OAS 本身近 3 个月的方向（当前 3 个月变化 {hy['trend3m']['change']}）。"
        )

    # 保存 inputs.json（供 signals.py 纯函数打分）
    inputs_payload = build_inputs(extra_series, long_ref, shiller_cache, {
        "mode": "live",
        "updatedLabel": meta["updatedLabel"],
        "generatedAt": meta["generatedAt"],
        "asOf": meta["asOf"],
        "failed": sorted(extra_failed.keys()),
    })
    # Shiller CAPE 历史读取失败时沿用上一次 inputs.json 中的数据
    if not inputs_payload["shiller"]["CAPE"]["values"] and prev_inputs.get("shiller"):
        inputs_payload["shiller"] = prev_inputs["shiller"]
    atomic_write(prev_inputs_path, json.dumps(inputs_payload, ensure_ascii=False, separators=(",", ":")) + "\n")

    macro = build_macro(items, meta)
    write_outputs(out_dir, macro, with_bootstrap=False)
    print(f"[done] 已写入 {out_dir / 'macro.json'}（更新于 {meta['updatedLabel']}，失败沿用 {len(errors)} 项）")
    print(f"[done] 已写入 {prev_inputs_path}（扩展序列 {len(extra_series)}/{len(EXTRA_SERIES)}，失败 {len(extra_failed)} 项）")
    return 0


def load_dotenv() -> None:
    """读取项目根目录或 etl/ 下的 .env（不覆盖已有环境变量），方便本地配置 FRED_API_KEY。"""
    for path in (ROOT / ".env", ROOT / "etl" / ".env"):
        if not path.exists():
            continue
        try:
            for raw in path.read_text(encoding="utf-8").splitlines():
                line = raw.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, val = line.split("=", 1)
                key = key.strip()
                val = val.strip().strip('"').strip("'")
                if key and key not in os.environ:
                    os.environ[key] = val
        except Exception as exc:  # noqa: BLE001
            print(f"[warn] 读取 {path} 失败：{exc}", file=sys.stderr)


def main(argv: list[str] | None = None) -> int:
    load_dotenv()
    parser = argparse.ArgumentParser(description="MacroRadar data ETL")
    parser.add_argument("--demo", action="store_true", help="生成演示数据，不访问外网")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT, help="输出目录（默认 site/data）")
    args = parser.parse_args(argv)
    out_dir: Path = args.out.resolve()
    if args.demo:
        return run_demo(out_dir)
    return run_live(out_dir)


if __name__ == "__main__":
    sys.exit(main())
