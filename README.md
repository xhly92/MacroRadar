# MacroRadar · 美股宏观与市场水位面板

把散落在 FRED、Robert Shiller、CNN Business、Yahoo Finance 的公开宏观与市场指标整理到同一屏，并在每个读数旁附上**历史分位与区间标尺**。

**在线地址：** https://xhly92.github.io/MacroRadar/

> **定位：只展示信息，不替用户下决策。**
> 本站不输出买卖建议、目标价、仓位建议或策略预测，也不做收益或回撤承诺。每个指标只回答“当前读数在历史上处于什么位置”，如何解读与决策完全由您自主判断。

---

## 页面结构：三层漏斗

| 层级 | 内容 | 说明 |
| --- | --- | --- |
| **第一层：首屏总览** | 全局客观水位概览 + 数据过期提醒（>2天）+ 分周期信号对照（长/中/短）+ 近期值得留意的变化 + 分类筛选 + 精选 / 全部切换 | 四类水位用“历史 xx% 分位（区间词）”概括；同时列出长期/中期/短期三层信号是否一致及关键越线/变动；默认展示「精选 8 项」，可一键切到「全部 21 项」 |
| **第二层：指标卡片墙** | 4 个分类、21 张指标卡（精选 8 张 ★） | 每张卡包含：人话问题 + 观察周期标签（长期/中期/短期）+ 当前数值 + 环比变化 + 迷你趋势线 + 状态胶囊 + 底部一句客观解读（ERP 另附实际利率口径对照） |
| **第三层：指标详情** | 点击任意卡片，在屏幕正中弹出详情弹窗（带遮罩，移动端同样居中），不再常驻右侧占位 | 人话标题 + 观察周期说明 + 一句话解读 + 走势切换 + 历史分位刻度条 + **历史同类读数后的标普500表现分布** + 定义与标尺 + 原始来源 + 复制底稿 + 导出图卡 |

其他页面：

- **机构 13F**：SEC EDGAR 13F-HR 最近两季持仓对比（明确标注法定 45 天以上滞后）
- **AI 产业链图谱**：人工维护的算力与应用产业链图谱（显著标注最后更新时间）
- **数据说明与来源**：分位算法、周期标签、ERP 双口径、历史表现分布说明、更新机制、数据源与 21 项指标清单
- **关于作者**：作者介绍、做站动机、原则与关注入口

---

## 21 个指标（4 类；★ 为默认精选 8 项）

| 分类 | 周期 | 指标 | 数据源与代码 | 频率 | 分位窗口 |
| --- | --- | --- | --- | --- | --- |
| 估值水位 | 长期 | ★ 标普500 席勒市盈率 Shiller PE | FRED / Robert Shiller · CAPE | 月度 | 近 30 年 |
| 估值水位 | 长期 | ★ 股权风险溢价 ERP | FRED / Robert Shiller · E/P − DGS10（对照 DFII10） | 月度 | 近 30 年 |
| 估值水位 | 长期 | 标普500 静态市盈率 S&P 500 P/E | FRED / Robert Shiller · P/E | 月度 | 近 30 年 |
| 估值水位 | 长期 | 标普500 股息率 Dividend Yield | FRED / Robert Shiller · D / P | 月度 | 近 30 年 |
| 利率与流动性 | 长期 | ★ 10年期美债收益率 10Y Treasury | FRED · DGS10 | 日度 | 近 30 年 |
| 利率与流动性 | 中期 | ★ 美联储净流动性 Fed Net Liquidity | FRED · WALCL − WTREGEN − RRPONTSYD | 周度（周五） | 近 20 年 |
| 利率与流动性 | 中期 | 芝加哥联储金融条件指数 Chicago Fed NFCI | FRED · NFCI | 周度 | 近 30 年 |
| 利率与流动性 | 中期 | 3M-10Y 期限利差 Yield Curve | FRED · T10Y3M | 日度 | 近 30 年 |
| 利率与流动性 | 中期 | 联邦基金实际利率 Real Fed Funds | FRED · DFF − PCEPILFE 同比 | 月度 | 近 30 年 |
| 宏观景气 | 中期 | ★ 核心 CPI 同比 Core CPI YoY | FRED · CPILFESL | 月度 | 近 30 年 |
| 宏观景气 | 中期 | ★ 非农新增就业 Non-farm Payrolls | FRED · PAYEMS 3 个月均值 | 月度 | 近 30 年 |
| 宏观景气 | 中期 | 初请失业金人数 Jobless Claims | FRED · ICSA | 周度 | 近 30 年 |
| 宏观景气 | 中期 | 芝加哥联储全国活动指数 CFNAI | FRED · CFNAIMA3 | 月度 | 近 30 年 |
| 宏观景气 | 中期 | 萨姆规则衰退指标 Sahm Rule | FRED · SAHMREALTIME | 月度 | 近 30 年 |
| 情绪与走势 | 短期 | ★ CNN 恐慌贪婪指数 Fear & Greed | CNN Business 公开 JSON | 日度 | 近 1 年（接口限制） |
| 情绪与走势 | 短期 | ★ 标普500 距历史高点 S&P 500 Drawdown | FRED · SP500 | 日度 | 近 10 年 |
| 情绪与走势 | 短期 | 芝加哥 VIX 波动率 VIX Index | FRED · VIXCLS | 日度 | 近 30 年 |
| 情绪与走势 | 短期 | 标普500 距 200 日均线 S&P 500 vs 200DMA | Yahoo Finance · SPY vs 200DMA | 日度 | 近 20 年 |
| 情绪与走势 | 中期 | 美国企业债信用利差 Baa OAS | FRED · BAA10Y | 日度 | 近 30 年 |
| 情绪与走势 | 短期 | 行业广度 Sector Breadth | Yahoo Finance · 11 个 SPDR 行业 ETF vs 200DMA | 日度 | 近 8 年（XLC 2019 起） |
| 情绪与走势 | 短期 | 等权 vs 市值加权 RSP / SPY 3M | Yahoo Finance · RSP / SPY 近 3 月收益差 | 日度 | 近 20 年 |

