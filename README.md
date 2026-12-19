# 宏观雷达 MacroRadar · 美股一手数据聚合看板

把散落在 FRED、Robert Shiller 等官方源的美股宏观与估值硬核指标浓缩到一屏：**当前值 + 边际变化 + 近 20 年历史分位红绿灯 + 规则化人话解读 + 官方来源直达**，并支持一键复制核实底稿、导出 16:9 / 3:4 高清分享卡片。

- 站点入口：`site/index.html`（纯静态，无构建步骤、无服务器）
- 数据模式：未配置数据更新前默认展示**演示原型数据**；GitHub Actions 成功跑批后自动切换为**实时官方数据**，顶部提示条与徽章会同步变化

## 1. 页面与功能

| 模块 | 内容 |
| --- | --- |
| 顶部总览 | 数据核验状态 + 更新时间 + 3 个红绿灯标签（利率 / 信用 / 估值）；模块筛选药丸按钮 |
| 四大指标区（12 张卡） | 一、通胀与就业（核心 PCE、CPI、失业率）；二、利率与流动性（联邦基金上限、10Y、10Y-2Y、联储总资产）；三、信用与恐慌（HY OAS、VIX）；四、美股估值（CAPE、静态 PE、ERP） |
| 指标详情弹窗 | 放大走势、区间、近 12 个月标签、判读逻辑、来源链接、可一键复制的 AI 发帖核实底稿 |
| 导出宏观卡片 | 16:9 / 3:4 画布切换、自定义水印、浏览器端导出 2x 高清 PNG、复制 `daily_brief.txt` |
| 13F 机构异动（V2.0） | SEC EDGAR 实时抓取 17 家重点机构最近两期 13F-HR：总市值、环比、新建仓 / 清仓、大幅加减仓 Top 5、前五大重仓、SEC 原始申报链接 |
| AI 产业链图谱（V3.0） | 6 大环节结构化研究框架：卡脖子瓶颈、2-3 个追踪指标（含频率与来源）、代表标的与关键验证信号 |
| 深浅双主题 | 跟随开关并记忆到 `localStorage` |

## 2. 目录结构

```text
MacroRadar/
├─ site/                        # 部署目录（Cloudflare Pages / Vercel / GitHub Pages 输出目录）
│  ├─ index.html
│  ├─ assets/
│  │  ├─ tailwind.css           # 从参考原型抽取的预编译样式
│  │  ├─ custom.css             # 自定义滚动条、缺失工具类补齐等
│  │  ├─ app.js                 # 数据加载、渲染、弹窗、导出全部逻辑
│  │  └─ vendor/modern-screenshot.umd.js   # 本地化导出库，离线可用
│  └─ data/
│     ├─ macro.json             # 宏观看板数据（live 或 demo）
│     ├─ daily_brief.txt        # 每日核实底稿（供复制喂给 AI）
│     ├─ 13f.json               # V2.0：17 家机构 13F 对比结果（SEC EDGAR 自动生成）
│     ├─ extras.js              # V3.0：AI 产业链结构化静态数据（aiMeta + aiChain）
│     └─ demo-bootstrap.js      # 演示兜底数据（file:// 直接打开时生效）
├─ etl/
│  ├─ fetch_macro.py            # 宏观：FRED + Shiller 抓取 + 分位 + 规则解读
│  ├─ fetch_13f.py              # V2.0：SEC EDGAR 13F 抓取、聚合与季度对比
│  ├─ data/cusip_ticker_map.json # CUSIP→美股代码映射缓存（OpenFIGI + 人工兜底）
│  ├─ sample_macro.json         # 演示数据源（12 指标快照）
│  └─ requirements.txt
├─ .github/workflows/update-data.yml   # 每天北京时间 08:00 / 22:00 抓数 + 提交 + 部署 GitHub Pages
├─ tools/
│  ├─ check_tailwind.py         # 检查动态类名是否都被样式覆盖
│  └─ cdp_check.mjs             # Chrome 调试协议自检（主题/弹窗/导出/移动端）
└─ reference/                   # 参考原型存档（仅本地，不提交）
```

## 3. 本地预览

