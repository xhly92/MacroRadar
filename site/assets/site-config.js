/* MacroRadar 站点作者 / 关注入口 / 关于页配置 —— 改这里，全站联动（无需构建）
 *
 * 投稿渠道：channels 里每一项 { name, handle, url, desc }；只显示未注释的项。
 * 需要接入公众号 / 小红书 / X 时，把下面对应行取消注释并填上真实名称与链接即可。
 */
window.__MACRORADAR_SITE__ = {
  author: 'xhly92',
  brand: 'MacroRadar 决策雷达',
  siteUrl: 'https://xhly92.github.io/MacroRadar/',
  watermark: '@xhly92 · MacroRadar',
  tagline: '先给结论，再给证据；用公开规则帮普通美股散户做仓位纪律。',

  channels: [
    {
      name: 'GitHub',
      handle: '@xhly92',
      url: 'https://github.com/xhly92',
      desc: '源码、数据与更新记录',
      primary: true
    },
    {
      name: 'RSS 订阅',
      handle: '周报 + 变档提醒',
      url: 'feed.xml',
      desc: '每周五确认后推送',
      primary: true
    },
    {
      name: '邮箱',
      handle: 'xhly92@gmail.com',
      url: 'mailto:xhly92@gmail.com',
      desc: '合作 / 纠错 / 反馈',
      primary: true
    }
    // 待开通（填好后自动出现在“关注”区，无需改其他文件）：
    // { name: '公众号', handle: '你的公众号名称', url: 'https://mp.weixin.qq.com/...', desc: '每周决策周报', primary: true },
    // { name: '小红书', handle: '你的小红书号', url: 'https://www.xiaohongshu.com/user/profile/...', desc: '图文卡片与快评', primary: true },
    // { name: 'X', handle: '@yourhandle', url: 'https://x.com/yourhandle', desc: '英文 / 盘前快评', primary: false }
  ],

  about: {
    who: '我是 xhly92，一名前端程序员，长期持有美股宽基 ETF，业余维护 MacroRadar。',
    why: '宏观数据到处都是，但普通散户真正缺的是“看完之后，这周该做什么”。所以我把 FRED、Robert Shiller、Yahoo Finance 的公开指标压成一个档位、一个战术分，再用固定三段式说清楚：利空是什么、利多是什么、结论怎么做。',
    philosophy: [
      '先给结论，再给证据；所有规则公开，任何人都能复核。',
      '不预测点位、不给个股买卖指令；只做仓位与风格的纪律工具。',
      '估值单独一本账：只限制长期仓位上限，不参与短期择时。',
      '诚实面对局限：回测的核心价值是“用一点收益换大幅降低回撤”，不代表未来一定有效。',
      '数据只用公开来源，每日自动更新；出错时页面会显示数据状态。'
    ],
    disclaimer: '本站仅聚合公开官方统计数据、历史分位与规则化模型信号，不构成任何投资建议。'
  }
};
