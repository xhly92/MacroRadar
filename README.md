# MacroRadar · 美股决策雷达（V4.0）

> 先给结论，再给证据；只在有变化时打扰；规则公开、有回测。

把 FRED、Robert Shiller、Yahoo Finance 的公开数据压成**一个档位 + 一个战术分 + 利空/利多/结论三句话**：
趋势（35%）+ 周期（30%）+ 流动性与信用（35%）= 战术分 0–100 → 五档结论（积极 / 偏多 / 中性 / 偏防守 / 防守）；
估值单独展示，只回答“未来 5–10 年大概能赚多少”，不参与短期择时。档位每周五美股收盘后确认一次（含防抖与快速熔断），支持 RSS 订阅周报与变档提醒；每周结论同时自动生成可直接发布到公众号 / 小红书 / X 的短文（`site/data/social_post.txt`）。

- 站点入口：`site/index.html`（纯静态，无构建步骤、无服务器）
- 数据模式：未配置数据更新前默认展示**演示原型数据**；GitHub Actions 成功跑批后自动切换为**实时官方数据**
- 13F 机构异动（V2.0）与 AI 产业链图谱（V3.0）保持不变

## 1. 页面与功能

| 模块 | 内容 |
| --- | --- |
| **决策雷达（默认首页，V4.1）** | A 结论卡：档位 / 战术分 / 上周对比 + **固定三段式「利空 / 利多 / 结论」各一句** + 估值规则行（“估值只限制仓位上限、不参与择时”）→ B 分人群三栏（每栏压成 2 行要点，点击弹窗看完整说明）→ C 四大支柱仪表 → D 本周变化 → E 触发条件 → F 历史类似情况与回测要点（“用一点收益换大幅降低回撤”）→ 关注作者区 → G 可折叠证据层 |
| **关注与关于（V4.1）** | 首页底部固定关注区（GitHub / RSS / 邮箱；公众号、小红书、X 在 `site/assets/site-config.js` 填好即自动出现）+ 页脚关注入口 + 「关于作者」Tab（我是谁、为什么做站、投资观、本周可发布短文一键复制） |
| 方法论与回测（新 Tab） | 完整规则表（趋势 4 / 周期 5 / 风险 4 个子信号 + 估值口径）、五档与仓位映射、防抖与熔断规则、合规措辞；回测净值曲线（规则策略 vs 一直持有）、关键指标、分档后续收益统计、局限与数据口径 |
| 指标详情弹窗 | 放大趋势图、区间、方向标签、对档位贡献、判读逻辑、官方来源、可一键复制的 AI 核实底稿 |
| 导出本周决策卡片 | 16:9 / 3:4 切换、自定义水印（默认 `@xhly92 · MacroRadar`，来自 `site-config.js`）、2x 高清 PNG；**结论在最前**（档位、分数、利空/利多/结论、下一步触发条件），指标网格在后 |
| 每日底稿 `daily_brief.txt` | 结论在最前（档位 / 分数 / 利空 / 利多 / 结论 / 相对仓位 / 长期水位 / 估值规则 / 四支柱 / 本周变化 / 触发条件 / 分人群参考），12 指标速览在后；`weekly_report.txt` 为周报版，`social_post.txt` 为可直接发布的短文 |
| RSS 订阅 | `site/feed.xml`：档位变化与每周确认各一条，页面顶部与页脚均有入口 |
| 13F 机构异动（V2.0） | SEC EDGAR 实时抓取 17 家重点机构最近两期 13F-HR：总市值、环比、新建仓 / 清仓、大幅加减仓 Top 5、前五大重仓、SEC 原始申报链接 |
| AI 产业链图谱（V3.0） | 6 大环节结构化研究框架：卡脖子瓶颈、2-3 个追踪指标、代表标的与关键验证信号 |
| 深浅双主题 | 跟随开关并记忆到 `localStorage` |

## 2. 决策模型（V4.0）

### 2.1 总体结构

