/* MacroRadar 站点作者 / 关注入口 / 关于页配置 —— 改这里，全站联动（无需构建）
 *
 * 投稿渠道：channels 里每一项 { name, handle, url, desc, primary }；只显示未注释的项。
 * 需要接入公众号 / 小红书 / X 时，把下面对应行取消注释并填上真实名称与链接即可。
 */
window.__MACRORADAR_SITE__ = {
  author: 'xhly92',
  brand: 'MacroRadar 美股宏观与市场水位面板',
  siteUrl: 'https://xhly92.github.io/MacroRadar/',
  watermark: '@xhly92 · MacroRadar',
  tagline: '一手数据源分类聚合 · 历史分位标尺 · 决策留给你。',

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
      handle: '每日数据快照',
      url: 'feed.xml',
      desc: '数据更新快照',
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
    // { name: '公众号', handle: '你的公众号名称', url: 'https://mp.weixin.qq.com/...', desc: '每周数据周报', primary: true },
    // { name: '小红书', handle: '你的小红书号', url: 'https://www.xiaohongshu.com/user/profile/...', desc: '图文卡片与数据快评', primary: true },
    // { name: 'X', handle: '@yourhandle', url: 'https://x.com/yourhandle', desc: '英文 / 盘前数据', primary: false }
  ],

  about: {
    who: '我是 xhly92，一名前端程序员，长期持有美股宽基 ETF，业余维护 MacroRadar。',
    why: '宏观数据到处都是，但普通散户真正缺的不是更多观点，而是“这个数字放在历史上算高还是低”。所以我把 FRED、Robert Shiller、CNN Business 与 Yahoo Finance 的公开指标整理到同一屏，在每张卡片旁附上历史分位与区间标尺：像一份体检报告，不替任何人开药。',
    philosophy: [
      '只展示信息，不替用户下决策：不输出买卖建议、目标价、仓位建议或策略预测。',
      '每个读数自带历史标尺：分位、区间中位数与近 3 个月方向，全部口径公开。',
      '不做收益或回撤承诺：只展示带历史标尺的客观信息，不给策略预测或买卖指令。',
      '数据只用公开来源，每日自动更新；单一数据源失败时沿用上次快照并明确提示。',
      '承认边界：历史分位只描述当前位置，不代表概率或未来收益。'
    ],
    disclaimer: '本站仅聚合公开数据与历史分位计算，不构成任何买卖建议或投资预测，决策完全由您自主判断。'
  }
};