---

## 数据口径

- **历史分位**：当前值在最近 N 年（默认 30 年；数据不足按可得历史，卡片标注实际窗口）内的百分位排名。日/周序列用全部观测，月度序列用月度观测。
- **区间刻度**：详情页刻度条使用同一窗口的 10% / 50% / 90% 分位作为低位 / 中位 / 高位，并用当前分位位置标注圆点；避免 2020 年疫情等极端值把线性坐标拉坏。
- **状态胶囊**：使用客观刻度词（如“偏高区间”“极低区间”“中性偏紧”“未触发”），颜色仅表达语义温度：红=偏高/偏紧/风险累积，琥珀=中性偏高/需留意，绿=低位/宽松/健康，灰=中性。不使用 `+1 / 0 / −1` 之类交易评分。
- **四类水位概览**：
  - 美股估值：CAPE、静态 PE、股息率（反向）、ERP（反向）分位均值；
  - 利率与流动性：10Y 收益率、实际联邦基金利率、净流动性（反向）、3M-10Y 利差（反向）、NFCI 分位均值，作为“紧度”指标；
  - 宏观景气：CFNAI、非农（3 月均值）、初请（反向）分位均值；
  - 市场情绪：CNN 恐慌贪婪、VIX（反向）、标普距 200 日线、Baa 利差（反向）分位均值。
- **重要说明**：
  - 高收益债利差（HY OAS）在 FRED 官方 API 当前仅返回近 3 年数据，因此本站使用可得 30 年历史的 **Moody's Baa 企业债利差（BAA10Y）** 作为信用利差指标，并在卡片与指标清单中明确标注。
  - CNN 恐慌贪婪指数公开接口仅提供约 1 年历史，分位窗口如实标注为“近 1 年”。
  - 行业广度需 11 个行业 ETF 均有 200 日均线，XLC（2018 年上市）导致历史起点为 2019 年，分位窗口按实际约 8 年计算。
  - 标普 500 距历史高点使用 FRED `SP500` 日线（可得约 10 年），分位窗口标注为近 10 年。
  - 所有指标均在数据说明页提供原始来源链接；卡片底部显示数据频率与截至日期。

> 免责声明：本站仅聚合公开数据与历史分位计算，不构成任何买卖建议或投资预测，决策完全由您自主判断。

---

## 项目结构

```
MacroRadar/
├─ etl/
│  ├─ fetch_macro.py           # FRED / Shiller 抓取与通用工具库（build_panel 复用其请求与 Shiller 解析）
│  ├─ fetch_prices.py          # Yahoo Finance 20 年 ETF 日线：SPY/RSP + 11 个行业 ETF，计算广度与等权相对强弱
│  ├─ build_panel.py           # 主 ETL：20 张指标卡 + 4 项水位概览 + panel.json + 客观底稿 / 短文 / RSS
│  ├─ fetch_13f.py             # SEC EDGAR 13F-HR 抓取与两季对比 → site/data/13f.json
│  ├─ data/cusip_ticker_map.json  # 13F CUSIP → 股票代码映射缓存
│  ├─ requirements.txt
│  └─ .env                     # 本地放 FRED_API_KEY（不入库）
├─ site/
│  ├─ index.html               # 单页应用：宏观水位 / 13F / AI 产业链 / 数据说明与来源 / 关于作者
│  ├─ feed.xml                 # RSS 数据快照（由 build_panel.py 生成）
│  ├─ assets/
│  │  ├─ app.js                # 面板渲染、详情、导出图卡、13F、AI 产业链
│  │  ├─ custom.css            # 面板主题变量与组件样式（深浅色）
│  │  ├─ tailwind.css          # 预编译 Tailwind（供 13F/弹窗等沿用）
│  │  ├─ site-config.js        # 作者名、默认水印、关注渠道、关于页文案（改这里全站联动）
│  │  └─ vendor/modern-screenshot.umd.js
│  └─ data/
│     ├─ panel.json            # 面板主数据（20 张卡片 + 概览 + 指标清单）
│     ├─ daily_brief.txt       # 全部指标的客观底稿（可复制给 AI / 笔记）
│     ├─ weekly_report.txt     # 周报版底稿
│     ├─ social_post.txt       # 可直接发布的数据短文（客观版）
│     ├─ prices.json           # ETF 价格衍生数据（panel.json 的输入）
│     ├─ 13f.json              # 机构 13F 数据
│     └─ extras.js             # AI 产业链图谱静态数据
├─ tools/
│  ├─ selftest_etl.py          # ETL 自检 + 面板分位/分区/卡片/概览单测
│  ├─ check_tailwind.py        # 检查页面使用的 Tailwind 类是否都有样式
│  └─ cdp_check.mjs            # 本地无头浏览器自检（主题、卡片、详情、导出、无横向溢出）
├─ .github/workflows/update-data.yml  # 数据抓取 → 校验 → 提交 → 部署 GitHub Pages
├─ preview.bat                 # Windows 一键本地预览
└─ README.md
```