```text
趋势 Trend 35% ──┐
周期 Cycle 30% ──┼──▶ 战术分 0-100 ──▶ 五档结论（每周五确认，防抖 +3 分 / 连续 2 周；快速熔断即时降防守）
风险 Risk  35% ──┘
估值 Valuation（不计入战术分）──▶ 长期水位 / 10 年预期实际回报 / ERP
增长 × 通胀 四象限 ──▶ 风格与行业倾向（仅到行业/风格层面）
```

- 每个子信号只取 **+1 / 0 / −1**；支柱分 = 子信号均值映射到 0–100；战术分 = 三支柱加权。
- 估值不参与短期择时，避开“CAPE 一直红灯、错过牛市”。

### 2.2 子信号规则（当前实现，回测后微调）

| 支柱 | 子信号 | 数据 | +1 | −1 |
| --- | --- | --- | --- | --- |
| 趋势 35% | 标普 vs 200 日均线 | FRED `SP500` 日线 | 在均线上方 | 跌破均线 2% 以上 |
| 趋势 | 200 日均线斜率 | 同上 | 比 20 个交易日前高 | 比 20 个交易日前低 |
| 趋势 | 板块广度 | 11 个 SPDR 行业 ETF 日线 | ≥ 8 个站上各自 200 日线 | ≤ 4 个 |
| 趋势 | 等权 vs 市值加权 | RSP / SPY 近 3 个月相对表现 | 等权不弱于市值加权 | 落后超过 5% |
| 周期 30% | 衰退预警 | FRED `SAHMREALTIME` | < 0.3 | ≥ 0.5 |
| 周期 | 就业边际 | FRED `ICSA` 4 周均值 vs 52 周低点 | 涨幅 < 10% | 涨幅 > 20% |
| 周期 | 经济活动 | FRED `CFNAIMA3` | > −0.35 | < −0.7 |
| 周期 | 通胀方向 | 核心 PCE（`PCEPILFE`）3 个月年化 vs 12 个月同比 | 3 个月 < 12 个月（降温） | 3 个月高出 12 个月 0.5pp 以上（再加速） |
| 周期 | 联储方向 | `DFEDTARU` 最近一次变动 + `T10Y3M` | 降息周期且曲线为正 | 加息中，或倒挂后快速转正（近 12 个月曾倒挂且当前 > +0.25%） |
| 风险 35% | 信用利差 | `BAMLH0A0HYM2` 3 个月变化 | 变化 ≤ 0（收窄或稳定） | 走阔超过 100bp |
| 风险 | 金融条件 | FRED `NFCI` | < −0.3（宽松） | > 0（偏紧） |
| 风险 | 波动率期限结构 | `VIXCLS / VXVCLS` | < 0.9（平静） | > 1.0（恐慌倒挂） |
| 风险 | 净流动性 | `WALCL − WTREGEN − RRPONTSYD` 13 周变化 | 增加 | 减少超过 3% |
| 估值 | 长期水位 | CAPE 1950 年至今分位 + 近 20 年分位 | 分位越低越便宜 | 分位越高越贵 |
| 估值 | 10 年预期实际回报 | ≈ 1 / CAPE（粗略但经典，区间估计） | — | — |
| 估值 | 股债性价比 | ERP = 标普盈利收益率 − 10Y 美债 | — | — |

### 2.3 五档结论与相对仓位

| 战术分 | 档位 | 相对你平时的股票仓位 | 一句话 |
| --- | --- | --- | --- |
| ≥ 75 | 🟢 积极 | 100%（可略超配） | 趋势、经济、信用都支持，正常持有，回调可加 |
| 60–75 | 🟢 偏多 | 90–100% | 大方向向好，有个别隐患 |
| 45–60 | 🟡 中性 | 75–90% | 信号分歧，不追高，按计划执行 |
| 30–45 | 🟠 偏防守 | 60–75% | 风险在积累，降低进攻性，提高现金/短债 |
| < 30 | 🔴 防守 | 40–60% | 多项压力信号共振，优先保护本金 |