```powershell
# 关键：--directory 必须指向项目里的 site 目录。
# 请用绝对路径（不要在 C:\Users\xxx 下用相对路径 --directory site，那样会 404）
python -m http.server 8765 --directory D:\Project\MacroRadar\site
# 然后打开 http://127.0.0.1:8765/ 或 http://127.0.0.1:8765/index.html
```

> 也可以直接双击项目根目录的 `preview.bat`，它会自动用绝对路径起服务并打开浏览器。

常见问题：**访问出现 404 / File not found** —— 检查 PowerShell 当前目录是不是项目根目录，或改用上面的绝对路径；启动日志里应能看到对 `/` 的请求返回 200。

> 直接双击 `site/index.html` 也能查看演示数据（`demo-bootstrap.js` 兜底），但此时 `data/macro.json` 的 fetch 会被浏览器拦截，始终显示演示快照；正式查看/部署请走 HTTP 服务。

## 4. 接入真实数据（FRED）

1. 在 <https://fredaccount.stlouisfed.org/apikeys> 免费申请 FRED API Key（约 1 分钟）。
2. 在 GitHub 仓库 `Settings → Secrets and variables → Actions` 新建 `FRED_API_KEY`。
3. `Actions → Update MacroRadar data → Run workflow` 手动触发一次；成功后 `site/data/macro.json` 的 `meta.mode` 变为 `live`，站点提示条变为「官方一手数据已核验」。
4. 之后每天北京时间 08:00 / 22:00 自动跑批并提交更新。

本地验证（二选一）：

```powershell
# 方式 A：写进项目根目录的 .env（已被 .gitignore 忽略，推荐）
# 文件内容：FRED_API_KEY=你的32位key

# 方式 B：当前终端临时环境变量
$env:FRED_API_KEY="你的key"
python etl/fetch_macro.py
```

> 若本机网络访问 `fredgraph.csv` 被 Akamai 限流（403/超时），配置 `FRED_API_KEY` 后会改走 `api.stlouisfed.org` 官方接口，稳定得多，也是推荐做法。

未配置 Key 时 ETL 会尝试 FRED 的公开 CSV 端点（`fredgraph.csv`，无需 Key）；配置 Key 后走官方 `api.stlouisfed.org`，更稳定。Shiller 数据来自 `shillerdata.com` 的 `ie_data.xls`（文件内含数据截至月，当前为 2026-12）。

### 指标与数据源

| 指标 | 来源 / 代码 | 变换 | 状态规则 |
| --- | --- | --- | --- |
| 核心 PCE 同比 | FRED `PCEPILFE` | 近 12 个月同比 | 绝对值 `<2.2 / <2.8 / <3.2 / ≥3.2` |
| CPI 同比 | FRED `CPIAUCSL` | 近 12 个月同比 | 绝对值 `<2.5 / <3.0 / <3.5 / ≥3.5` |
| 失业率 | FRED `UNRATE` | 原值 | 绝对值 `<4.2 / <4.6 / <5.2 / ≥5.2` |
| 联邦基金利率上限 | FRED `DFEDTARU` | 原值 | 近 20 年分位（越高越紧）`<35 / <55 / <75 / ≥75` |
| 10Y 美债收益率 | FRED `DGS10` | 原值 | 近 20 年分位（越高越紧） |
| 10Y-2Y 利差 | FRED `T10Y2Y` | 原值 | `<0 红 / <0.2 橙 / <0.6 黄 / 其余绿` |
| 美联储总资产 | FRED `WALCL` | 百万→万亿美元 | 近 20 年分位（越低越紧） |
| 高收益债信用利差 | FRED `BAMLH0A0HYM2` | 原值 | 绝对值 `<3.5 / <4.2 / <5.0 / ≥5.0`（官方序列仅约 3 年，分位仅作参考） |
| VIX | FRED `VIXCLS` | 原值 | 绝对值 `<19 / <24 / <32 / ≥32` |
| 标普500 CAPE | Shiller `ie_data.xls` | 原值 | 绝对值 `<22 / <28 / <34 / ≥34` |
| 标普500 静态 PE | Shiller `P / E` | 原值 | 绝对值 `<19 / <23 / <28 / ≥28` |
| 股债性价比 ERP | Shiller `E/P` − FRED `DGS10`（同月对齐，10Y 取该月最新交易日） | 原值 | `<0 红 / <0.5 橙 / <1.5 黄 / 其余绿` |

