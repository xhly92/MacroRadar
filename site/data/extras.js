/* V3.0 AI 产业链图谱：结构化静态研究数据（非实时行情；按季度/事件维护） */
window.__MACRORADAR_EXTRAS__ = {
  aiMeta: {
    badge: "V3.0 · 人工维护 · 最后更新于 2026-12",
    updatedLabel: "最后更新于 2026-12",
    title: "AI 算力与应用产业链 · 瓶颈与定价权图谱",
    subtitle: "按「算力供给 → 互联散热 → 电力约束 → 云厂钱袋子 → 商业变现」六环拆解，每环只保留最值得盯的 2-3 个追踪指标与代表观察标的。",
    note: "本页为结构化研究框架（非实时行情），代表标的仅用于产业链跟踪，不构成投资建议。"
  },
  aiChain: [
    {
      id: "chip",
      step: "01",
      name: "上游设备与芯片",
      tag: "极高定价权",
      thesis: "算力扩张的物理起点，先进制程与光刻设备垄断构成最硬护城河，也是整条链定价权的源头。",
      bottleneck: "EUV 光刻机产能与先进制程（3nm/2nm）代工良率高度垄断，GPU 与定制 ASIC 架构迭代决定算力成本下限。",
      metrics: [
        {
          name: "台积电月度营收同比",
          detail: "每月 10 日左右披露；重点看 3nm/5nm 等先进制程占比与 HPC 收入结构。",
          frequency: "月度",
          source: "台积电 IR"
        },
        {
          name: "英伟达数据中心营收与毛利率",
          detail: "观察新架构（Blackwell 及后续）交付节奏、云厂商订单集中度与供应瓶颈变化。",
          frequency: "季度",
          source: "NVIDIA IR"
        },
        {
          name: "ASML 光刻机订单与出货指引",
          detail: "EUV / High-NA EUV 订单与出货是晶圆厂资本开支的先行指标。",
          frequency: "季度",
          source: "ASML IR"
        }
      ],
      tickers: [
        { symbol: "NVDA", name: "英伟达", role: "AI GPU 与 CUDA 生态绝对龙头" },
        { symbol: "TSM", name: "台积电", role: "先进制程代工龙头，CoWoS 封装关键卡点" },
        { symbol: "ASML", name: "阿斯麦", role: "EUV 光刻机独家供应商" },
        { symbol: "AVGO", name: "博通", role: "定制 ASIC 与高速网络交换芯片" }
      ],
      watch: [
        "云厂商 CapEx 上修能否持续转化为 GPU / 定制 ASIC 订单",
        "先进封装与 HBM 供给放量是否缓解芯片端交付瓶颈"
      ]
    },
    {
      id: "hbm",
      step: "02",
      name: "HBM 与先进封装",
      tag: "核心紧缺环节",
      thesis: "HBM 与先进封装是当前算力供给最短缺的物理环节，产能与良率直接决定 AI 芯片出货上限。",
      bottleneck: "CoWoS 先进封装产能与 HBM3E/HBM4 高带宽内存良率，是当前限制 AI 芯片出货量的最大物理瓶颈。",
      metrics: [
        {
          name: "台积电 CoWoS 年底月产能指引",
          detail: "追踪月产能（万片/月）扩张节奏，以及 CoWoS-L / SoIC 等新方案占比。",
          frequency: "季度 · 法说会",
          source: "台积电法说会"
        },
        {
          name: "HBM 合约价与产能售罄周期",
          detail: "SK 海力士 / 美光 / 三星的 HBM 出货量、合约价与下一年度产能预定情况。",
          frequency: "季度",
          source: "各公司财报"
        },
        {
          name: "DRAM 现货价与资本开支",
          detail: "HBM 挤占传统 DRAM 产能，现货价与资本开支反映供需紧张程度。",
          frequency: "月度 / 季度",
          source: "TrendForce / 公司财报"
        }
      ],
      tickers: [
        { symbol: "MU", name: "美光科技", role: "HBM 与 DRAM 一体化玩家，盈利弹性大" },
        { symbol: "SK海力士", name: "SK hynix", role: "HBM 市占领先（KRX: 000660）" },
        { symbol: "AMAT", name: "应用材料", role: "先进封装与沉积/刻蚀设备" },
        { symbol: "KLAC", name: "科磊", role: "缺陷检测与良率控制设备" }
      ],
      watch: [
        "HBM4 世代认证进度与三星追赶节奏",
        "CoWoS 产能翻倍后，设备与材料端订单的再分配"
      ]
    },
    {
      id: "optics",
      step: "03",
      name: "光模块与液冷",
      tag: "随集群规模爆发",
      thesis: "万卡集群把瓶颈从「算」转向「连」与「冷」，高速光互联和液冷从可选变成刚需。",
      bottleneck: "万卡/十万卡集群对 800G/1.6T 光模块与单机柜高功率液冷提出刚性升级要求，光芯片与液冷交付能力是扩产瓶颈。",
      metrics: [
        {
          name: "800G / 1.6T 光模块出货指引",
          detail: "海外光模块龙头季度出货量、1.6T 放量节奏与硅光方案渗透率。",
          frequency: "季度",
          source: "公司财报 / 法说会"
        },
        {
          name: "单机柜功率密度与液冷渗透率",
          detail: "新一代机柜方案功率密度、液冷 CDU / 冷板订单与渗透率变化。",
          frequency: "季度",
          source: "产业链调研 / 公司披露"
        },
        {
          name: "北美云厂商网络投资占比",
          detail: "云厂商资本开支中网络与数据中心基建占比，反映光模块与液冷需求斜率。",
          frequency: "季度",
          source: "10-Q / 10-K"
        }
      ],
      tickers: [
        { symbol: "VRT", name: "Vertiv", role: "数据中心电源与液冷基础设施" },
        { symbol: "ANET", name: "Arista", role: "云数据中心高速交换机" },
        { symbol: "COHR", name: "Coherent", role: "光模块与光器件垂直整合" },
        { symbol: "CRDO", name: "Credo", role: "高速互联 SerDes / AEC 有源电缆" }
      ],
      watch: [
        "1.6T 光模块认证与放量是否带动光芯片紧缺",
        "液冷渗透率提升对电源与散热厂商订单的拉动"
      ]
    },
    {
      id: "power",
      step: "04",
      name: "电力与核电",
      tag: "长期硬约束",
      thesis: "电力是 AI 基建的长期硬约束：并网排队与基荷电源稀缺，使电力资产重估具备持续性。",
      bottleneck: "北美电网老旧与并网审批周期长达 3-5 年，稳定零碳基荷电力（核电 / 燃气轮机）成为数据中心落地前置条件。",
      metrics: [
        {
          name: "数据中心 PPA 购电协议与电价",
          detail: "大型数据中心长期购电协议签单价与期限，反映电力稀缺定价。",
          frequency: "不定期",
          source: "公用事业公告 / 监管文件"
        },
        {
          name: "核电与燃机装机及延寿指引",
          detail: "核电运营商延寿 / 重启、燃气轮机订单积压与交付周期。",
          frequency: "季度",
          source: "公司财报"
        },
        {
          name: "变压器与电网设备交付周期",
          detail: "大型变压器、开关设备交期与在手订单，是电网投资景气度的高频代理。",
          frequency: "季度",
          source: "设备商财报"
        }
      ],
      tickers: [
        { symbol: "CEG", name: "Constellation Energy", role: "美国最大核电运营商，AI 电力核心受益" },
        { symbol: "VST", name: "Vistra", role: "德州电力与灵活基荷资产" },
        { symbol: "GEV", name: "GE Vernova", role: "燃气轮机与电网设备订单积压" },
        { symbol: "ETN", name: "伊顿电气", role: "电气化与数据中心配电设备" }
      ],
      watch: [
        "SMR 小型堆与核电延寿项目的审批与商业化进度",
        "数据中心电价上涨对云厂商长期运营成本的影响"
      ]
    },
    {
      id: "capex",
      step: "05",
      name: "云厂商 CapEx",
      tag: "全链条钱袋子",
      thesis: "云厂商 CapEx 是全链条的「钱袋子」，四大厂合计资本开支增速决定上游景气度的方向与斜率。",
      bottleneck: "AI 基础设施投资回报率（ROI）能否匹配折旧压力；CapEx 节奏、融资方式与折旧年限是影响利润率与产业链订单的关键变量。",
      metrics: [
        {
          name: "四大云厂合计季度 CapEx 同比增速",
          detail: "Microsoft / Amazon / Alphabet / Meta 季度资本开支合计及同比、环比与下一财年指引。",
          frequency: "季度",
          source: "10-Q / 10-K 与业绩会"
        },
        {
          name: "云业务收入增速与 AI 贡献",
          detail: "Azure、AWS、Google Cloud 营收增速、AI 服务贡献与积压订单（RPO）。",
          frequency: "季度",
          source: "公司财报"
        },
        {
          name: "CapEx / 经营现金流与折旧占比",
          detail: "资本开支强度与折旧增速，观察利润端承压与融资需求变化。",
          frequency: "季度",
          source: "10-Q / 10-K"
        }
      ],
      tickers: [
        { symbol: "MSFT", name: "微软", role: "Azure + Copilot 企业级 AI 入口" },
        { symbol: "AMZN", name: "亚马逊", role: "AWS 云与自研 Trainium 芯片" },
        { symbol: "GOOGL", name: "Alphabet", role: "Gemini + Google Cloud + TPU" },
        { symbol: "META", name: "Meta Platforms", role: "广告现金流支撑的大规模 AI 基建投入" }
      ],
      watch: [
        "四大云厂下一财年 CapEx 指引是否继续上修",
        "AI 收入与推理需求能否追上折旧和资本开支增速"
      ]
    },
    {
      id: "app",
      step: "06",
      name: "大模型与应用",
      tag: "商业化验证期",
      thesis: "产业链的最终裁判：AI 应用能否跑出可规模化的付费与留存，决定前四环景气的可持续性。",
      bottleneck: "模型推理成本快速下降后，核心考验在于能否形成高留存 Agent 工作流与企业级付费 ROI，跑出商业闭环。",
      metrics: [
        {
          name: "头部 AI 应用 ARR 增速与净留存率（NDR）",
          detail: "AI 原生应用与传统 SaaS 的 ARR 增速、NDR、毛利率与获客成本。",
          frequency: "季度",
          source: "公司财报 / 第三方调研"
        },
        {
          name: "推理 Token 单价与调用量弹性",
          detail: "API 推理价格降幅与调用量增长，判断「价跌量增」能否带来收入扩张。",
          frequency: "持续",
          source: "各家 API 定价页"
        },
        {
          name: "企业 AI 渗透率与预算变化",
          detail: "CIO 调研中的 AI 预算占比与项目从试点到生产的转化率。",
          frequency: "季度 / 半年",
          source: "行业调研"
        }
      ],
      tickers: [
        { symbol: "PLTR", name: "Palantir", role: "企业级 AI 决策平台 AIP" },
        { symbol: "APP", name: "AppLovin", role: "AI 驱动的广告变现平台" },
        { symbol: "CRM", name: "Salesforce", role: "Agentforce 企业级 Agent 应用" },
        { symbol: "NOW", name: "ServiceNow", role: "企业工作流 AI 智能体" }
      ],
      watch: [
        "AI 应用 ARR 与 NDR 能否证明可持续的付费意愿",
        "推理成本下降对 SaaS 毛利率与竞争格局的影响"
      ]
    }
  ]
};