**防抖规则（实现见 `etl/signals.py::apply_confirmation`）**
- 档位只在**每周五美股收盘后**确认一次（北京时间周六 06:00 起的批处理）；数据与战术分每天更新。
- 升档需要分数超过目标档位阈值 **+3 分**，或连续 2 周达到阈值；降档同理（低于当前档位下限至少 3 分，或连续 2 周跌破）。
- **快速熔断**：标普跌破 200 日均线 + HY 利差 1 个月走阔超 100bp + VIX 期限结构倒挂（VIX/3M VIX > 1.0）同时发生，当天直接降到防守档。

### 2.4 增长 × 通胀四象限

| 象限 | 历史相对占优 | 历史相对落后 |
| --- | --- | --- |
| 复苏（增长↑ 通胀↓） | 科技、小盘、可选消费 | 公用事业、必需消费 |
| 过热（增长↑ 通胀↑） | 能源、材料、工业、价值 | 长久期成长、长债 |
| 滞胀（增长↓ 通胀↑） | 必需消费、医疗、短债/现金、黄金 | 小盘、可选消费 |
| 衰退（增长↓ 通胀↓） | 长期美债、公用事业、高质量大盘 | 能源、金融、小盘 |

> 象限由周期支柱的增长子信号与通胀方向合成；表格为方案初版风格倾向，仅到行业/风格层面，不构成个股买卖指令。

### 2.5 回测结果（`etl/backtest.py`，1990-02 → 2026-12，443 个月，月度）

> 对外口径：**用一点收益换大幅降低回撤**（年化只差约 0.2pp，最大回撤改善约 15pp），不要说成“跑赢标普”。

| 指标 | 规则策略（档位映射仓位） | 一直持有标普 500（价格回报） |
| --- | --- | --- |
| 年化收益 | **+8.98%** | +8.79% |
| 最大回撤 | **−36.16%** | −50.82% |
| 年化波动率 | **10.47%** | 12.22% |
| 夏普比率 | **0.87** | 0.75 |
| 变档次数 / 年 | 3.55 | 0 |

分档统计（原始分数，之后 6 个月）：防守档 n=4 均值 −19.8%、下跌概率 75%；偏防守 n=36 均值 +5.3%、下跌概率 44%；中性 n=53 均值 +1.4%、下跌概率 43%；偏多 n=155 均值 +6.0%、下跌概率 19%；积极 n=196 均值 +5.4%、下跌概率 20%。

**回测通过上线门槛**：最大回撤明显低于持有，年化收益未跑输。局限（完整列表见 `backtest.json` 与页面）：
- 月度频率、标普价格回报（不含股息/成本/税费/滑点）；未模拟周度确认与快速熔断。
- 1990 年以来行业 ETF 广度、RSP/SPY 在长期样本不可得 → 记中性 0；HY OAS 官方仅约 3 年 → 用 `BAA10Y` 3 个月变化 > 0.5pp 代理；净流动性 2003 年起才可得 → 记 0。
- 2007 年前无 3 个月 VIX → 用 VIX <17 / >28 作为期限结构近似代理。
- 历史统计不代表未来，存在过拟合与失效风险。

## 3. 目录结构