> 所有指标的「历史分位」= 最新值在近 20 年（按各自频率）观测中的百分位；若官方序列本身覆盖不足 20 年，则按实际覆盖年限计算并标注为「近 N 年」（如当前 HY OAS 仅 3 年、联邦基金利率上限约 18 年）。迷你图与弹窗图统一取近 12 个月末值。Shiller 文件近月盈利未披露时会沿用最近一期盈利（`ffill`），因此静态 PE 在最新月份略滞后于价格。ERP 使用 Shiller `E/P` 减去 **FRED DGS10**（而非 Shiller 自带的月均 GS10），与页面「静态 PE」「10Y 美债收益率」两张卡片同源对齐：例如 2026-12 页面 PE 25.1x（盈利收益率约 3.99%）与 DGS10 4.99% 对应 ERP ≈ -1.00%。
>
> 解读文案会随最新一期边际变化方向动态取词（如 VIX「升至 / 回落至 / 持平于」、HY OAS「小幅走阔至 / 小幅收窄至」、联邦基金利率「重启加息 / 渐进降息 / 按兵不动」），避免出现方向性措辞与变化值相反的情况。

### 熔断与防脏数据

- 任一指标抓取失败：沿用**上一次 live 快照**中该指标的数据，并在 `meta.failed` 里记录；其余成功指标正常更新。
- 上一次是 demo 快照时不允许混入 live（避免演示数据被误标为实时）。
- 全部/关键指标缺失：不写文件、以非零退出码结束，工作流变红提醒；旧 `macro.json` 原样保留。
- 写入前先写 `.tmp` 再原子替换；每个指标带 `asOf`（统计期）与来源 URL，避免口径混淆。

### 13F 机构异动（V2.0）数据口径

- 脚本 `etl/fetch_13f.py`，数据源为 SEC EDGAR：`data.sec.gov/submissions/CIK*.json`、申报目录 `index.json`、infotable XML（自动识别带命名空间前缀的 `ns1:infoTable` 与随机文件名，排除 `primary_doc.xml`）。
- 机构池 17 家（`INSTITUTIONS`）：伯克希尔、段永平 H&H、桥水、喜马拉雅资本（李录）、高瓴 HHLR、Baupost、Duquesne、Third Point、Viking、Lone Pine、老虎环球、Coatue、文艺复兴、Two Sigma、Citadel、Elliott、索罗斯。
- 期间与修正案：自动取最近两个报告期的 `13F-HR`；同一报告期有 `13F-HR/A` 修正案时取最新申报。
- 聚合口径：同一证券按 `(CUSIP, putCall, SH/PRN)` 合并（同一发行人多条 manager 行会合计）；`value` 自动识别千美元 / 美元两种填报口径（按 `value/shares` 的典型股价量级判断，Baupost、Duquesne 等旧式千美元申报自动 ×1000）。
- 输出字段：AUM 与环比、持仓项数、新建仓（按市值 Top 5，另保留权重 ≥2% 的超大新仓）、清仓（按上季市值 Top 5）、大幅加减仓 Top 5（优先上季或本期权重 ≥0.10% 的持仓、按股数变动百分比排序）、前五大重仓、规则化摘要与 SEC 原始申报链接。
- 股票代码映射：13F 原始表只有 CUSIP，脚本把展示列表（新建仓 / 清仓 / Top 5 调仓 / 前五大重仓）涉及的 CUSIP 通过 OpenFIGI `v3/mapping` 批量映射为美股 ticker（无 Key 时 10 条/请求、限速 25 请求/分钟，结果持久化到 `etl/data/cusip_ticker_map.json` 并随仓库提交，后续仅查询新增 CUSIP）。OpenFIGI 免费接口不覆盖的非美国注册地 CUSIP 由 `MANUAL_TICKERS` 人工兜底（如 CRDO/SN/SPOT/STX 等）；债券 / 可转债与未上市公司（如 Bending Spoons）不强行映射，界面回退显示公司名 + CUSIP。
- 熔断与控频：单家机构失败时沿用 `13f.json` 中上次记录并标 `stale`；可用机构少于 12 家或首次全部失败则不覆盖旧文件、非零退出。请求间隔默认 0.25s（SEC 上限 10 次/秒），User-Agent 通过 `SEC_USER_AGENT` 配置（默认内置可联系邮箱）。
- 本地缓存：`etl/.cache/sec/`（submissions 缓存 6 小时，申报索引 / 聚合持仓永久，CI 每次全新环境）。

