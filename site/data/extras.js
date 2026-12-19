/* V2.0 / V3.0 规划占位内容（当前为演示数据，正式版将由 ETL 从 SEC EDGAR / 静态配置生成） */
window.__MACRORADAR_EXTRAS__ = {
  institutions: {
    berkshire: {
      name: '伯克希尔·哈撒韦 (Berkshire Hathaway)',
      shortName: '伯克希尔 (Berkshire)',
      aum: '$286.4B',
      summary: '继续维持高现金防御姿态，减持部分高估值科技仓位，小幅试探消费与保险细分标的。',
      newBuys: [
        { ticker: 'DPZ', company: '达美乐比萨', type: '正股', change: '新建仓', weight: '0.24%' },
        { ticker: 'POOL', company: 'Pool Corp', type: '正股', change: '新建仓', weight: '0.11%' }
      ],
      exits: [
        { ticker: 'ULTA', company: 'Ulta Beauty', type: '正股', change: '-100%', weight: '0.00%' },
        { ticker: 'FND', company: 'Floor & Decor', type: '正股', change: '-100%', weight: '0.00%' }
      ],
      topMoves: [
        { ticker: 'HEI.A', company: '海科航空', type: '正股', change: '+12.4%', weight: '0.45%' },
        { ticker: 'SIRI', company: 'Sirius XM', type: '正股', change: '+8.2%', weight: '1.10%' },
        { ticker: 'BAC', company: '美国银行', type: '正股', change: '-18.5%', weight: '10.8%' },
        { ticker: 'AAPL', company: '苹果', type: '正股', change: '-15.0%', weight: '24.2%' },
        { ticker: 'CHTR', company: '特许通讯', type: '正股', change: '-22.1%', weight: '0.32%' }
      ]
    },
    duan: {
      name: '段永平 (H&H International)',
      shortName: '段永平 (H&H)',
      aum: '$17.8B',
      summary: '核心重仓高度集中于苹果与伯克希尔，利用期权工具辅助建仓与增强收益，整体换手率极低。',
      newBuys: [
        { ticker: 'MSFT', company: '微软', type: '正股', change: '新建仓', weight: '0.65%' }
      ],
      exits: [
        { ticker: 'PDD', company: '拼多多', type: 'Call期权', change: '-100%', weight: '0.00%' }
      ],
      topMoves: [
        { ticker: 'OXY', company: '西方石油', type: '正股', change: '+14.2%', weight: '3.15%' },
        { ticker: 'GOOG', company: 'Alphabet', type: '正股', change: '+5.8%', weight: '9.40%' },
        { ticker: 'BABA', company: '阿里巴巴', type: 'Put期权', change: '+10.0%', weight: '2.10%' },
        { ticker: 'AAPL', company: '苹果', type: '正股', change: '-3.5%', weight: '72.4%' },
        { ticker: 'BRK.B', company: '伯克希尔 B', type: '正股', change: '-1.2%', weight: '11.8%' }
      ]
    },
    bridgewater: {
      name: '桥水基金 (Bridgewater Associates)',
      shortName: '桥水 (Bridgewater)',
      aum: '$21.2B',
      summary: '保持全天候分散配置，增配标普与新兴市场宽基 ETF，战术性调整 AI 芯片与软件敞口。',
      newBuys: [
        { ticker: 'TSM', company: '台积电 ADR', type: '正股', change: '新建仓', weight: '1.15%' },
        { ticker: 'AVGO', company: '博通', type: 'Call期权', change: '新建仓', weight: '0.72%' }
      ],
      exits: [
        { ticker: 'INTC', company: '英特尔', type: '正股', change: '-100%', weight: '0.00%' }
      ],
      topMoves: [
        { ticker: 'IVV', company: '标普500 ETF', type: '正股', change: '+16.8%', weight: '6.40%' },
        { ticker: 'IEMG', company: '新兴市场 ETF', type: '正股', change: '+11.5%', weight: '5.10%' },
        { ticker: 'NVDA', company: '英伟达', type: '正股', change: '-19.4%', weight: '2.85%' },
        { ticker: 'META', company: 'Meta Platforms', type: '正股', change: '-12.2%', weight: '1.90%' },
        { ticker: 'SPY', company: '标普500 ETF', type: 'Put期权', change: '+25.0%', weight: '0.85%' }
      ]
    },
    greenwoods: {
      name: '景林资产 (Greenwoods Asset)',
      shortName: '景林资产 (Greenwoods)',
      aum: '$3.6B',
      summary: '重仓聚焦中概互联网龙头与北美 AI 基础设施，逢高兑现部分算力弹性标的，加码消费与平台经济。',
      newBuys: [
        { ticker: 'BEKE', company: '贝壳', type: '正股', change: '新建仓', weight: '2.40%' }
      ],
      exits: [
        { ticker: 'SMCI', company: '超微电脑', type: '正股', change: '-100%', weight: '0.00%' }
      ],
      topMoves: [
        { ticker: 'META', company: 'Meta Platforms', type: '正股', change: '+18.2%', weight: '16.5%' },
        { ticker: 'PDD', company: '拼多多', type: '正股', change: '+9.6%', weight: '14.2%' },
        { ticker: 'NTES', company: '网易', type: '正股', change: '+15.4%', weight: '6.80%' },
        { ticker: 'NVDA', company: '英伟达', type: '正股', change: '-24.0%', weight: '4.10%' },
        { ticker: 'MSFT', company: '微软', type: '正股', change: '-8.5%', weight: '7.30%' }
      ]
    }
  },

  aiChain: [
    {
      id: 'chip',
      step: '01',
      name: '上游设备与芯片',
      tag: '极高定价权',
      bottleneck: 'EUV 光刻机产能与先进制程（3nm/2nm）代工良率高度垄断，GPU 与定制 ASIC 架构迭代决定算力成本下限。',
      metrics: ['台积电月度营收同比 & 先进制程占比', '英伟达 Data Center 季度毛利率与新架构交付节奏'],
      tickers: ['NVDA (英伟达)', 'TSM (台积电)', 'ASML (阿斯麦)', 'AVGO (博通)']
    },
    {
      id: 'hbm',
      step: '02',
      name: 'HBM 与先进封装',
      tag: '核心紧缺环节',
      bottleneck: 'CoWoS 先进封装产能与 HBM3E/HBM4 高带宽内存良率，是当前限制 AI 芯片出货量的最大物理瓶颈。',
      metrics: ['台积电 CoWoS 年底月产能指引（万片/月）', 'SK 海力士 / 美光 HBM 合约价与产能售罄周期'],
      tickers: ['MU (美光科技)', 'SK Hynix', 'AMAT (应用材料)', 'KLAC (科磊)']
    },
    {
      id: 'optics',
      step: '03',
      name: '光模块与液冷',
      tag: '随集群规模爆发',
      bottleneck: '万卡/十万卡集群对高速互联（800G/1.6T 光模块）及单机柜高功耗散热（液冷渗透率）提出刚性升级要求。',
      metrics: ['800G / 1.6T 光模块行业出货指引', '单机柜功率密度突破 100kW 后的液冷订单增速'],
      tickers: ['VRT (Vertiv)', 'ANET (Arista)', 'COHR (Coherent)', 'CRDO (Credo)']
    },
    {
      id: 'power',
      step: '04',
      name: '电力与核电',
      tag: '长期硬约束',
      bottleneck: '北美电网老旧与并网审批周期长达 3-5 年，稳定零碳基荷电力（核电/燃气轮机）成为数据中心落地前置条件。',
      metrics: ['北美大型数据中心 PPA 购电协议签单价', '公用事业与核电运营商资本开支及装机指引'],
      tickers: ['CEG (Constellation)', 'VST (Vistra)', 'GEV (GE Vernova)', 'ETN (伊顿)']
    },
    {
      id: 'capex',
      step: '05',
      name: '云厂商 CapEx',
      tag: '全链条钱袋子',
      bottleneck: '四大云巨头（微软/谷歌/亚马逊/Meta）的季度资本开支增速，直接决定上游所有硬件环节的景气度拐点。',
      metrics: ['四大云厂商合计季度 CapEx 同比增速', '云业务（Azure/AWS/GCP）中 AI 贡献的营收增速'],
      tickers: ['MSFT (微软)', 'AMZN (亚马逊)', 'GOOGL (谷歌)', 'META']
    },
    {
      id: 'app',
      step: '06',
      name: '大模型与应用',
      tag: '商业化验证期',
      bottleneck: '模型推理成本快速下降后，核心考验在于能否跑出高留存的 Agent 工作流与企业级付费 ROI，形成商业闭环。',
      metrics: ['头部 SaaS / AI 应用的 ARR 增速与净留存率 (NDR)', 'API 推理 Token 价格跌幅 vs 调用量弹性'],
      tickers: ['PLTR (Palantir)', 'APP (AppLovin)', 'CRM (Salesforce)', 'NOW (ServiceNow)']
    }
  ]
};