```text
MacroRadar/
├─ site/                        # 部署目录（GitHub Pages / Cloudflare Pages / Vercel）
│  ├─ index.html
│  ├─ feed.xml                  # V4.0：RSS 订阅（周报 + 变档提醒）
│  ├─ assets/
│  │  ├─ tailwind.css           # 预编译样式
│  │  ├─ custom.css             # 自定义样式与补齐的工具类
│  │  ├─ app.js                 # 决策雷达渲染、回测页、关于页、关注区、弹窗、导出、13F、AI 产业链
│  │  ├─ site-config.js         # V4.1：作者名、水印、关注渠道、关于页文案（改这里全站生效）
│  │  └─ vendor/modern-screenshot.umd.js
│  └─ data/
│     ├─ macro.json             # 12 个宏观与估值指标（含 trend3m、HY longRef）
│     ├─ inputs.json            # V4.0：扩展 FRED 原始序列 + Shiller CAPE 历史（信号引擎输入）
│     ├─ prices.json            # V4.0：SPY / 11 行业 ETF / RSP 派生趋势与广度
│     ├─ signal.json            # V4.0：档位、战术分、支柱、子信号、变化、触发、证据卡、规则
│     ├─ backtest.json          # V4.0：月度回测曲线、指标、分档统计、局限
│     ├─ daily_brief.txt        # 每日核实底稿（结论在最前）
│     ├─ weekly_report.txt      # V4.0：每周确认版周报
│     ├─ social_post.txt        # V4.1：本周可发布短文（公众号 / 小红书 / X 通用底稿）
│     ├─ 13f.json               # V2.0：17 家机构 13F 对比结果
│     ├─ extras.js              # V3.0：AI 产业链结构化数据
│     └─ demo-bootstrap.js      # 演示兜底数据（file:// 直接打开时生效）
├─ etl/
│  ├─ fetch_macro.py            # FRED + Shiller 12 指标 + 扩展序列/inputs.json + 方向字段 + HY 长期参照
│  ├─ fetch_prices.py           # V4.0：Yahoo Finance Chart API（Stooq 兜底）ETF 日线 → prices.json
│  ├─ signals.py                # V4.0：纯函数打分引擎（子信号→支柱→战术分→防抖/熔断→signal.json/feed.xml）
│  ├─ backtest.py               # V4.0：1990 年至今月度回测与分档统计 → backtest.json
│  ├─ signal_state.json         # V4.0：上周确认档位、子信号快照、历史（防抖与本周变化）
│  ├─ fetch_13f.py              # SEC EDGAR 13F 抓取、聚合与季度对比
│  ├─ data/cusip_ticker_map.json
│  ├─ sample_macro.json         # 演示数据源
│  └─ requirements.txt
├─ tools/
│  ├─ selftest_etl.py           # ETL + 信号引擎单元测试（固定输入 → 固定档位/防抖/熔断）
│  ├─ check_tailwind.py         # 检查动态类名是否被样式覆盖
│  └─ cdp_check.mjs             # Chrome 调试协议自检（主题/弹窗/导出/移动端/方法论页）
└─ .github/workflows/update-data.yml   # 每天 08:00 / 22:00（北京时间）抓数 + 周六回测 + 提交 + 部署
```

## 4. 本地运行

```powershell
# 1) 依赖
pip install -r etl/requirements.txt

# 2) 配置 FRED Key（建议，免费申请：https://fredaccount.stlouisfed.org/apikeys）
#    复制 .env.example 为 .env，填入 FRED_API_KEY=...

# 3) 按顺序跑批（本地预览只需预览页面，不必每次重抓）
python etl/fetch_macro.py      # 宏观 12 指标 + inputs.json（扩展 FRED 序列）
python etl/fetch_prices.py     # SPY / 11 行业 ETF / RSP → prices.json
python etl/signals.py          # 打分 → signal.json / daily_brief.txt / weekly_report.txt / feed.xml，并写 signal_state.json
python etl/backtest.py         # 每周跑一次即可 → backtest.json
python etl/fetch_13f.py        # 13F（较慢，按需）

# 4) 自检
python tools/selftest_etl.py
python tools/check_tailwind.py

# 5) 本地预览（绝对路径，不要在用户目录下用相对路径）
python -m http.server 8765 --directory D:\Project\MacroRadar\site
# 打开 http://127.0.0.1:8765/ 或 http://127.0.0.1:8765/index.html
```

> 也可双击根目录 `preview.bat`。直接双击 `site/index.html` 时仅演示兜底数据生效；正式查看请走 HTTP 服务。

`signals.py` 支持 `--dry-run` 与 `--now 2026-12-20T09:50:00+08:00` 便于复现某一天的档位；`--out` / `--state` 可改输出路径。