## 5. 部署与每日自动更新（GitHub Pages，零服务器成本）

仓库自带 `.github/workflows/update-data.yml`，一次运行完成「抓数 → 校验 → 提交数据 → 部署 `site/` 到 GitHub Pages」：

- **定时**：每天北京时间 08:00 / 22:00 自动运行；
- **推送即部署**：改动 `etl/**`、`site/index.html`、`site/assets/**`、工作流或 README 并推送到 `main` 时运行；
- **手动**：仓库 Actions 页 → Update MacroRadar data and deploy Pages → Run workflow。

首次使用：

1. 在 GitHub 新建**公开**仓库（本项目命名为 `MacroRadar`），把项目推送到 `main`（不要提交 `.env`）。
2. 工作流会尝试自动启用 Pages（`actions/configure-pages` 的 `enablement: true`）。若自动启用失败，到 **Settings → Pages → Build and deployment → Source** 选 **GitHub Actions**，再手动 Run workflow 一次。
3. 访问 `https://<你的GitHub用户名>.github.io/MacroRadar/`。站点全部用相对路径，项目页子路径无需改配置。

**可选但推荐**：`Settings → Secrets and variables → Actions → New repository secret`，Name 填 `FRED_API_KEY`，Value 填你的 Key。有 Secret 时 ETL 走 FRED 官方 API（快且稳）；未配置时退回 FRED 公开 CSV 端点（已有 8 秒控频、退避与失败沿用旧值；连续 2 个指标失败会快速中止并保留线上旧数据）。

### Cloudflare Pages / Vercel（可选替代）
- Cloudflare Pages：Build command 留空；Build output directory 填 `site`。
- Vercel：Framework Preset 选 `Other` → Root Directory 选 `site` → Build Command 留空 → Output Directory 填 `.`。
- 使用它们时可忽略或删除工作流里的 `deploy-pages` job。

## 6. 前端约定与二次开发

- `macro.json` 的每个指标结构见 `site/data/macro.json`；新增指标只需在 `etl/fetch_macro.py` 的 `INDICATORS` 增加配置（源、格式、规则、文案模板），前端会自动渲染卡片、筛选、弹窗与导出网格。
- `meta.mode`：`live` / `demo`，决定顶部提示条、徽章、底稿措辞与导出卡片水印区标注。
- 样式没有构建步骤：`tailwind.css` 已包含页面所需类；改动类名后运行 `python tools/check_tailwind.py`，缺失的工具类补到 `custom.css`。
- 导出 PNG 用本地化的 `modern-screenshot`（`domToPng(el, { scale: 2 })`）；若浏览器不支持会回退为 toast 提示。
- 自检脚本：先本地起 8765 端口与带 `--remote-debugging-port=9333` 的 Chrome，再运行 `node tools/cdp_check.mjs`，会在 `.preview/` 输出 8 张截图并打印交互检查 JSON。

## 7. 路线图

- **V1.0（已完成）**：宏观与估值 12 指标红绿灯看板 + 底稿 + 导出
- **V2.0（已完成）**：13F 机构异动榜 —— SEC EDGAR 抓取 17 家机构最近两期 13F-HR，自动生成新建仓 / 清仓 / 大幅加减仓 Top 5 / 前五大重仓
- **V3.0（已完成）**：AI 产业链图谱 —— 6 大环节结构化内容（瓶颈、追踪指标、代表标的、关键验证信号），静态维护随站点发布
- **后续可选**：V3 接入云厂商 CapEx 季度数值（SEC XBRL）、13F 增加「中概/期权专题」、自定义域名

## 8. 免责声明

本站仅聚合公开官方统计数据与历史分位计算，不构成任何投资建议。FRED、Shiller 等数据版权归原发布方所有。