---

## 数据更新（GitHub Actions）

`.github/workflows/update-data.yml` 每天北京时间 08:00 与 22:00 运行，也支持 `workflow_dispatch` 和向 `main` 推送触发：

1. `python etl/fetch_prices.py`：抓取 SPY / RSP / 11 个 SPDR 行业 ETF 20 年日线，生成 `prices.json`。
2. `python etl/build_panel.py`（需要 `FRED_API_KEY` Secret）：抓取 FRED、Shiller、CNN 数据，计算 20 张卡片与水位概览，写入 `panel.json` 及三份文字产物 + `feed.xml`。
3. `python etl/fetch_13f.py`：抓取 SEC EDGAR 13F-HR。
4. 校验产物结构后提交数据文件并部署 `site/` 到 GitHub Pages。

容错：任一指标失败时沿用上一次 `panel.json` 中该卡片，并在 `meta.failed` 中记录，页面顶部同步胶囊会变为琥珀色提示；不写入半成品。

本地运行：

```bash
# 1) 安装依赖
pip install -r etl/requirements.txt

# 2) 在项目根目录创建 .env，写入 FRED_API_KEY=你的_key（CNN / Yahoo 不需要 key）

# 3) 运行 ETL
python etl/fetch_prices.py
python etl/build_panel.py
python etl/fetch_13f.py

# 4) 本地预览
python -m http.server 8765 --directory site
# 打开 http://127.0.0.1:8765/index.html
```

可选环境变量：`SITE_URL`（RSS 与短文里的站点链接，默认 `https://xhly92.github.io/MacroRadar/`）。

自检：

```bash
python tools/selftest_etl.py       # ETL + 面板单测
python tools/check_tailwind.py     # 样式覆盖检查（忽略 JS 字符串误报）
node tools/cdp_check.mjs           # 需要先启动本地服务器与调试端口 Chrome
```

---

## 修改作者 / 关注渠道 / 水印

全部集中在 `site/assets/site-config.js`：

- `author`：作者名
- `watermark`：导出图卡默认水印（当前 `@xhly92 · MacroRadar`）
- `channels`：GitHub / RSS / 邮箱已启用；公众号、小红书、X 的配置行已预留，取消注释并填真实名称与链接即可自动出现在关注区、关于页和页脚
- `about`：关于页的“我是谁 / 为什么做这个站 / 做站原则 / 免责声明”

---

## 设计取舍

- **信息，不是观点**：卡片只给读数、客观人话解读、历史分位和变化；不给目标价、仓位比例、买卖评分或主观建议。
- **首屏极简**：四类水位概览 + 分类筛选 + 精选 / 全部切换；首次进入默认只展示「精选 8 项」（每组 2 张，2 列大卡铺满整行），一键切到「全部 20 项」（4 列紧凑卡，分组数量 4 / 4 / 5 / 7），选择会被记住；搜索时自动覆盖全部 20 项。详情收进点击卡片后在屏幕正中弹出的弹窗（移动端同样居中），点击遮罩空白处、关闭按钮或按 Esc 即可收起。
- **每张卡讲人话**：主标题是大白话问题，下面一行灰色小字保留中文指标名 · 英文缩写；数值旁只写翻译后的近 1 个月变化（bps / pp → -0.12%）；底部是一句随当前读数动态生成的客观事实翻译（如“股票盈利回报低于美债利率，性价比偏低”），不给买卖建议。反直觉指标（初请失业金、距高点回撤、萨姆规则、行业广度、CNN 情绪）卡片正面不再硬套“历史 X% 分位”，改用客观状态词，分位刻度条保留在详情弹窗里。
- **轻量底稿**：详情页默认只放一句定义 + 历史标尺；“复制指标底稿 / 导出分享图卡”是次级按钮，不抢普通访客视线。
- **主题**：默认深色（与主视觉一致），右上角可切换浅色并持久化；深浅色均使用同一套 CSS 变量。