## 5. 数据源与口径

| 数据 | 来源 | 用途 | 备注 |
| --- | --- | --- | --- |
| 核心 PCE / CPI / 失业率 | FRED `PCEPILFE` `CPIAUCSL` `UNRATE` | 周期、证据卡 | 月频 |
| 联邦基金上限 / 10Y / 10Y-2Y / 10Y-3M | FRED `DFEDTARU` `DGS10` `T10Y2Y` `T10Y3M` | 周期、利率证据 | 日频 |
| 美联储总资产 / TGA / 隔夜逆回购 | FRED `WALCL` `WTREGEN` `RRPONTSYD` | 净流动性 13 周变化 | 周/日频 |
| HY OAS | FRED `BAMLH0A0HYM2` | 风险子信号、信用证据 | 官方仅约 3 年；长期参照改用 BAA 利差 30 年分位 + HY 3 个月变化 |
| BAA-10Y 利差 | FRED `BAA10Y` | HY 长期参照、回测代理 | 1986 年起日频 |
| 萨姆规则 / 初请 / CFNAI / NFCI / VIX / 3M VIX | FRED `SAHMREALTIME` `ICSA` `CFNAIMA3` `NFCI` `VIXCLS` `VXVCLS` | 周期与风险子信号 | — |
| 标普 500 日线 | FRED `SP500` | 趋势（均线、斜率） | FRED 仅近 10 年；回测用 Shiller 月度 |
| SPY / RSP / 11 SPDR 行业 ETF | Yahoo Finance Chart API（复权日线）；Stooq 兜底 | 板块广度、等权 vs 市值加权 | Stooq 会返回 JS 挑战页，实测 Yahoo 为主源 |
| CAPE / PE / ERP | Shiller `ie_data.xls` + FRED `DGS10` | 估值单独展示、证据卡 | 近月盈利沿用最近披露值（ffill） |
| 标普 500 长期月线 | Shiller `ie_data.xls` | 月度回测与分档统计 | 价格回报，不含股息 |

- 所有 12 指标新增 `trend3m`（近 3 个月方向、变化、好坏色调），信号引擎与证据卡片据此给出“↑ 加速 / → 平稳 / ↓ 改善”。
- HY OAS 不再展示“近 3 年 96% 分位”的误导表达；卡片与弹窗显示“长期参照：偏低/正常/偏高（BAA 利差 30 年分位）+ HY 3 个月变化”。
- 熔断沿用既有机制：任一指标抓取失败沿用上一次 live 快照对应项；全量/关键缺失不覆盖旧文件并以非零码退出；写入前 `.tmp` 原子替换。
- `prices.json` / `inputs.json` 失败时逐项沿用旧值；`backtest.json` 失败时保留上一版不覆盖。

## 6. 部署与自动更新（GitHub Pages）

`.github/workflows/update-data.yml` 每次运行完成：`fetch_macro → fetch_prices → signals → [周六] backtest → fetch_13f → 校验 → 提交 → 部署 site/`。

- **定时**：每天北京时间 08:00 / 22:00；**回测**：每周六 UTC（北京时间周六 08:00 批，即周五美股收盘确认后的第一轮）或手动触发。
- **推送即部署**：改动 `etl/**`、`site/index.html`、`site/assets/**`、工作流或 README 并推送到 `main`。
- **手动**：Actions → Update MacroRadar data and deploy Pages → Run workflow。
- 校验内容包括：`macro.json` 12 指标、`prices.json` 11 行业、`inputs.json` ≥12 扩展序列与 CAPE 历史、`signal.json` 13 子信号/4 支柱/证据卡、`backtest.json` 5 档与曲线。
- 提交文件新增：`site/data/{prices,inputs,signal,backtest}.json`、`site/{feed.xml}`、`site/data/{weekly_report.txt,social_post.txt}`、`etl/signal_state.json`。
- **RSS 链接**默认使用 `https://xhly92.github.io/MacroRadar/`；换域名/仓库时设置环境变量 `SITE_URL`（或在 `signals.py::build_feed_xml` 修改默认值）。

首次使用步骤、Secrets 配置（`FRED_API_KEY`）与 Cloudflare Pages / Vercel 替代部署同 V1–V3，保持不变。

## 7. 设计取舍（方案第 8 节默认决定）

1. **结论强度**：给“相对你平时的股票仓位”百分比 + 文字档位（方案默认）。
2. **确认频率**：每周五美股收盘后确认（防抖 + 快速熔断例外）。
3. **价格源**：实测 Stooq 返回 JS 挑战页，主源改为 Yahoo Finance Chart API，Stooq 保留为兜底。
4. **推送渠道**：先落地 RSS（`feed.xml`：周报 + 变档条目）+ 页面订阅入口；邮件 / Telegram / 企业微信 / 飞书 webhook 留待后续接入（信号状态与 feed 已就绪）。
5. **回测门槛**：按方案执行，P2 回测通过（回撤明显降低、收益未跑输）后才上线“建议”层；不达标应回头调规则。

## 8. 前端约定与二次开发

- 规则与文案集中在 `etl/signals.py`（`RULE_BOOK`、`PILLARS`、`REGIMES`、`QUADRANTS`），前端只渲染 `signal.json`，方法论页表格也来自 `signal.json.rules`，避免双份维护。
- `macro.json` 结构不变，新增字段 `trend3m` 与 `hyoas.longRef`；旧 demo 数据仍可渲染证据层（无 `signal.json` 时显示生成提示）。
- 作者名、默认水印、关注渠道、关于页文案集中在 `site/assets/site-config.js`（`window.__MACRORADAR_SITE__`）；接入公众号 / 小红书 / X 时只需取消对应 `channels` 注释并填真实名称与链接，无需改其他文件。
- `signal.json.narrative = { bearish, bullish, conclusion, valuationRule, counts }` 为固定三段式；`investorAdvice[]` 含 `short`（首页两行）/ `body`（弹窗全文）/ `points`（要点列表）。
- 样式无构建步骤：改类名后运行 `python tools/check_tailwind.py`，缺失工具类补到 `custom.css`。
- 导出 PNG 继续使用本地 `modern-screenshot`（`domToPng(el, { scale: 2 })`）；导出卡片结构在 `index.html #export-card-canvas`，结论块由 `renderExportPreview()` 填充。
- 自检脚本：本地起 8765 端口与 `--remote-debugging-port=9333` 的 Chrome 后运行 `node tools/cdp_check.mjs`，在 `.preview/` 输出截图并打印交互检查 JSON（覆盖档位卡、支柱、触发条件、历史统计、证据弹窗、导出、13F、AI、方法论、移动端）。

## 9. 路线图

- **V1.0（已完成）**：宏观与估值 12 指标红绿灯看板 + 底稿 + 导出
- **V2.0（已完成）**：13F 机构异动榜（17 家机构，SEC EDGAR）
- **V3.0（已完成）**：AI 产业链图谱
- **V4.0（已完成）**：决策雷达 —— 五档结论 + 战术分 + 四支柱 + 防抖/熔断 + 四象限 + 证据层 + 1990 年以来回测 + 方法论页 + RSS 周报
- **V4.1（已完成）**：三段式结论文案（利空/利多/结论）+ 估值规则明示；真实账号水印；关注区 + 关于作者页 + 每周短文；回测卖点改为“用一点收益换大幅降低回撤”；顶部状态条更易读、13F 提示改琥珀色、三栏建议压缩到两行（详情弹窗）
- **后续可选**：邮件 / 机器人推送、回测加入股息与交易成本、四象限风格统计的 1990 年以来实证标定、云厂商 CapEx 数值接入

## 10. 免责声明

本站仅聚合公开官方统计数据、历史分位与规则化模型信号，不构成任何投资建议。FRED、Shiller、Yahoo Finance 等数据版权归原发布方所有。
