/* MacroRadar 前端逻辑：数据加载、渲染、详情弹窗、底稿复制、图片导出 */
(function () {
  'use strict';

  // ==================== 0. 常量与工具 ====================
  var boot = window.__MACRORADAR_BOOTSTRAP__ || {};
  var extras = window.__MACRORADAR_EXTRAS__ || { aiMeta: {}, aiChain: [] };
  var siteCfg = window.__MACRORADAR_SITE__ || {};
  var DEFAULT_WATERMARK = siteCfg.watermark || '@xhly92 · MacroRadar';

  var STATUS = {
    green: {
      dot: 'bg-emerald-500',
      badge: 'bg-emerald-50 text-emerald-700 dark:bg-emerald-500/15 dark:text-emerald-300',
      stroke: '#10B981'
    },
    yellow: {
      dot: 'bg-amber-400',
      badge: 'bg-amber-50 text-amber-700 dark:bg-amber-500/15 dark:text-amber-300',
      stroke: '#F59E0B'
    },
    orange: {
      dot: 'bg-orange-500',
      badge: 'bg-orange-50 text-orange-700 dark:bg-orange-500/15 dark:text-orange-300',
      stroke: '#F97316'
    },
    red: {
      dot: 'bg-rose-500',
      badge: 'bg-rose-50 text-rose-700 dark:bg-rose-500/15 dark:text-rose-300',
      stroke: '#F43F5E'
    }
  };

  var OVERVIEW_COLOR = {
    green: {
      cls: 'bg-emerald-50/90 dark:bg-emerald-500/10 border border-emerald-200/80 dark:border-emerald-500/25 text-emerald-800 dark:text-emerald-300',
      dot: 'bg-emerald-500 shadow-[0_0_6px_rgba(16,185,129,0.6)]'
    },
    yellow: {
      cls: 'bg-amber-50/90 dark:bg-amber-500/10 border border-amber-200/80 dark:border-amber-500/25 text-amber-800 dark:text-amber-300',
      dot: 'bg-amber-500 shadow-[0_0_6px_rgba(245,158,11,0.6)]'
    },
    orange: {
      cls: 'ov-orange border',
      dot: 'ov-orange-dot'
    },
    red: {
      cls: 'bg-rose-50/90 dark:bg-rose-500/10 border border-rose-200/80 dark:border-rose-500/25 text-rose-800 dark:text-rose-300',
      dot: 'bg-rose-500 shadow-[0_0_6px_rgba(244,63,94,0.6)]'
    }
  };

  var EXPORT_OVERVIEW = {
    green: 'bg-emerald-500/15 border border-emerald-500/30 text-emerald-200',
    yellow: 'bg-amber-500/15 border border-amber-500/30 text-amber-200',
    orange: 'bg-amber-500/15 border border-amber-500/30 text-amber-200',
    red: 'bg-rose-500/15 border border-rose-500/30 text-rose-200'
  };

  var REGIME_HEX = {
    defense: '#e11d48',
    defensive: '#ea580c',
    neutral: '#d97706',
    bullish: '#059669',
    aggressive: '#047857'
  };
  var REGIME_TINT = {
    defense: 'rgba(225,29,72,0.08)',
    defensive: 'rgba(234,88,12,0.08)',
    neutral: 'rgba(217,119,6,0.09)',
    bullish: 'rgba(5,150,105,0.08)',
    aggressive: 'rgba(4,120,87,0.09)'
  };
  var PILLAR_LABELS = {
    trend: '趋势', cycle: '周期', risk: '流动性与信用', valuation: '估值'
  };
  var PILLAR_ICON = { trend: '📈', cycle: '🔁', risk: '🛡️', valuation: '⚖️' };

  var state = {
    macro: null,
    signal: null,
    backtest: null,
    inst13f: null,
    filter: 'all',
    evidencePillar: 'all',
    tab: 'macro',
    inst: null,
    aiNode: null,
    modalItem: null,
    briefText: '',
    socialPost: '',
    site: siteCfg,
    exportRatio: '16:9',
    watermark: DEFAULT_WATERMARK
  };

  function byId(id) { return document.getElementById(id); }

  function esc(value) {
    return String(value == null ? '' : value).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }

  function statusOf(s) { return STATUS[s] || STATUS.green; }

  function allItems() {
    var out = [];
    (state.macro && state.macro.sections || []).forEach(function (sec) {
      (sec.items || []).forEach(function (it) { out.push(it); });
    });
    return out;
  }

  function findItem(id) {
    var list = allItems();
    for (var i = 0; i < list.length; i++) if (list[i].id === id) return list[i];
    return null;
  }

  function fmtSeriesValue(v, unit) {
    var n = Number(v);
    if (!isFinite(n)) return '—';
    if (unit === '%') return (n > 0 && n !== 0 ? n.toFixed(2) : n.toFixed(2)) + '%';
    if (unit === 'x') return n.toFixed(1) + 'x';
    if (unit === '$T') return '$' + n.toFixed(2) + 'T';
    if (unit === 'pt') return n.toFixed(2);
    return n.toFixed(2);
  }

  function updateLabel() {
    return (state.macro && state.macro.meta && state.macro.meta.updatedLabel) || '—';
  }

  function isLive() {
    return !!(state.macro && state.macro.meta && state.macro.meta.mode === 'live');
  }

  // ==================== 1. 图形生成 ====================
  function generateSparklineSVG(data, strokeColor, width, height) {
    width = width || 120;
    height = height || 34;
    var vals = (data || []).filter(function (n) { return typeof n === 'number' && isFinite(n); });
    if (!vals.length) return '';
    if (vals.length === 1) vals = [vals[0], vals[0]];
    var min = Math.min.apply(null, vals);
    var max = Math.max.apply(null, vals);
    var range = (max - min) || 1;
    var pad = 3;
    var points = vals.map(function (val, idx) {
      var x = (idx / (vals.length - 1)) * (width - pad * 2) + pad;
      var y = height - pad - ((val - min) / range) * (height - pad * 2);
      return x.toFixed(1) + ',' + y.toFixed(1);
    });
    var last = points[points.length - 1].split(',');
    return '<svg viewBox="0 0 ' + width + ' ' + height + '" class="w-full h-9 overflow-visible">' +
      '<polyline fill="none" stroke="' + strokeColor + '" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" points="' + points.join(' ') + '"></polyline>' +
      '<circle cx="' + last[0] + '" cy="' + last[1] + '" r="2.8" fill="' + strokeColor + '"></circle>' +
      '</svg>';
  }

  function generateLargeChartSVG(data, strokeColor, labels, unit) {
    var vals = (data || []).filter(function (n) { return typeof n === 'number' && isFinite(n); });
    if (!vals.length) return '';
    if (vals.length === 1) vals = [vals[0], vals[0]];
    var width = 560;
    var height = 172;
    var padX = 16;
    var padTop = 22;
    var padBottom = 30;
    var min = Math.min.apply(null, vals);
    var max = Math.max.apply(null, vals);
    var range = (max - min) || 1;
    var points = vals.map(function (val, idx) {
      var x = (idx / (vals.length - 1)) * (width - padX * 2) + padX;
      var y = padTop + (1 - (val - min) / range) * (height - padTop - padBottom);
      return { x: x, y: y };
    });
    var polyStr = points.map(function (p) { return p.x.toFixed(1) + ',' + p.y.toFixed(1); }).join(' ');
    var baseY = height - padBottom;
    var areaStr = padX + ',' + baseY + ' ' + polyStr + ' ' + (width - padX) + ',' + baseY;
    var firstLabel = (labels && labels[0]) ? esc(labels[0]) : '';
    var lastLabel = (labels && labels[labels.length - 1]) ? esc(labels[labels.length - 1]) : '';
    var maxLabel = esc(fmtSeriesValue(max, unit));
    var minLabel = esc(fmtSeriesValue(min, unit));
    return '<svg viewBox="0 0 ' + width + ' ' + height + '" class="w-full h-full overflow-visible">' +
      '<defs><linearGradient id="chartGrad" x1="0" y1="0" x2="0" y2="1">' +
      '<stop offset="0%" stop-color="' + strokeColor + '" stop-opacity="0.22"></stop>' +
      '<stop offset="100%" stop-color="' + strokeColor + '" stop-opacity="0"></stop>' +
      '</linearGradient></defs>' +
      '<line x1="' + padX + '" y1="' + padTop + '" x2="' + (width - padX) + '" y2="' + padTop + '" stroke="currentColor" stroke-opacity="0.1" stroke-dasharray="3 3"></line>' +
      '<line x1="' + padX + '" y1="' + ((padTop + baseY) / 2) + '" x2="' + (width - padX) + '" y2="' + ((padTop + baseY) / 2) + '" stroke="currentColor" stroke-opacity="0.1" stroke-dasharray="3 3"></line>' +
      '<line x1="' + padX + '" y1="' + baseY + '" x2="' + (width - padX) + '" y2="' + baseY + '" stroke="currentColor" stroke-opacity="0.12"></line>' +
      '<polygon points="' + areaStr + '" fill="url(#chartGrad)"></polygon>' +
      '<polyline fill="none" stroke="' + strokeColor + '" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round" points="' + polyStr + '"></polyline>' +
      points.map(function (p, i) {
        return i === points.length - 1
          ? '<circle cx="' + p.x.toFixed(1) + '" cy="' + p.y.toFixed(1) + '" r="4.5" fill="' + strokeColor + '" stroke="#fff" stroke-width="2"></circle>'
          : '<circle cx="' + p.x.toFixed(1) + '" cy="' + p.y.toFixed(1) + '" r="2.2" fill="' + strokeColor + '" opacity="0.6"></circle>';
      }).join('') +
      '<text x="' + padX + '" y="12" font-size="10" fill="currentColor" opacity="0.45">' + maxLabel + '</text>' +
      '<text x="' + padX + '" y="' + (baseY - 5) + '" font-size="10" fill="currentColor" opacity="0.45">' + minLabel + '</text>' +
      (firstLabel ? '<text x="' + padX + '" y="' + (height - 4) + '" font-size="9" fill="currentColor" opacity="0.35">' + firstLabel + '</text>' : '') +
      (lastLabel ? '<text x="' + (width - padX) + '" y="' + (height - 4) + '" text-anchor="end" font-size="9" fill="currentColor" opacity="0.35">' + lastLabel + '</text>' : '') +
      '</svg>';
  }

  // ==================== 2. 顶部提示条与决策雷达 ====================
  function renderBanner() {
    var meta = state.macro.meta || {};
    var live = meta.mode === 'live';
    var dot = byId('mode-banner-dot');
    var text = byId('mode-banner-text');
    var badge = byId('mode-badge');
    if (live) {
      dot.className = 'w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse';
      text.innerHTML = '当前为<strong>官方一手数据</strong>驱动的决策雷达 · 更新于 ' + esc(updateLabel()) +
        ' · 档位每周五美股收盘后确认，变档与周报见 <a href="feed.xml" class="underline">RSS</a>';
      badge.textContent = '实时数据';
      badge.className = 'px-2 py-0.5 text-[11px] font-medium rounded-full bg-emerald-50 text-emerald-700 border border-emerald-200/80 dark:bg-emerald-500/15 dark:text-emerald-300 dark:border-emerald-500/25';
    } else {
      dot.className = 'w-1.5 h-1.5 rounded-full bg-amber-400 animate-pulse';
      text.innerHTML = '当前为<strong>模拟演示数据</strong>决策雷达原型 · 规则输出与历史统计，不构成投资建议';
      badge.textContent = '演示原型';
      badge.className = 'px-2 py-0.5 text-[11px] font-medium rounded-full bg-indigo-50 text-indigo-700 border border-indigo-200/80 dark:bg-indigo-500/15 dark:text-indigo-300 dark:border-indigo-500/30';
    }
  }

  function statBox(label, value, sub) {
    return '<div class="rounded-xl bg-white/80 dark:bg-slate-900/60 border border-slate-200/80 dark:border-slate-800 px-3 py-2.5">' +
      '<div class="text-[10px] text-slate-500 dark:text-slate-400">' + esc(label) + '</div>' +
      '<div class="text-sm font-bold text-slate-900 dark:text-white mt-0.5 leading-snug">' + esc(value) + '</div>' +
      (sub ? '<div class="text-[10px] text-slate-400 dark:text-slate-500 mt-0.5 leading-snug">' + esc(sub) + '</div>' : '') +
      '</div>';
  }

  function renderDecision() {
    var el = byId('decision-card');
    if (!el) return;
    var s = state.signal;
    if (!s) {
      el.innerHTML = '<div class="text-sm text-slate-500">决策信号尚未生成：请运行 <code class="font-mono text-xs">python etl/signals.py</code> 后刷新页面。</div>';
      ['decision-advice', 'decision-pillars', 'decision-changes', 'decision-triggers', 'decision-history', 'follow-zone'].forEach(function (id) {
        var n = byId(id); if (n) n.innerHTML = '';
      });
      return;
    }
    var meta = state.macro.meta || {};
    var live = meta.mode === 'live';
    var color = REGIME_HEX[s.regime.key] || '#475569';
    var tint = REGIME_TINT[s.regime.key] || 'rgba(71,85,105,0.08)';
    var delta = s.scoreChange;
    var deltaTxt = (delta === null || delta === undefined) ? '' : (delta === 0 ? '持平' : (delta > 0 ? '↑ +' : '↓ ') + delta);
    var cb = s.meta.circuitBreak || {};
    var n = s.narrative || {
      bearish: '', bullish: '', conclusion: s.oneLiner || '',
      valuationRule: '估值只限制仓位上限、不参与择时（不计入战术分）。'
    };
    function narrativeRow(label, text, cls, labelCls) {
      if (!text) return '';
      return '<div class="flex items-start gap-2.5">' +
        '<span class="mt-0.5 shrink-0 inline-flex items-center justify-center w-9 py-0.5 rounded-md text-[11px] font-bold ' + labelCls + '">' + label + '</span>' +
        '<p class="text-[13px] sm:text-sm leading-relaxed flex-1 min-w-0 ' + cls + '">' + esc(text) + '</p>' +
      '</div>';
    }
    var author = (state.site && state.site.author) || 'xhly92';
    var html = '' +
      '<div class="rounded-xl p-4 sm:p-5 border" style="background:' + tint + ';border-color:' + color + '33">' +
        '<div class="flex flex-wrap items-center gap-x-2 gap-y-1 text-[11px] text-slate-500 dark:text-slate-400">' +
          '<span class="inline-flex items-center gap-1.5 font-semibold text-slate-700 dark:text-slate-200">' +
            '<span class="w-2 h-2 rounded-full" style="background:' + color + '"></span>' +
            (live ? '官方一手数据已核验' : '模拟演示数据') + '</span>' +
          '<span>·</span><span>更新 <strong class="text-slate-700 dark:text-slate-200 font-semibold">' + esc(meta.updatedLabel || '—') + '</strong></span>' +
          '<span>·</span><span>作者 <strong class="text-slate-700 dark:text-slate-200 font-semibold">' + esc(author) + '</strong></span>' +
          '<button type="button" data-goto-about class="text-indigo-600 dark:text-indigo-400 hover:underline font-medium">关于作者 →</button>' +
          (cb.active ? '<span class="px-2 py-0.5 rounded-full bg-rose-600 text-white font-semibold">⚡ 快速熔断已触发（' + esc(cb.date || '') + '）</span>' : '') +
          (s.pending ? '<span class="px-2 py-0.5 rounded-full bg-amber-100 text-amber-800 dark:bg-amber-500/15 dark:text-amber-300">待确认：' + esc(s.pending.label) + '（连续 ' + s.pending.count + '/2 周）</span>' : '') +
        '</div>' +
        '<div class="mt-3 flex flex-col lg:flex-row lg:items-start justify-between gap-4">' +
          '<div class="min-w-0 flex-1">' +
            '<div class="text-[11px] uppercase tracking-wider text-slate-400 dark:text-slate-500 font-semibold">本周档位</div>' +
            '<div class="mt-1 flex flex-wrap items-baseline gap-x-3 gap-y-1">' +
              '<span class="text-3xl sm:text-4xl font-extrabold tracking-tight" style="color:' + color + '">' + s.regime.emoji + ' ' + esc(s.regime.label) + '</span>' +
              '<span class="text-lg sm:text-xl font-bold text-slate-900 dark:text-white tabular-nums">战术分 ' + s.score + ' <span class="text-sm font-medium text-slate-400">/ 100</span></span>' +
              '<span class="text-xs font-semibold tabular-nums ' + (delta > 0 ? 'text-emerald-600 dark:text-emerald-400' : delta < 0 ? 'text-rose-600 dark:text-rose-400' : 'text-slate-500 dark:text-slate-400') + '">' +
                ((s.prevWeekScore === null || s.prevWeekScore === undefined) ? '' : '上周 ' + s.prevWeekScore + ' · ' + deltaTxt) + '</span>' +
            '</div>' +
            '<div class="mt-3 space-y-2 rounded-xl bg-white/75 dark:bg-slate-900/55 border border-slate-200/70 dark:border-slate-800 p-3 sm:p-3.5">' +
              (n.bearish ? narrativeRow('利空', n.bearish, 'text-slate-700 dark:text-slate-200', 'bg-rose-100 text-rose-700 dark:bg-rose-500/20 dark:text-rose-300') : '') +
              (n.bullish ? narrativeRow('利多', n.bullish, 'text-slate-700 dark:text-slate-200', 'bg-emerald-100 text-emerald-700 dark:bg-emerald-500/20 dark:text-emerald-300') : '') +
              narrativeRow('结论', n.conclusion, 'font-semibold text-slate-900 dark:text-white', 'bg-indigo-100 text-indigo-700 dark:bg-indigo-500/20 dark:text-indigo-300') +
            '</div>' +
            '<p class="mt-2 text-[11px] sm:text-xs text-slate-500 dark:text-slate-400 leading-relaxed">' +
              '<span class="font-semibold text-slate-600 dark:text-slate-300">估值规则：</span>' + esc(n.valuationRule || '估值只限制仓位上限、不参与择时（不计入战术分）。') +
            '</p>' +
            (s.lastChange ? '<p class="mt-1.5 text-xs text-slate-500 dark:text-slate-400">上次变档：' + esc(s.lastChange.date) + ' ' + esc(s.lastChange.fromLabel) + ' → ' + esc(s.lastChange.toLabel) + '（' + esc(s.lastChange.reason) + '）</p>' : '') +
          '</div>' +
          '<div class="grid grid-cols-2 gap-2 shrink-0 w-full lg:w-[330px]">' +
            statBox('相对你平时的股票仓位', s.regime.pos, '按档位映射，不是绝对仓位') +
            statBox('长期水位（只限仓位上限）', s.valuation.waterLabel, '10 年预期实际回报约 ' + Number(s.valuation.expected10yRealReturnPct).toFixed(1) + '%') +
            statBox('增长 × 通胀象限', s.quadrant.shortLabel || s.quadrant.label.split('（')[0], s.quadrant.growthLabel + ' ' + s.quadrant.inflationLabel) +
            statBox('下次档位确认', s.meta.nextConfirmLabel || '—', '数据与分数每天更新') +
          '</div>' +
        '</div>' +
      '</div>';
    el.innerHTML = html;
    renderAdvice();
    renderPillars();
    renderChanges();
    renderTriggers();
    renderHistory();
    renderFollow();
    renderEvidencePills();
    renderEvidence();
  }

  function renderAdvice() {
    var el = byId('decision-advice');
    var s = state.signal;
    if (!el) return;
    if (!s) { el.innerHTML = ''; return; }
    var icons = ['🧭', '📊', '🔍'];
    var head = '<div class="lg:col-span-3 flex flex-wrap items-baseline gap-2">' +
      '<h2 class="text-base font-semibold text-slate-900 dark:text-white">你是哪类投资者？</h2>' +
      '<span class="text-xs text-slate-500 dark:text-slate-400">三栏要点随档位、长期水位与增长×通胀象限自动生成 · 点击卡片看完整说明</span></div>';
    el.innerHTML = head + (s.investorAdvice || []).map(function (a, i) {
      var shortTxt = a.short || String(a.body || '').split('。')[0] + '。';
      return '<button type="button" data-advice-idx="' + i + '" class="text-left rounded-2xl bg-white dark:bg-card-dark border border-slate-200/90 dark:border-slate-800 p-4 shadow-sm hover:shadow-md hover:border-indigo-300/80 dark:hover:border-indigo-500/50 transition-all flex flex-col gap-2">' +
        '<div class="flex items-center justify-between gap-2 w-full">' +
          '<h3 class="text-sm font-semibold text-slate-900 dark:text-white">' + (icons[i] || '') + ' ' + esc(a.title) + '</h3>' +
          '<span class="text-[10px] px-2 py-0.5 rounded-full bg-slate-100 dark:bg-slate-800 text-slate-500 dark:text-slate-400 whitespace-nowrap">' + esc(a.subtitle || '') + '</span>' +
        '</div>' +
        '<p class="text-sm font-medium text-slate-800 dark:text-slate-100 leading-snug line-clamp-2">' + esc(shortTxt) + '</p>' +
        '<span class="text-[11px] font-medium text-indigo-600 dark:text-indigo-400 group-hover:underline">展开说明 →</span>' +
      '</button>';
    }).join('');
  }

  function openAdviceModal(idx) {
    var s = state.signal;
    var a = s && s.investorAdvice && s.investorAdvice[idx];
    if (!a) return;
    byId('advice-modal-title').textContent = a.title;
    byId('advice-modal-sub').textContent = a.subtitle || '';
    byId('advice-modal-body').textContent = a.body || '';
    byId('advice-modal-points').innerHTML = (a.points || []).map(function (p) {
      return '<li>' + esc(p) + '</li>';
    }).join('');
    var m = byId('advice-modal');
    m.classList.remove('hidden');
    m.classList.add('flex');
  }

  function closeAdviceModal() {
    var m = byId('advice-modal');
    if (!m) return;
    m.classList.add('hidden');
    m.classList.remove('flex');
  }

  function renderFollow() {
    var cfg = state.site || {};
    var channels = (cfg.channels || []).filter(function (c) { return c && c.url; });
    var zone = byId('follow-zone');
    var foot = byId('footer-follow');
    var author = cfg.author || 'xhly92';
    if (zone) {
      var cards = channels.map(function (c) {
        var ext = /^https?:/.test(c.url) ? ' target="_blank" rel="noopener noreferrer"' : '';
        return '<a href="' + esc(c.url) + '"' + ext + ' class="rounded-xl border border-slate-200/80 dark:border-slate-800 bg-slate-50/70 dark:bg-slate-900/50 p-3.5 hover:border-indigo-300 dark:hover:border-indigo-500/60 transition-colors block">' +
          '<div class="flex items-center justify-between gap-2">' +
            '<span class="text-sm font-semibold text-slate-900 dark:text-white">' + esc(c.name) + '</span>' +
            '<span class="text-[11px] text-indigo-600 dark:text-indigo-400 font-medium truncate">' + esc(c.handle || '打开 →') + '</span>' +
          '</div>' +
          '<div class="mt-1 text-[11px] text-slate-500 dark:text-slate-400">' + esc(c.desc || '') + '</div>' +
        '</a>';
      }).join('');
      zone.innerHTML = '<div class="rounded-2xl bg-white dark:bg-card-dark border border-slate-200/90 dark:border-slate-800 p-5 sm:p-6 shadow-sm">' +
        '<div class="flex flex-col sm:flex-row sm:items-start justify-between gap-3 mb-4">' +
          '<div>' +
            '<h2 class="text-base font-semibold text-slate-900 dark:text-white">关注 ' + esc(author) + ' · 每周五收到档位周报</h2>' +
            '<p class="text-xs text-slate-500 dark:text-slate-400 mt-1">' + esc(cfg.tagline || '先给结论，再给证据；只在有变化时打扰。') + '</p>' +
          '</div>' +
          '<button type="button" data-goto-about class="px-3 py-1.5 rounded-lg text-xs font-medium bg-slate-100 dark:bg-slate-800 text-slate-700 dark:text-slate-200 hover:bg-slate-200 dark:hover:bg-slate-700 whitespace-nowrap self-start">关于作者与投资观 →</button>' +
        '</div>' +
        '<div class="grid grid-cols-1 sm:grid-cols-3 gap-3">' + cards + '</div>' +
        (state.socialPost ? '<div class="mt-4 pt-3 border-t border-slate-100 dark:border-slate-800 flex flex-wrap items-center justify-between gap-2">' +
          '<span class="text-xs text-slate-500 dark:text-slate-400">每周结论已自动生成一篇可直接发布的短文（公众号 / 小红书 / X 通用）</span>' +
          '<button type="button" data-copy-social-post class="px-3 py-1.5 rounded-lg text-xs font-medium bg-slate-900 hover:bg-slate-800 dark:bg-indigo-600 dark:hover:bg-indigo-500 text-white">复制本周短文</button>' +
        '</div>' : '') +
      '</div>';
    }
    if (foot) {
      var links = channels.filter(function (c) { return c.primary !== false; }).map(function (c) {
        var ext = /^https?:/.test(c.url) ? ' target="_blank" rel="noopener noreferrer"' : '';
        return '<a href="' + esc(c.url) + '"' + ext + ' class="text-indigo-600 dark:text-indigo-400 hover:underline">' + esc(c.name) + '</a>';
      }).join('<span class="text-slate-300 dark:text-slate-700">·</span>');
      foot.innerHTML = '<div class="flex flex-wrap items-center gap-2 text-xs text-slate-500 dark:text-slate-400">' +
        '<span>作者 <strong class="text-slate-700 dark:text-slate-200">' + esc(author) + '</strong></span>' +
        '<span class="text-slate-300 dark:text-slate-700">·</span>' + links +
        '<span class="text-slate-300 dark:text-slate-700">·</span>' +
        '<button type="button" data-goto-about class="text-indigo-600 dark:text-indigo-400 hover:underline">关于与投资观</button>' +
      '</div>';
      var fb = byId('footer-brand');
      if (fb) fb.textContent = (cfg.brand || 'MacroRadar 决策雷达');
      var disc = byId('footer-disclaimer');
      if (disc && cfg.about && cfg.about.disclaimer) disc.textContent = cfg.about.disclaimer;
    }
  }

  function renderAbout() {
    var el = byId('about-content');
    if (!el) return;
    var cfg = state.site || {};
    var ab = cfg.about || {};
    var author = cfg.author || 'xhly92';
    var channels = (cfg.channels || []).filter(function (c) { return c && c.url; });
    var chanHtml = channels.map(function (c) {
      var ext = /^https?:/.test(c.url) ? ' target="_blank" rel="noopener noreferrer"' : '';
      return '<a href="' + esc(c.url) + '"' + ext + ' class="inline-flex items-center gap-2 px-3 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900/50 text-xs font-medium text-slate-700 dark:text-slate-200 hover:border-indigo-400 transition-colors">' +
        '<span>' + esc(c.name) + '</span><span class="text-slate-400 dark:text-slate-500">' + esc(c.handle || '') + '</span></a>';
    }).join('');
    el.innerHTML =
      '<div class="rounded-2xl bg-white dark:bg-card-dark border border-slate-200/90 dark:border-slate-800 p-5 sm:p-7 shadow-sm">' +
        '<div class="flex flex-col sm:flex-row sm:items-center gap-4">' +
          '<div class="w-14 h-14 rounded-2xl bg-slate-900 dark:bg-indigo-600 text-white flex items-center justify-center text-xl font-extrabold shrink-0">' + esc(author.slice(0, 2)) + '</div>' +
          '<div class="min-w-0">' +
            '<h1 class="text-xl sm:text-2xl font-bold text-slate-900 dark:text-white tracking-tight">关于 ' + esc(author) + ' 与 MacroRadar</h1>' +
            '<p class="text-sm text-slate-600 dark:text-slate-300 mt-1">' + esc(cfg.tagline || '') + '</p>' +
          '</div>' +
        '</div>' +
        '<div class="mt-5 flex flex-wrap gap-2">' + chanHtml + '</div>' +
      '</div>' +
      '<div class="grid grid-cols-1 lg:grid-cols-2 gap-4">' +
        '<div class="rounded-2xl bg-white dark:bg-card-dark border border-slate-200/90 dark:border-slate-800 p-5 shadow-sm">' +
          '<h2 class="text-base font-semibold text-slate-900 dark:text-white mb-2">我是谁</h2>' +
          '<p class="text-sm text-slate-600 dark:text-slate-300 leading-relaxed">' + esc(ab.who || '') + '</p>' +
          '<h3 class="text-sm font-semibold text-slate-900 dark:text-white mt-4 mb-2">为什么做这个站</h3>' +
          '<p class="text-sm text-slate-600 dark:text-slate-300 leading-relaxed">' + esc(ab.why || '') + '</p>' +
        '</div>' +
        '<div class="rounded-2xl bg-white dark:bg-card-dark border border-slate-200/90 dark:border-slate-800 p-5 shadow-sm">' +
          '<h2 class="text-base font-semibold text-slate-900 dark:text-white mb-2">投资观与做站原则</h2>' +
          '<ul class="space-y-2 text-sm text-slate-600 dark:text-slate-300 leading-relaxed list-disc pl-5">' +
            (ab.philosophy || []).map(function (t) { return '<li>' + esc(t) + '</li>'; }).join('') +
          '</ul>' +
        '</div>' +
      '</div>' +
      '<div class="rounded-2xl bg-white dark:bg-card-dark border border-slate-200/90 dark:border-slate-800 p-5 shadow-sm flex flex-col sm:flex-row sm:items-center justify-between gap-3">' +
        '<div>' +
          '<h2 class="text-base font-semibold text-slate-900 dark:text-white">把它当成一个公开的实验</h2>' +
          '<p class="text-xs text-slate-500 dark:text-slate-400 mt-1 leading-relaxed">每周五美股收盘后自动确认档位并生成周报与可发布短文；所有规则、回测与数据来源都公开，欢迎在 GitHub 或邮箱纠错。' + (state.socialPost ? '本周短文已生成，可直接复制发布。' : '') + '</p>' +
        '</div>' +
        '<div class="flex flex-wrap gap-2 shrink-0">' +
          (state.socialPost ? '<button type="button" data-copy-social-post class="px-3.5 py-2 rounded-lg text-xs font-medium bg-slate-900 hover:bg-slate-800 dark:bg-indigo-600 dark:hover:bg-indigo-500 text-white">复制本周短文</button>' : '') +
          '<button type="button" data-goto-method class="px-3.5 py-2 rounded-lg text-xs font-medium bg-slate-100 dark:bg-slate-800 text-slate-700 dark:text-slate-200 hover:bg-slate-200 dark:hover:bg-slate-700">看规则与回测 →</button>' +
        '</div>' +
      '</div>' +
      '<p class="text-xs text-slate-400 dark:text-slate-500 px-1">' + esc(ab.disclaimer || '') + '</p>';
  }

  function pillarColor(p, s) {
    if (p.id === 'valuation') {
      return { '极贵': '#e11d48', '偏贵': '#ea580c', '中性': '#d97706', '偏低': '#059669', '便宜': '#047857' }[s.valuation.water] || '#475569';
    }
    return p.score >= 60 ? '#059669' : p.score >= 45 ? '#d97706' : p.score >= 30 ? '#ea580c' : '#e11d48';
  }

  function renderPillars() {
    var el = byId('decision-pillars');
    var s = state.signal;
    if (!el) return;
    if (!s) { el.innerHTML = ''; return; }
    var rows = (s.pillars || []).map(function (p) {
      var color = pillarColor(p, s);
      var w = Math.max(0, Math.min(100, Number(p.score) || 0));
      var weightTxt = p.id === 'valuation' ? '不计入战术分' : ('权重 ' + p.weight + '%');
      var scoreTxt = p.id === 'valuation' ? ('水位 ' + p.score + '% 分位') : (p.score + ' / 100');
      return '<button type="button" data-pillar-jump="' + esc(p.id) + '" class="w-full text-left rounded-xl p-3 hover:bg-slate-50 dark:hover:bg-slate-900/50 transition-colors group">' +
        '<div class="flex flex-wrap items-center justify-between gap-2">' +
          '<div class="flex items-center gap-2 min-w-0">' +
            '<span class="text-base">' + (PILLAR_ICON[p.id] || '') + '</span>' +
            '<span class="text-sm font-semibold text-slate-900 dark:text-white">' + esc(p.name) + '</span>' +
            '<span class="text-[10px] px-1.5 py-0.5 rounded bg-slate-100 dark:bg-slate-800 text-slate-500 dark:text-slate-400 whitespace-nowrap">' + weightTxt + '</span>' +
          '</div>' +
          '<div class="flex items-baseline gap-2 shrink-0">' +
            '<span class="text-sm font-bold tabular-nums" style="color:' + color + '">' + scoreTxt + '</span>' +
            '<span class="text-[11px] text-slate-400 dark:text-slate-500">' + esc(p.scoreWord || '') + '</span>' +
          '</div>' +
        '</div>' +
        '<div class="mt-2 h-2.5 w-full rounded-full bg-slate-100 dark:bg-slate-800 overflow-hidden">' +
          '<div class="h-full rounded-full transition-all duration-500" style="width:' + w + '%;background:' + color + '"></div>' +
        '</div>' +
        '<p class="mt-2 text-xs text-slate-600 dark:text-slate-300 leading-relaxed">' + esc(p.reason) + '</p>' +
      '</button>';
    }).join('');
    el.innerHTML =
      '<div class="flex flex-wrap items-baseline justify-between gap-2 mb-2">' +
        '<h2 class="text-base font-semibold text-slate-900 dark:text-white">四大支柱仪表</h2>' +
        '<span class="text-xs text-slate-500 dark:text-slate-400">点击任意支柱 → 跳到对应证据卡片</span>' +
      '</div>' +
      '<div class="divide-y divide-slate-100 dark:divide-slate-800/80">' + rows + '</div>' +
      '<p class="mt-3 pt-3 border-t border-slate-100 dark:border-slate-800/80 text-[11px] text-slate-400 dark:text-slate-500 leading-relaxed">' +
        '每个子信号只取 +1 / 0 / −1；支柱分 = 子信号均值映射到 0–100；战术分 = 35% 趋势 + 30% 周期 + 35% 流动性与信用。估值不参与短期择时，只回答“未来 5–10 年大概能赚多少”。' +
      '</p>';
  }

  function scoreChip(score, sizeCls) {
    var cls = score === 1 ? 'bg-emerald-50 text-emerald-700 dark:bg-emerald-500/15 dark:text-emerald-300'
      : score === -1 ? 'bg-rose-50 text-rose-700 dark:bg-rose-500/15 dark:text-rose-300'
        : 'bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-300';
    return '<span class="inline-flex items-center justify-center rounded-md font-bold tabular-nums ' + (sizeCls || 'px-1.5 py-0.5 text-[11px]') + ' ' + cls + '">' +
      (score === 1 ? '+1' : score === -1 ? '−1' : '0') + '</span>';
  }

  function renderChanges() {
    var el = byId('decision-changes');
    var s = state.signal;
    if (!el) return;
    if (!s) { el.innerHTML = ''; return; }
    var list = s.changes || [];
    var body;
    if (!list.length) {
      body = '<div class="rounded-xl bg-slate-50 dark:bg-slate-900/60 border border-slate-100 dark:border-slate-800 p-4 text-sm text-slate-500 dark:text-slate-400">本周无变化 — 13 个子信号状态与上次确认一致。</div>';
    } else {
      body = '<div class="space-y-2.5">' + list.map(function (c) {
        var arrow = c.to > c.from ? '⬆' : c.to < c.from ? '⬇' : '→';
        var cls = c.to > c.from ? 'text-emerald-600 dark:text-emerald-400' : c.to < c.from ? 'text-rose-600 dark:text-rose-400' : 'text-slate-500';
        return '<div class="rounded-xl bg-slate-50 dark:bg-slate-900/60 border border-slate-100 dark:border-slate-800 p-3">' +
          '<div class="flex flex-wrap items-center gap-2 text-sm font-semibold text-slate-900 dark:text-white">' +
            '<span class="' + cls + '">' + arrow + '</span>' +
            '<span>' + esc(c.name) + '</span>' +
            '<span class="inline-flex items-center gap-1 text-xs">' + scoreChip(c.from) + '<span class="text-slate-400">→</span>' + scoreChip(c.to) + '</span>' +
            '<span class="text-[10px] px-1.5 py-0.5 rounded bg-white dark:bg-slate-800 text-slate-400 border border-slate-200/70 dark:border-slate-700">' + esc(PILLAR_LABELS[c.pillar] || '') + '</span>' +
          '</div>' +
          '<p class="mt-1.5 text-xs text-slate-500 dark:text-slate-400 leading-relaxed">' + esc(c.detail || '') + '</p>' +
        '</div>';
      }).join('') + '</div>';
    }
    el.innerHTML =
      '<div class="flex items-center justify-between gap-2 mb-3">' +
        '<h2 class="text-base font-semibold text-slate-900 dark:text-white">本周变化</h2>' +
        '<span class="text-[11px] px-2 py-0.5 rounded-full bg-slate-100 dark:bg-slate-800 text-slate-500 dark:text-slate-400">自上次确认' + (s.meta.confirmedWeek ? '（' + esc(s.meta.confirmedWeek) + '）' : '') + '</span>' +
      '</div>' + body;
  }

  function renderTriggers() {
    var el = byId('decision-triggers');
    var s = state.signal;
    if (!el) return;
    if (!s) { el.innerHTML = ''; return; }
    var items = (s.triggers || []).map(function (t) {
      var down = t.direction === 'down';
      var met = t.met;
      var icon = met ? '●' : (down ? '⬇' : '⬆');
      var iconCls = met ? (down ? 'text-rose-500' : 'text-emerald-500') : (down ? 'text-orange-500' : 'text-emerald-500');
      return '<div class="rounded-xl border p-3 ' + (met ? 'bg-slate-50 dark:bg-slate-900/50 border-slate-200/80 dark:border-slate-800' : 'bg-white dark:bg-slate-900/30 border-slate-200/80 dark:border-slate-800') + '">' +
        '<div class="flex items-start justify-between gap-2">' +
          '<div class="flex items-start gap-2 min-w-0">' +
            '<span class="' + iconCls + ' text-xs mt-1 shrink-0">' + icon + '</span>' +
            '<div class="min-w-0">' +
              '<div class="text-xs sm:text-[13px] font-medium text-slate-800 dark:text-slate-100 leading-snug">' + esc(t.label) + '</div>' +
              '<div class="mt-1 flex flex-wrap items-center gap-x-2 gap-y-1 text-[11px] text-slate-500 dark:text-slate-400">' +
                '<span>' + esc(t.current) + '</span>' +
                '<span class="px-1.5 py-0.5 rounded font-semibold ' + (met ? (down ? 'bg-rose-50 text-rose-700 dark:bg-rose-500/15 dark:text-rose-300' : 'bg-emerald-50 text-emerald-700 dark:bg-emerald-500/15 dark:text-emerald-300') : 'bg-amber-50 text-amber-700 dark:bg-amber-500/15 dark:text-amber-300') + '">' + esc(t.distance) + '</span>' +
              '</div>' +
            '</div>' +
          '</div>' +
          '<span class="text-[10px] px-1.5 py-0.5 rounded bg-slate-100 dark:bg-slate-800 text-slate-500 dark:text-slate-400 whitespace-nowrap shrink-0">' + esc(t.target) + '</span>' +
        '</div>' +
      '</div>';
    }).join('');
    el.innerHTML =
      '<div class="flex items-center justify-between gap-2 mb-3">' +
        '<h2 class="text-base font-semibold text-slate-900 dark:text-white">触发条件（下一步看什么）</h2>' +
        '<span class="text-[11px] text-slate-400 dark:text-slate-500">带当前距离 · 已触发/已满足置后</span>' +
      '</div>' +
      '<div class="space-y-2">' + items + '</div>' +
      '<p class="mt-3 text-[11px] text-slate-400 dark:text-slate-500 leading-relaxed">降档与熔断条件同时满足时才可能触发快速熔断；常规变档仍按每周五收盘后的防抖规则确认。</p>';
  }

  function pct(v, digits) {
    if (v === null || v === undefined || !isFinite(Number(v))) return '—';
    var n = Number(v);
    return (n > 0 ? '+' : '') + n.toFixed(digits === undefined ? 2 : digits) + '%';
  }

  function renderHistory() {
    var el = byId('decision-history');
    var s = state.signal;
    var bt = state.backtest;
    if (!el) return;
    if (!s) { el.innerHTML = ''; return; }
    if (!bt || !bt.buckets) {
      el.innerHTML = '<h2 class="text-base font-semibold text-slate-900 dark:text-white mb-2">历史上类似情况</h2>' +
        '<div class="text-sm text-slate-500">回测数据尚未生成：请运行 <code class="font-mono text-xs">python etl/backtest.py</code>。</div>';
      return;
    }
    var bucket = null;
    (bt.buckets || []).forEach(function (b) { if (s.score >= b.min && s.score < b.max) bucket = b; });
    if (!bucket) bucket = bt.buckets[2];
    var f3 = bucket.fwd3 || {}, f6 = bucket.fwd6 || {}, f12 = bucket.fwd12 || {};
    var sm = bt.strategy.metrics || {}, bm = bt.buyHold.metrics || {};
    var scarce = bucket.count < 12;
    var table = (bt.buckets || []).map(function (b) {
      var active = b.key === bucket.key;
      var bf6 = b.fwd6 || {};
      return '<tr class="' + (active ? 'bg-indigo-50/70 dark:bg-indigo-500/10 font-semibold' : '') + '">' +
        '<td class="py-2 pr-3 whitespace-nowrap">' + esc(b.label) + (active ? ' <span class="text-[10px] px-1.5 py-0.5 rounded bg-indigo-600 text-white">当前</span>' : '') + '</td>' +
        '<td class="py-2 pr-3 tabular-nums whitespace-nowrap">' + esc(b.range) + '</td>' +
        '<td class="py-2 pr-3 tabular-nums">' + b.count + '</td>' +
        '<td class="py-2 pr-3 tabular-nums">' + pct((b.fwd3 || {}).avgPct) + '</td>' +
        '<td class="py-2 pr-3 tabular-nums">' + pct(bf6.avgPct) + '</td>' +
        '<td class="py-2 pr-3 tabular-nums">' + (bf6.downProbPct === undefined ? '—' : bf6.downProbPct + '%') + '</td>' +
        '<td class="py-2 tabular-nums">' + (bf6.medianMaxDrawdownPct === undefined ? '—' : bf6.medianMaxDrawdownPct + '%') + '</td>' +
      '</tr>';
    }).join('');
    el.innerHTML =
      '<div class="flex flex-wrap items-baseline justify-between gap-2 mb-3">' +
        '<h2 class="text-base font-semibold text-slate-900 dark:text-white">历史上类似情况</h2>' +
        '<span class="text-xs text-slate-500 dark:text-slate-400">' + esc(bt.meta.period.start) + ' → ' + esc(bt.meta.period.end) + ' · 月度 · 标普 500 价格回报</span>' +
      '</div>' +
      '<p class="text-sm sm:text-[15px] text-slate-800 dark:text-slate-100 leading-relaxed">' +
        '1990 年以来，战术分处于 <strong>' + esc(bucket.range) + '</strong> 区间（' + esc(bucket.label) + '档）的月份共 <strong>' + bucket.count + '</strong> 个，' +
        '之后 6 个月标普平均涨跌 <strong>' + pct(f6.avgPct) + '</strong>（中位数 ' + pct(f6.medianPct) + '），' +
        '下跌概率 <strong>' + (f6.downProbPct === undefined ? '—' : f6.downProbPct + '%') + '</strong>，' +
        '6 个月内最大回撤中位数 <strong>' + (f6.medianMaxDrawdownPct === undefined ? '—' : f6.medianMaxDrawdownPct + '%') + '</strong>。' +
        (scarce ? ' <span class="text-xs text-amber-600 dark:text-amber-400">（该档历史样本较少，统计参考意义有限）</span>' : '') +
      '</p>' +
      '<div class="grid grid-cols-1 sm:grid-cols-3 gap-3 my-4">' +
        statBox('之后 3 个月', '均值 ' + pct(f3.avgPct) + ' · 下跌概率 ' + (f3.downProbPct === undefined ? '—' : f3.downProbPct + '%'), '样本 ' + (f3.n || 0) + ' 个') +
        statBox('之后 6 个月', '均值 ' + pct(f6.avgPct) + ' · 下跌概率 ' + (f6.downProbPct === undefined ? '—' : f6.downProbPct + '%'), '最大回撤中位数 ' + (f6.medianMaxDrawdownPct === undefined ? '—' : f6.medianMaxDrawdownPct + '%')) +
        statBox('之后 12 个月', '均值 ' + pct(f12.avgPct) + ' · 下跌概率 ' + (f12.downProbPct === undefined ? '—' : f12.downProbPct + '%'), '样本 ' + (f12.n || 0) + ' 个') +
      '</div>' +
      '<div class="overflow-x-auto rounded-xl border border-slate-200/80 dark:border-slate-800">' +
        '<table class="w-full text-xs text-left text-slate-600 dark:text-slate-300"><thead class="bg-slate-50 dark:bg-slate-900/60 text-slate-500 dark:text-slate-400">' +
          '<tr><th class="py-2 pl-3 pr-3 font-medium">档位</th><th class="py-2 pr-3 font-medium">分数</th><th class="py-2 pr-3 font-medium">月份数</th><th class="py-2 pr-3 font-medium">后 3 月</th><th class="py-2 pr-3 font-medium">后 6 月</th><th class="py-2 pr-3 font-medium">6 月下跌概率</th><th class="py-2 pr-3 font-medium">6 月最大回撤中位</th></tr>' +
        '</thead><tbody class="divide-y divide-slate-100 dark:divide-slate-800/80">' + table + '</tbody></table>' +
      '</div>' +
      '<div class="mt-4 flex flex-wrap items-center gap-2 text-[11px]">' +
        '<span class="px-2.5 py-1 rounded-full bg-indigo-50 dark:bg-indigo-500/15 text-indigo-700 dark:text-indigo-300 font-medium tabular-nums">回测要点：用 ' + Math.abs(sm.cagrPct - bm.cagrPct).toFixed(1) + 'pp 年化换 ' + Math.abs(bm.maxDrawdownPct - sm.maxDrawdownPct).toFixed(0) + 'pp 最大回撤改善</span>' +
        '<span class="px-2.5 py-1 rounded-full bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300 tabular-nums">规则策略：年化 ' + pct(sm.cagrPct) + ' · 最大回撤 ' + (sm.maxDrawdownPct === undefined ? '—' : sm.maxDrawdownPct + '%') + ' · 夏普 ' + sm.sharpe + ' · 变档/年 ' + sm.switchesPerYear + '</span>' +
        '<span class="px-2.5 py-1 rounded-full bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300 tabular-nums">一直持有：年化 ' + pct(bm.cagrPct) + ' · 最大回撤 ' + (bm.maxDrawdownPct === undefined ? '—' : bm.maxDrawdownPct + '%') + ' · 夏普 ' + bm.sharpe + '</span>' +
        '<button type="button" data-goto-method class="ml-auto text-indigo-600 dark:text-indigo-400 hover:underline font-medium">查看完整方法论与回测 →</button>' +
      '</div>';
  }

  function renderEvidencePills() {
    var el = byId('evidence-pills');
    var s = state.signal;
    if (!el) return;
    if (!s || !s.evidence) { el.innerHTML = ''; return; }
    var pillars = ['all', 'trend', 'cycle', 'risk', 'valuation'];
    el.innerHTML = pillars.map(function (pid) {
      var count = pid === 'all' ? s.evidence.length : s.evidence.filter(function (c) { return c.pillar === pid; }).length;
      var label = pid === 'all' ? '全部' : PILLAR_LABELS[pid];
      var active = state.evidencePillar === pid;
      return '<button type="button" data-evidence-pillar="' + pid + '" class="px-3 py-1.5 rounded-full text-xs font-medium transition-all whitespace-nowrap ' +
        (active ? 'bg-slate-900 text-white dark:bg-indigo-600' : 'bg-slate-100 text-slate-600 hover:bg-slate-200 dark:bg-slate-800 dark:text-slate-300 dark:hover:bg-slate-700') + '">' +
        esc(label) + ' (' + count + ')</button>';
    }).join('');
  }

  function evidenceCard(c) {
    var dirCls = c.directionTone === 'bad' ? 'bg-rose-50 text-rose-700 dark:bg-rose-500/15 dark:text-rose-300'
      : c.directionTone === 'good' ? 'bg-emerald-50 text-emerald-700 dark:bg-emerald-500/15 dark:text-emerald-300'
        : 'bg-slate-100 text-slate-500 dark:bg-slate-800 dark:text-slate-400';
    var contribCls = c.contribution === 1 ? 'bg-emerald-600 text-white'
      : c.contribution === -1 ? 'bg-rose-600 text-white'
        : c.contribution === 0 ? 'bg-slate-200 text-slate-700 dark:bg-slate-700 dark:text-slate-200'
          : 'bg-slate-100 text-slate-500 dark:bg-slate-800 dark:text-slate-400';
    var stroke = c.kind === 'signal'
      ? (c.contribution === 1 ? '#10B981' : c.contribution === -1 ? '#F43F5E' : '#F59E0B')
      : (c.directionTone === 'bad' ? '#F43F5E' : c.directionTone === 'good' ? '#10B981' : '#F59E0B');
    var attr = c.kind === 'signal'
      ? 'data-evidence-id="' + esc(c.id) + '"'
      : 'data-item-id="' + esc(c.macroId) + '"';
    var changeHtml = '';
    if (c.change) {
      var toneCls = c.changeTone === 'good' ? 'text-emerald-600 dark:text-emerald-400'
        : c.changeTone === 'bad' ? 'text-rose-600 dark:text-rose-400' : 'text-slate-500 dark:text-slate-400';
      changeHtml = '<span class="text-xs font-semibold tabular-nums ' + toneCls + '">' + esc(c.change) + '</span>';
    }
    var bodyExtra = '';
    if (c.kind === 'reference') {
      if (c.longRef) {
        bodyExtra = '<div class="mt-3 flex items-center justify-between gap-2 text-[11px]">' +
          '<span class="text-slate-500 dark:text-slate-400">长期参照</span>' +
          '<span class="font-semibold text-slate-700 dark:text-slate-200">' + esc(c.longRef.label) + '（BAA 利差 ' + c.longRef.percentile + '% 分位）</span></div>';
      } else if (c.percentile !== undefined && c.percentile !== null) {
        var win = c.percentileWindow || 20;
        bodyExtra = '<div class="mt-3">' +
          '<div class="flex items-center justify-between text-[11px] mb-1.5">' +
            '<span class="text-slate-500 dark:text-slate-400">历史分位</span>' +
            '<span class="font-semibold tabular-nums text-slate-700 dark:text-slate-200">近' + win + '年 ' + c.percentile + '% 分位</span>' +
          '</div>' +
          '<div class="relative h-2 w-full rounded-full overflow-hidden flex bg-slate-100 dark:bg-slate-800">' +
            '<div class="h-full w-1/3 bg-emerald-400/75 dark:bg-emerald-500/60"></div>' +
            '<div class="h-full w-1/3 bg-amber-400/75 dark:bg-amber-500/60"></div>' +
            '<div class="h-full w-1/3 bg-rose-400/80 dark:bg-rose-500/65"></div>' +
            '<div style="left: calc(' + Math.max(0, Math.min(100, Number(c.percentile) || 0)) + '% - 4px);" class="absolute top-0 bottom-0 w-2 rounded-full bg-slate-900 dark:bg-white ring-2 ring-white dark:ring-slate-900 shadow"></div>' +
          '</div>' +
        '</div>';
      }
    }
    return '<article ' + attr + ' class="mr-card-in group cursor-pointer rounded-2xl bg-white dark:bg-card-dark border border-slate-200/90 dark:border-slate-800 p-4 sm:p-5 shadow-sm hover:shadow-md hover:border-indigo-300/80 dark:hover:border-indigo-500/50 transition-all duration-200 flex flex-col justify-between">' +
      '<div>' +
        '<div class="flex items-start justify-between gap-2">' +
          '<h3 class="text-sm font-semibold text-slate-800 dark:text-slate-100 group-hover:text-indigo-600 dark:group-hover:text-indigo-400 transition-colors leading-snug">' + esc(c.name) + '</h3>' +
          '<span class="inline-flex items-center gap-1 shrink-0 text-[10px] font-semibold px-1.5 py-0.5 rounded-full ' + dirCls + '">' + esc(c.directionLabel || '→ 平稳') + '</span>' +
        '</div>' +
        '<div class="mt-3 flex items-end justify-between gap-3">' +
          '<div class="min-w-0">' +
            '<div class="flex items-baseline flex-wrap gap-2">' +
              '<span class="text-2xl sm:text-[26px] font-bold tracking-tight tabular-nums text-slate-900 dark:text-white">' + esc(c.value) + '</span>' +
              changeHtml +
            '</div>' +
            '<div class="mt-1.5 inline-flex items-center gap-1.5 text-[11px] text-slate-500 dark:text-slate-400">' +
              '<span>对档位的贡献</span>' +
              '<span class="px-1.5 py-0.5 rounded-md text-[11px] font-bold tabular-nums ' + contribCls + '">' + esc(c.contributionText || '参考') + '</span>' +
            '</div>' +
          '</div>' +
          '<div class="w-24 shrink-0">' + generateSparklineSVG(c.series, stroke) + '</div>' +
        '</div>' +
        bodyExtra +
        '<p class="mt-3 text-xs text-slate-600 dark:text-slate-300 leading-relaxed line-clamp-2">' + esc(c.summary) + '</p>' +
      '</div>' +
      '<div class="mt-4 pt-2.5 border-t border-slate-100 dark:border-slate-800/80 flex items-center justify-between gap-2 text-[11px]">' +
        '<span class="text-slate-400 dark:text-slate-500 group-hover:text-indigo-500 transition-colors">点击查看详情 &amp; 核实底稿 →</span>' +
        '<span class="font-mono px-1.5 py-0.5 rounded bg-slate-100 dark:bg-slate-800 text-slate-500 dark:text-slate-400 truncate max-w-[150px]" title="' + esc(c.source) + '">' + esc(c.source) + '</span>' +
      '</div>' +
    '</article>';
  }

  function pillarSubtitle(pid) {
    if (pid === 'trend') return '市场自己的投票：价格、均线与广度';
    if (pid === 'cycle') return '经济和联储在往哪走';
    if (pid === 'risk') return '系统里有没有压力';
    return '长期水位与预期回报（不计入战术分）';
  }

  function renderEvidence() {
    var container = byId('macro-sections-container');
    var s = state.signal;
    if (!container) return;
    if (!s || !s.evidence || !s.evidence.length) {
      container.innerHTML = '<div class="rounded-2xl bg-white dark:bg-card-dark border border-slate-200/90 dark:border-slate-800 p-8 text-center text-sm text-slate-400">证据数据未加载</div>';
      return;
    }
    var order = ['trend', 'cycle', 'risk', 'valuation'];
    container.innerHTML = order.filter(function (pid) {
      return state.evidencePillar === 'all' || state.evidencePillar === pid;
    }).map(function (pid) {
      var cards = s.evidence.filter(function (c) { return c.pillar === pid; });
      if (!cards.length) return '';
      var sigCount = cards.filter(function (c) { return c.kind === 'signal'; }).length;
      var colCls = cards.length >= 4 ? 'xl:grid-cols-4' : '';
      return '<div class="space-y-3.5">' +
        '<div class="flex flex-col sm:flex-row sm:items-baseline justify-between gap-1">' +
          '<h2 class="text-base font-semibold text-slate-900 dark:text-white tracking-tight">' +
            (PILLAR_ICON[pid] || '') + ' ' + esc(PILLAR_LABELS[pid]) +
            '<span class="ml-2 text-xs font-normal text-slate-400 dark:text-slate-500">' +
              (pid === 'valuation' ? '长期水位，不计入战术分' : sigCount + ' 个计分子信号 · 贡献 +1 / 0 / −1') +
            '</span>' +
          '</h2>' +
          '<span class="text-xs text-slate-500 dark:text-slate-400">' + esc(pillarSubtitle(pid)) + '</span>' +
        '</div>' +
        '<div class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 ' + colCls + ' gap-4">' +
          cards.map(evidenceCard).join('') +
        '</div>' +
      '</div>';
    }).join('');
  }

  function renderMethod() {
    var el = byId('method-content');
    if (!el) return;
    var s = state.signal;
    var bt = state.backtest;
    if (!s && !bt) {
      el.innerHTML = '<div class="rounded-2xl bg-white dark:bg-card-dark border border-slate-200/90 dark:border-slate-800 p-8 text-center text-sm text-slate-400">方法论与回测数据未加载</div>';
      return;
    }
    var html = '';
    if (bt) {
      var sm = bt.strategy.metrics || {}, bm = bt.buyHold.metrics || {};
      html += '<div class="rounded-2xl bg-white dark:bg-card-dark border border-slate-200/90 dark:border-slate-800 p-5 sm:p-6 shadow-sm">' +
        '<div class="flex flex-wrap items-baseline justify-between gap-2 mb-1">' +
          '<h2 class="text-lg font-bold text-slate-900 dark:text-white">回测：规则策略 vs 一直持有标普 500</h2>' +
          '<span class="text-xs text-slate-500 dark:text-slate-400">' + esc(bt.meta.period.start) + ' → ' + esc(bt.meta.period.end) + ' · ' + bt.meta.period.months + ' 个月 · 月度</span>' +
        '</div>' +
        '<p class="text-xs text-slate-500 dark:text-slate-400 leading-relaxed mb-4">' + esc((bt.meta.notes || []).join(' ')) + '</p>' +
        '<div class="rounded-xl bg-slate-50 dark:bg-slate-900/60 border border-slate-200/70 dark:border-slate-800 p-3 sm:p-4">' +
          generateCurveSVG(bt.curve) +
        '</div>' +
        '<div class="grid grid-cols-2 lg:grid-cols-5 gap-3 mt-4">' +
          metricCard('年化收益（代价）', pct(sm.cagrPct), '一直持有 ' + pct(bm.cagrPct)) +
          metricCard('最大回撤（核心优势）', (sm.maxDrawdownPct === undefined ? '—' : sm.maxDrawdownPct + '%'), '一直持有 ' + (bm.maxDrawdownPct === undefined ? '—' : bm.maxDrawdownPct + '%')) +
          metricCard('年化波动率', (sm.volatilityPct === undefined ? '—' : sm.volatilityPct + '%'), '一直持有 ' + (bm.volatilityPct === undefined ? '—' : bm.volatilityPct + '%')) +
          metricCard('夏普比率', String(sm.sharpe), '一直持有 ' + bm.sharpe) +
          metricCard('变档次数 / 年', String(sm.switchesPerYear), '规则策略月度换仓') +
        '</div>' +
        '<p class="mt-4 text-xs text-slate-600 dark:text-slate-300 bg-indigo-50/70 dark:bg-indigo-950/30 border border-indigo-100 dark:border-indigo-900/50 rounded-xl p-3.5 leading-relaxed">' +
          '<strong>核心价值：不是“收益更高”，而是用一点收益换大幅降低回撤。</strong>最大回撤 ' + (sm.maxDrawdownPct === undefined ? '—' : sm.maxDrawdownPct + '%') + ' vs ' + (bm.maxDrawdownPct === undefined ? '—' : bm.maxDrawdownPct + '%') + '，' +
          '年化收益 ' + pct(sm.cagrPct) + ' vs ' + pct(bm.cagrPct) + '（只差 ' + Math.abs(sm.cagrPct - bm.cagrPct).toFixed(2) + 'pp），波动率 ' + sm.volatilityPct + '% vs ' + bm.volatilityPct + '%、夏普 ' + sm.sharpe + ' vs ' + bm.sharpe + ' 同步改善；' +
          '代价是约 ' + sm.switchesPerYear + ' 次/年的变档与部分时间仓位不满。对外请表述为“回撤明显更小”，不要单说“跑赢标普”。' +
        '</p>' +
        '<div class="mt-4 overflow-x-auto rounded-xl border border-slate-200/80 dark:border-slate-800">' +
          '<table class="w-full text-xs text-left text-slate-600 dark:text-slate-300"><thead class="bg-slate-50 dark:bg-slate-900/60 text-slate-500 dark:text-slate-400">' +
          '<tr><th class="py-2 pl-3 pr-3 font-medium">分档统计（原始分数）</th><th class="py-2 pr-3 font-medium">月份数</th><th class="py-2 pr-3 font-medium">后 3 月均值</th><th class="py-2 pr-3 font-medium">后 6 月均值</th><th class="py-2 pr-3 font-medium">6 月下跌概率</th><th class="py-2 pr-3 font-medium">6 月最大回撤中位</th><th class="py-2 pr-3 font-medium">后 12 月均值</th></tr>' +
          '</thead><tbody class="divide-y divide-slate-100 dark:divide-slate-800/80">' +
          (bt.buckets || []).map(function (b) {
            return '<tr>' +
              '<td class="py-2 pl-3 pr-3 whitespace-nowrap">' + esc(b.label) + ' <span class="text-slate-400">' + esc(b.range) + '</span></td>' +
              '<td class="py-2 pr-3 tabular-nums">' + b.count + '</td>' +
              '<td class="py-2 pr-3 tabular-nums">' + pct((b.fwd3 || {}).avgPct) + '</td>' +
              '<td class="py-2 pr-3 tabular-nums">' + pct((b.fwd6 || {}).avgPct) + '</td>' +
              '<td class="py-2 pr-3 tabular-nums">' + ((b.fwd6 || {}).downProbPct === undefined ? '—' : b.fwd6.downProbPct + '%') + '</td>' +
              '<td class="py-2 pr-3 tabular-nums">' + ((b.fwd6 || {}).medianMaxDrawdownPct === undefined ? '—' : b.fwd6.medianMaxDrawdownPct + '%') + '</td>' +
              '<td class="py-2 pr-3 tabular-nums">' + pct((b.fwd12 || {}).avgPct) + '</td>' +
            '</tr>';
          }).join('') +
          '</tbody></table>' +
        '</div>' +
        '<div class="mt-4 grid grid-cols-1 md:grid-cols-2 gap-3 text-xs text-slate-600 dark:text-slate-300">' +
          '<div class="rounded-xl bg-slate-50 dark:bg-slate-900/60 border border-slate-200/70 dark:border-slate-800 p-3.5">' +
            '<div class="font-semibold text-slate-800 dark:text-slate-100 mb-1.5">局限与可能失效的情形</div>' +
            '<ul class="space-y-1.5 list-disc pl-4 leading-relaxed">' + (bt.meta.limitations || []).map(function (t) { return '<li>' + esc(t) + '</li>'; }).join('') + '</ul>' +
          '</div>' +
          '<div class="rounded-xl bg-slate-50 dark:bg-slate-900/60 border border-slate-200/70 dark:border-slate-800 p-3.5">' +
            '<div class="font-semibold text-slate-800 dark:text-slate-100 mb-1.5">数据口径与来源</div>' +
            '<p class="leading-relaxed">' + esc(bt.meta.source) + '</p>' +
            '<p class="mt-2 text-slate-400 dark:text-slate-500">回测脚本：etl/backtest.py · 输出 site/data/backtest.json · 每周随数据更新运行一次</p>' +
          '</div>' +
        '</div>' +
      '</div>';
    }
    if (s && s.rules) {
      var r = s.rules;
      html += '<div class="rounded-2xl bg-white dark:bg-card-dark border border-slate-200/90 dark:border-slate-800 p-5 sm:p-6 shadow-sm space-y-5">' +
        '<div><h2 class="text-lg font-bold text-slate-900 dark:text-white">完整规则（规则公开、可复核）</h2>' +
        '<p class="text-xs text-slate-500 dark:text-slate-400 mt-1">每个子信号只取 +1 / 0 / −1 三值；支柱分 = 子信号均值映射到 0–100；战术分 = 30% 周期 + 35% 趋势 + 35% 流动性与信用；估值单独展示。</p></div>' +
        ruleTable('① 趋势 Trend（35%）', r.trend) +
        ruleTable('② 周期 Cycle（30%）', r.cycle) +
        ruleTable('③ 流动性与信用 Risk（35%）', r.risk) +
        ruleTable('④ 估值 Valuation（单独展示，不计入战术分）', r.valuation) +
        '<div class="overflow-x-auto rounded-xl border border-slate-200/80 dark:border-slate-800">' +
          '<table class="w-full text-xs text-left text-slate-600 dark:text-slate-300"><thead class="bg-slate-50 dark:bg-slate-900/60 text-slate-500 dark:text-slate-400">' +
          '<tr><th class="py-2 pl-3 pr-3 font-medium">战术分</th><th class="py-2 pr-3 font-medium">档位</th><th class="py-2 pr-3 font-medium">相对你平时的股票仓位</th><th class="py-2 pr-3 font-medium">说明</th></tr></thead><tbody class="divide-y divide-slate-100 dark:divide-slate-800/80">' +
          (r.regimes || []).map(function (g) {
            return '<tr><td class="py-2 pl-3 pr-3 tabular-nums whitespace-nowrap">' + esc(g.range) + '</td><td class="py-2 pr-3 whitespace-nowrap">' + esc(g.emoji) + ' ' + esc(g.label) + '</td><td class="py-2 pr-3 tabular-nums whitespace-nowrap">' + esc(g.pos) + '</td><td class="py-2 pr-3">' + esc(g.oneLiner) + '</td></tr>';
          }).join('') + '</tbody></table></div>' +
        '<div class="grid grid-cols-1 lg:grid-cols-2 gap-4">' +
          '<div class="rounded-xl bg-slate-50 dark:bg-slate-900/60 border border-slate-200/70 dark:border-slate-800 p-4">' +
            '<div class="text-sm font-semibold text-slate-800 dark:text-slate-100 mb-2">防抖与确认规则</div>' +
            '<ul class="space-y-2 text-xs text-slate-600 dark:text-slate-300 list-disc pl-4 leading-relaxed">' + (r.hysteresis || []).map(function (t) { return '<li>' + esc(t) + '</li>'; }).join('') + '</ul>' +
          '</div>' +
          '<div class="rounded-xl bg-slate-50 dark:bg-slate-900/60 border border-slate-200/70 dark:border-slate-800 p-4">' +
            '<div class="text-sm font-semibold text-slate-800 dark:text-slate-100 mb-2">合规与措辞</div>' +
            '<ul class="space-y-2 text-xs text-slate-600 dark:text-slate-300 list-disc pl-4 leading-relaxed">' + (r.compliance || []).map(function (t) { return '<li>' + esc(t) + '</li>'; }).join('') + '</ul>' +
            '<p class="mt-3 text-[11px] text-slate-400 dark:text-slate-500 leading-relaxed">' + esc(s.meta.disclaimer || '') + '</p>' +
          '</div>' +
        '</div>' +
      '</div>';
    }
    el.innerHTML = html;
  }

  function metricCard(label, value, sub) {
    return '<div class="rounded-xl bg-slate-50 dark:bg-slate-900/60 border border-slate-200/70 dark:border-slate-800 p-3.5">' +
      '<div class="text-[11px] text-slate-500 dark:text-slate-400">' + esc(label) + '</div>' +
      '<div class="text-lg font-bold text-slate-900 dark:text-white tabular-nums mt-0.5">' + esc(value) + '</div>' +
      '<div class="text-[11px] text-slate-400 dark:text-slate-500">' + esc(sub) + '</div></div>';
  }

  function ruleTable(title, rows) {
    if (!rows || !rows.length) return '';
    return '<div>' +
      '<h3 class="text-sm font-semibold text-slate-800 dark:text-slate-100 mb-2">' + esc(title) + '</h3>' +
      '<div class="overflow-x-auto rounded-xl border border-slate-200/80 dark:border-slate-800">' +
      '<table class="w-full text-xs text-left text-slate-600 dark:text-slate-300"><thead class="bg-slate-50 dark:bg-slate-900/60 text-slate-500 dark:text-slate-400">' +
      '<tr><th class="py-2 pl-3 pr-3 font-medium">子信号</th><th class="py-2 pr-3 font-medium">数据</th><th class="py-2 pr-3 font-medium text-emerald-700 dark:text-emerald-400">+1</th><th class="py-2 pr-3 font-medium text-rose-700 dark:text-rose-400">−1</th></tr>' +
      '</thead><tbody class="divide-y divide-slate-100 dark:divide-slate-800/80">' +
      rows.map(function (x) {
        return '<tr><td class="py-2 pl-3 pr-3 font-medium text-slate-800 dark:text-slate-100 whitespace-nowrap">' + esc(x.name) + '</td>' +
          '<td class="py-2 pr-3">' + esc(x.data) + '</td>' +
          '<td class="py-2 pr-3">' + esc(x.up) + '</td>' +
          '<td class="py-2 pr-3">' + esc(x.down) + '</td></tr>';
      }).join('') + '</tbody></table></div></div>';
  }

  function generateCurveSVG(curve) {
    if (!curve || !curve.labels || !curve.labels.length) return '';
    var w = 760, h = 220, padL = 44, padR = 14, padT = 16, padB = 28;
    var sVals = curve.strategy || [], bVals = curve.buyHold || [];
    var all = sVals.concat(bVals);
    var min = Math.min.apply(null, all), max = Math.max.apply(null, all);
    var range = (max - min) || 1;
    min = Math.floor(min / 10) * 10;
    max = Math.ceil(max / 10) * 10;
    range = (max - min) || 1;
    var n = curve.labels.length;
    function xy(vals) {
      return vals.map(function (v, i) {
        var x = padL + (i / Math.max(1, n - 1)) * (w - padL - padR);
        var y = padT + (1 - (v - min) / range) * (h - padT - padB);
        return x.toFixed(1) + ',' + y.toFixed(1);
      }).join(' ');
    }
    var gridLines = [0, 0.25, 0.5, 0.75, 1].map(function (f) {
      var y = padT + f * (h - padT - padB);
      var v = max - f * range;
      return '<line x1="' + padL + '" y1="' + y.toFixed(1) + '" x2="' + (w - padR) + '" y2="' + y.toFixed(1) + '" stroke="currentColor" stroke-opacity="0.12" stroke-dasharray="3 3"></line>' +
        '<text x="' + (padL - 6) + '" y="' + (y + 3).toFixed(1) + '" text-anchor="end" font-size="9" fill="currentColor" opacity="0.45">' + v.toFixed(0) + '</text>';
    }).join('');
    var ticks = [0, Math.floor(n / 4), Math.floor(n / 2), Math.floor(n * 3 / 4), n - 1];
    var xLabels = ticks.map(function (i) {
      var x = padL + (i / Math.max(1, n - 1)) * (w - padL - padR);
      return '<text x="' + x.toFixed(1) + '" y="' + (h - 8) + '" text-anchor="' + (i === 0 ? 'start' : i === n - 1 ? 'end' : 'middle') + '" font-size="9" fill="currentColor" opacity="0.45">' + esc(curve.labels[i]) + '</text>';
    }).join('');
    return '<svg viewBox="0 0 ' + w + ' ' + h + '" class="w-full h-auto overflow-visible" role="img" aria-label="回测净值曲线">' +
      gridLines + xLabels +
      '<polyline fill="none" stroke="#94a3b8" stroke-width="1.6" stroke-dasharray="4 3" points="' + xy(bVals) + '"></polyline>' +
      '<polyline fill="none" stroke="#4f46e5" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" points="' + xy(sVals) + '"></polyline>' +
      '<g font-size="10" fill="currentColor" opacity="0.75">' +
        '<rect x="' + (w - 210) + '" y="6" width="10" height="3" fill="#4f46e5"></rect><text x="' + (w - 195) + '" y="12">规则策略</text>' +
        '<rect x="' + (w - 130) + '" y="6" width="10" height="3" fill="#94a3b8"></rect><text x="' + (w - 115) + '" y="12">一直持有标普 500</text>' +
      '</g>' +
    '</svg>';
  }

  // ==================== 4. 指标 / 证据卡片详情弹窗 ====================
  function buildItemBrief(item) {
    var win = item.percentileWindow || 20;
    var tag = isLive() ? '核实一手指标底稿' : '核实一手指标底稿 · 模拟演示';
    var lines = [
      '【' + tag + '】',
      '指标名称：' + item.name,
      '本期数值：' + item.value + '（边际变化：' + item.change + '）',
      '统计口径：' + item.caliber,
      (item.longRef ? '长期参照：' + item.longRef.label + '（' + item.longRef.basis + '，' + item.longRef.percentile + '% 分位）' : '历史分位：处于近' + win + '年 ' + item.percentile + '% 分位（' + item.statusText + '）'),
      '核心解读：' + item.summary,
      '官方来源：' + item.source + (item.sourceUrl ? '（' + item.sourceUrl + '）' : ''),
      '数据更新：' + updateLabel() + (isLive() ? '' : '（模拟数据）')
    ];
    if (item.trend3m) lines.splice(4, 0, '近 3 个月方向：' + item.trend3m.change);
    return lines.join('\n');
  }

  function buildCardBrief(c) {
    var lines = [
      '【决策雷达 · ' + (c.kind === 'signal' ? '子信号' : '参考指标') + '底稿' + (isLive() ? '' : ' · 模拟演示') + '】',
      '名称：' + c.name + '（' + (PILLAR_LABELS[c.pillar] || '') + '）',
      '本期读值：' + c.value,
      '方向标签：' + (c.directionLabel || '→ 平稳'),
      '对档位贡献：' + (c.contributionText || '参考'),
      (c.ruleUp ? '规则 +1：' + c.ruleUp + '；规则 −1：' + c.ruleDown : ''),
      '核心解读：' + (c.detail || c.summary || ''),
      '数据来源：' + (c.source || '') + (c.sourceUrl ? '（' + c.sourceUrl + '）' : ''),
      '数据更新：' + updateLabel() + (isLive() ? '' : '（模拟数据）')
    ];
    return lines.filter(function (x) { return x; }).join('\n');
  }

  function showDetail(f) {
    state.modalItem = f.raw || null;
    byId('modal-dot').className = 'w-2.5 h-2.5 rounded-full shrink-0 ' + f.dotCls;
    byId('modal-title').textContent = f.name;
    var src = byId('modal-source');
    src.textContent = f.source || '来源';
    if (f.sourceUrl) {
      src.href = f.sourceUrl;
      src.classList.remove('pointer-events-none');
      src.title = '打开官方来源核对原始数据';
    } else {
      src.removeAttribute('href');
      src.classList.add('pointer-events-none');
      src.title = '';
    }
    byId('modal-value').textContent = f.value;
    var changeEl = byId('modal-change');
    changeEl.textContent = f.changeLine || '';
    changeEl.className = 'text-sm font-semibold tabular-nums ' + (f.changeTone === 'good'
      ? 'text-emerald-600 dark:text-emerald-400'
      : f.changeTone === 'bad'
        ? 'text-rose-600 dark:text-rose-400'
        : 'text-slate-500 dark:text-slate-400');
    byId('modal-caliber').textContent = f.caliberLine || '';
    var badge = byId('modal-percentile-badge');
    badge.textContent = f.badgeText || '';
    badge.className = 'inline-block px-2.5 py-1 rounded-lg text-xs font-medium tabular-nums ' + f.badgeCls;

    var vals = f.series || [];
    var labels = f.labels || [];
    var rangeText = vals.length ? ('区间：' + fmtSeriesValue(Math.min.apply(null, vals), f.unit) + ' ~ ' + fmtSeriesValue(Math.max.apply(null, vals), f.unit)) : '';
    byId('modal-range-label').textContent = rangeText;
    var chartLabel = '近 ' + vals.length + ' 个月' + (isLive() ? '官方' : '模拟') + '走势';
    if (labels.length) chartLabel += '（' + labels[0] + ' → ' + labels[labels.length - 1] + '）';
    byId('modal-chart-label').textContent = chartLabel;
    byId('modal-chart-container').innerHTML = generateLargeChartSVG(vals, f.stroke, labels, f.unit);
    byId('modal-desc').textContent = f.desc || '';
    byId('modal-brief-text').textContent = f.briefText || '';

    var modal = byId('detail-modal');
    modal.classList.remove('hidden');
    modal.classList.add('flex');
  }

  function openDetailModal(itemId) {
    var item = findItem(itemId);
    if (!item) return;
    var sc = statusOf(item.status);
    var win = item.percentileWindow || 20;
    var badgeText = item.longRef
      ? '长期参照：' + item.longRef.label + '（BAA 利差 ' + item.longRef.percentile + '% 分位）'
      : '近' + win + '年 ' + item.percentile + '% 分位 · ' + item.statusText;
    showDetail({
      raw: item, name: item.name, value: item.value,
      changeLine: '环比/边际 ' + item.change, changeTone: item.changeTone,
      caliberLine: '口径与统计期：' + item.caliber + ' · 数据截至 ' + (item.asOf || '—'),
      badgeText: badgeText, badgeCls: sc.badge, dotCls: sc.dot, stroke: sc.stroke,
      series: item.series || [], labels: item.seriesLabels || [], unit: item.unit,
      desc: item.detail || item.summary || '', source: item.source, sourceUrl: item.sourceUrl,
      briefText: buildItemBrief(item)
    });
  }

  function openEvidenceModal(cardId) {
    var s = state.signal;
    if (!s || !s.evidence) return;
    var c = null;
    s.evidence.forEach(function (x) { if (x.id === cardId) c = x; });
    if (!c) return;
    var key = c.kind === 'signal'
      ? (c.contribution === 1 ? 'green' : c.contribution === -1 ? 'red' : 'yellow')
      : (c.directionTone === 'bad' ? 'red' : c.directionTone === 'good' ? 'green' : 'yellow');
    var sc = STATUS[key] || STATUS.yellow;
    var badgeText = c.kind === 'signal'
      ? '对档位贡献 ' + c.contributionText + ' · 方向 ' + (c.directionLabel || '')
      : '仅作参考 · 不计入战术分 · 方向 ' + (c.directionLabel || '');
    showDetail({
      raw: c, name: c.name, value: c.value,
      changeLine: c.change ? '环比/边际 ' + c.change : '方向 ' + (c.directionLabel || ''),
      changeTone: c.changeTone || (c.directionTone === 'bad' ? 'bad' : c.directionTone === 'good' ? 'good' : 'flat'),
      caliberLine: (c.kind === 'signal' ? '子信号口径：' : '参考指标口径：') + (c.unit ? '单位 ' + c.unit + ' · ' : '') + '数据更新 ' + updateLabel(),
      badgeText: badgeText, badgeCls: sc.badge, dotCls: sc.dot, stroke: sc.stroke,
      series: c.series || [], labels: c.labels || [], unit: c.unit || '',
      desc: c.detail || c.summary || '', source: c.source, sourceUrl: c.sourceUrl,
      briefText: buildCardBrief(c)
    });
  }

  function closeDetailModal() {
    var modal = byId('detail-modal');
    modal.classList.add('hidden');
    modal.classList.remove('flex');
  }

  // ==================== 5. 13F 机构异动（V2.0 · SEC EDGAR 实时抓取） ====================
  function instBook() {
    return (state.inst13f && state.inst13f.institutions) || {};
  }

  function instTypeBadge(t) {
    if (t === 'Call期权') return 'bg-indigo-50 text-indigo-700 dark:bg-indigo-500/15 dark:text-indigo-300';
    if (t === 'Put期权') return 'bg-purple-50 text-purple-700 dark:bg-purple-500/15 dark:text-purple-300';
    return 'bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-300';
  }

  function renderInstMeta() {
    var el = byId('inst-meta-label');
    if (!el) return;
    var meta = (state.inst13f && state.inst13f.meta) || {};
    if (!state.inst13f) { el.textContent = '来源：SEC EDGAR 13F-HR'; return; }
    var label = '报告期 ' + (meta.reportPeriod || '—') + ' · 申报截至 ' + (meta.filedThrough || '—') + ' · 更新于 ' + (meta.updatedLabel || '—');
    if (meta.failed && meta.failed.length) label += ' · 沿用旧值 ' + meta.failed.length + ' 家';
    el.textContent = label;
  }

  function renderInstTabs() {
    var inst = instBook();
    var keys = Object.keys(inst);
    if (!keys.length) { byId('inst-tabs').innerHTML = ''; return; }
    if (!state.inst || !inst[state.inst]) state.inst = keys[0];
    byId('inst-tabs').innerHTML = keys.map(function (key) {
      var active = state.inst === key;
      return '<button data-inst="' + esc(key) + '" class="inst-btn px-3.5 py-2 rounded-xl text-xs sm:text-sm font-medium transition-all inline-flex items-center gap-1.5 ' +
        (active
          ? 'bg-slate-900 text-white dark:bg-indigo-600 shadow-sm'
          : 'bg-white dark:bg-card-dark text-slate-700 dark:text-slate-300 border border-slate-200 dark:border-slate-800 hover:border-slate-300') +
        '">' + esc(inst[key].shortName || inst[key].name) +
        (inst[key].stale ? '<span class="w-1.5 h-1.5 rounded-full bg-amber-400" title="本次抓取失败，沿用上一期数据"></span>' : '') +
        '</button>';
    }).join('');
    renderInstMeta();
  }

  function instRow(it, opts) {
    opts = opts || {};
    var changeCls = opts.changeCls || 'text-emerald-600 dark:text-emerald-400';
    var ticker = it.ticker || '';
    var titleAttr = esc(it.issuer + ' · CUSIP ' + it.cusip);
    var main;
    var sub;
    if (ticker) {
      // 有股票代码时：代码为主（等宽加粗），公司名副标题展示（悬停可见 CUSIP）
      main = '<span class="font-mono text-sm font-bold text-slate-900 dark:text-white leading-none" title="' + titleAttr + '">' + esc(ticker) + '</span>';
      sub = '<div class="text-[11px] text-slate-500 dark:text-slate-400 mt-1 leading-snug">' + esc(it.issuer) + '</div>';
    } else {
      // 未映射到美股代码（私募、可转债等）：退回公司名 + CUSIP
      main = '<span class="text-xs font-semibold text-slate-800 dark:text-slate-100 leading-snug">' + esc(it.issuer) + '</span>';
      sub = '<div class="text-[10px] font-mono text-slate-400 dark:text-slate-500 mt-0.5">CUSIP ' + esc(it.cusip) + '</div>';
    }
    return '<div class="p-3 rounded-xl bg-slate-50 dark:bg-slate-900/60 border border-slate-100 dark:border-slate-800 flex items-start justify-between gap-2">' +
      '<div class="min-w-0">' +
      '<div class="flex items-center gap-1.5 flex-wrap">' + main +
      '<span class="text-[10px] px-1.5 py-0.5 rounded font-medium shrink-0 ' + instTypeBadge(it.type) + '">' + esc(it.type) + '</span>' +
      '</div>' + sub +
      '</div>' +
      '<div class="text-right tabular-nums shrink-0">' +
      '<div class="text-xs font-semibold ' + changeCls + '">' + esc(it.change) + '</div>' +
      '<div class="text-[11px] text-slate-400">' + esc(opts.note || ('占比 ' + it.weight)) + '</div>' +
      '</div></div>';
  }

  function listCard(title, dotCls, badgeCls, count, items, renderItem, emptyText) {
    return '<div class="rounded-2xl bg-white dark:bg-card-dark border border-slate-200/90 dark:border-slate-800 p-5 shadow-sm">' +
      '<div class="flex items-center justify-between mb-3.5 gap-2">' +
      '<span class="inline-flex items-center gap-1.5 text-sm font-semibold text-slate-900 dark:text-white"><span class="w-2 h-2 rounded-full ' + dotCls + '"></span>' + esc(title) + '</span>' +
      '<span class="text-[11px] px-2 py-0.5 rounded-full font-medium ' + badgeCls + ' whitespace-nowrap">' + esc(count) + '</span></div>' +
      '<div class="space-y-2.5">' +
      (items.length ? items.map(renderItem).join('') : '<div class="p-3 text-xs text-slate-400 dark:text-slate-500">' + esc(emptyText) + '</div>') +
      '</div></div>';
  }

  function renderInstitution(instKey) {
    var inst = instBook();
    var keys = Object.keys(inst);
    var data = inst[instKey] || inst[keys[0]];
    if (!data) {
      byId('inst-content-container').innerHTML =
        '<div class="rounded-2xl bg-white dark:bg-card-dark border border-slate-200/90 dark:border-slate-800 p-8 text-center text-sm text-slate-500">13F 数据尚未生成或加载失败：请通过本地服务器或线上地址访问，或运行 <code class="font-mono text-xs">python etl/fetch_13f.py</code> 后刷新。</div>';
      return;
    }
    state.inst = data.id;

    var aumChg = data.aumChangePct;
    var aumSub = (aumChg === null || aumChg === undefined)
      ? '较上季 —'
      : '较上季 ' + (aumChg >= 0 ? '+' : '') + Number(aumChg).toFixed(1) + '%';

    var moves = (data.topMoves || []).map(function (it) {
      return instRow(it, {
        changeCls: String(it.change).charAt(0) === '+' ? 'text-emerald-600 dark:text-emerald-400' : 'text-rose-600 dark:text-rose-400',
        note: '仓位 ' + it.weight
      });
    });

    var html = '<div class="rounded-2xl bg-white dark:bg-card-dark border border-slate-200/90 dark:border-slate-800 p-5 shadow-sm flex flex-col lg:flex-row lg:items-center justify-between gap-4">' +
      '<div class="min-w-0">' +
      '<div class="flex flex-wrap items-center gap-2">' +
      '<h3 class="text-base font-semibold text-slate-900 dark:text-white">' + esc(data.name) + '</h3>' +
      '<span class="text-[10px] font-mono px-1.5 py-0.5 rounded bg-slate-100 dark:bg-slate-800 text-slate-500 dark:text-slate-400">' + esc(data.quarter) + ' · 截至 ' + esc(data.reportDate) + '</span>' +
      (data.stale ? '<span class="text-[10px] px-1.5 py-0.5 rounded bg-amber-50 text-amber-700 dark:bg-amber-500/15 dark:text-amber-300">沿用上期</span>' : '') +
      '</div>' +
      '<p class="text-xs text-slate-500 dark:text-slate-400 mt-1.5 leading-relaxed">' + esc(data.summary) + '</p>' +
      '<div class="flex flex-wrap items-center gap-x-2.5 gap-y-1 mt-2 text-[11px] text-slate-400 dark:text-slate-500 tabular-nums">' +
      '<span>持仓 ' + Number(data.holdingsCount || 0).toLocaleString('en-US') + ' 项</span><span>·</span>' +
      '<span>申报日 ' + esc(data.filedDate || '—') + '（' + esc(data.filingForm || '13F-HR') + '）</span><span>·</span>' +
      '<a href="' + esc(data.sourceUrl || '#') + '" target="_blank" rel="noopener noreferrer" class="text-indigo-600 dark:text-indigo-400 hover:underline">SEC 原始申报 ↗</a>' +
      '</div></div>' +
      '<div class="shrink-0 sm:text-right">' +
      '<div class="text-[11px] text-slate-400">披露美股多头总市值（含期权）</div>' +
      '<div class="text-2xl font-bold tabular-nums text-slate-900 dark:text-white">' + esc(data.aum) + '</div>' +
      '<div class="text-[11px] text-slate-500 dark:text-slate-400 tabular-nums mt-0.5">' + esc(aumSub) + '</div>' +
      '</div></div>';

    html += '<div class="grid grid-cols-1 lg:grid-cols-3 gap-4 items-start">' +
      listCard('新建仓 (New)', 'bg-emerald-500', 'bg-emerald-50 text-emerald-700 dark:bg-emerald-500/15 dark:text-emerald-300',
        (data.newCount !== undefined ? data.newCount : (data.newBuys || []).length) + ' 笔',
        data.newBuys || [], function (it) { return instRow(it); }, '本季无新建仓') +
      listCard('清仓 (Sold Out)', 'bg-rose-500', 'bg-rose-50 text-rose-700 dark:bg-rose-500/15 dark:text-rose-300',
        (data.exitCount !== undefined ? data.exitCount : (data.exits || []).length) + ' 笔',
        data.exits || [], function (it) { return instRow(it, { changeCls: 'text-rose-600 dark:text-rose-400', note: '上季占比 ' + it.weight }); }, '本季无清仓') +
      listCard('大幅加减仓 Top 5', 'bg-indigo-500', 'bg-slate-100 text-slate-500 dark:bg-slate-800 dark:text-slate-400',
        '按股数变动',
        data.topMoves || [], function (it, i) { return moves[i]; }, '本季无符合条件的调仓') +
      '</div>';

    var tops = data.topHoldings || [];
    if (tops.length) {
      var topSum = tops.reduce(function (acc, it) { return acc + (Number(it.weightPct) || 0); }, 0);
      html += '<div class="rounded-2xl bg-white dark:bg-card-dark border border-slate-200/90 dark:border-slate-800 p-5 shadow-sm">' +
        '<div class="flex flex-wrap items-center justify-between gap-2 mb-3.5">' +
        '<span class="inline-flex items-center gap-1.5 text-sm font-semibold text-slate-900 dark:text-white"><span class="w-2 h-2 rounded-full bg-indigo-500"></span>前五大重仓（' + esc(data.quarter) + '）</span>' +
        '<span class="text-[11px] text-slate-400 tabular-nums">按季末市值排序 · 合计占组合 ' + topSum.toFixed(1) + '%</span></div>' +
        '<div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">' +
        tops.map(function (it) {
          var tickerHtml = it.ticker
            ? '<span class="font-mono text-sm font-bold text-slate-900 dark:text-white leading-none" title="' + esc(it.issuer + ' · CUSIP ' + it.cusip) + '">' + esc(it.ticker) + '</span>'
            : '';
          var nameCls = it.ticker ? 'text-[11px] text-slate-500 dark:text-slate-400 truncate' : 'text-xs font-semibold text-slate-800 dark:text-slate-100';
          return '<div class="p-3 rounded-xl bg-slate-50 dark:bg-slate-900/60 border border-slate-100 dark:border-slate-800">' +
            '<div class="flex items-center justify-between text-[10px] text-slate-400 font-mono"><span>#' + esc(it.rank) + '</span><span>' + esc(it.valueLabel) + '</span></div>' +
            '<div class="mt-1.5 flex items-baseline gap-1.5 min-w-0">' + tickerHtml +
            '<span class="' + nameCls + ' leading-snug">' + esc(it.issuer) + '</span></div>' +
            '<div class="mt-2 flex items-center justify-between gap-2">' +
            '<span class="text-[10px] px-1.5 py-0.5 rounded font-medium ' + instTypeBadge(it.type) + '">' + esc(it.type) + '</span>' +
            '<span class="text-base font-bold tabular-nums text-slate-900 dark:text-white">' + esc(it.weight) + '</span>' +
            '</div></div>';
        }).join('') +
        '</div></div>';
    }

    byId('inst-content-container').innerHTML = html;
    renderInstTabs();
  }

  // ==================== 6. AI 产业链图谱（V3.0 · 结构化静态数据） ====================
  function renderAiChain() {
    var nodes = extras.aiChain || [];
    var meta = extras.aiMeta || {};
    if (byId('ai-title') && meta.title) byId('ai-title').textContent = meta.title;
    if (byId('ai-subtitle') && meta.subtitle) byId('ai-subtitle').textContent = meta.subtitle;
    if (byId('ai-meta-badge')) byId('ai-meta-badge').textContent = meta.badge || 'V3.0 · 结构化静态维护';
    if (byId('ai-meta-note')) {
      byId('ai-meta-note').textContent = [meta.note || '', meta.updatedLabel ? '数据维护：' + meta.updatedLabel : ''].filter(Boolean).join(' · ');
    }
    if (!nodes.length) {
      byId('ai-detail-panel').innerHTML = '<div class="text-sm text-slate-500 p-4">AI 产业链数据未加载</div>';
      return;
    }
    var active = nodes.filter(function (n) { return n.id === state.aiNode; })[0] || nodes[0];
    state.aiNode = active.id;

    byId('ai-nodes-container').innerHTML = nodes.map(function (node) {
      var sel = node.id === state.aiNode;
      return '<button data-ai-node="' + esc(node.id) + '" class="text-left p-3.5 rounded-xl border transition-all duration-200 flex flex-col justify-between ' +
        (sel
          ? 'bg-slate-900 text-white border-slate-900 dark:bg-indigo-600 dark:border-indigo-500 shadow-md ring-2 ring-indigo-500/30'
          : 'bg-slate-50/80 dark:bg-slate-900/60 text-slate-800 dark:text-slate-200 border-slate-200 dark:border-slate-800 hover:border-indigo-300 dark:hover:border-indigo-500/50') + '">' +
        '<div class="flex items-center justify-between w-full mb-2">' +
        '<span class="font-mono text-[11px] font-bold ' + (sel ? 'text-indigo-300 dark:text-indigo-200' : 'text-slate-400') + '">STEP ' + esc(node.step) + '</span>' +
        '<span class="text-[10px] px-1.5 py-0.5 rounded ' + (sel ? 'bg-white/15 text-white' : 'bg-white dark:bg-slate-800 text-slate-500 dark:text-slate-400') + '">' + esc(node.tag) + '</span></div>' +
        '<div class="font-semibold text-sm leading-snug">' + esc(node.name) + '</div></button>';
    }).join('');

    var metricsHtml = (active.metrics || []).map(function (m) {
      var mm = (typeof m === 'string') ? { name: m, detail: '', frequency: '', source: '' } : m;
      return '<div class="p-3 rounded-xl bg-slate-50 dark:bg-slate-900/60 border border-slate-100 dark:border-slate-800">' +
        '<div class="flex items-start justify-between gap-2">' +
        '<div class="flex items-start gap-2 min-w-0"><span class="w-1.5 h-1.5 rounded-full bg-indigo-500 mt-1.5 shrink-0"></span>' +
        '<div class="text-xs font-semibold text-slate-800 dark:text-slate-100 leading-snug">' + esc(mm.name) + '</div></div>' +
        (mm.frequency ? '<span class="text-[10px] px-1.5 py-0.5 rounded bg-white dark:bg-slate-800 text-slate-500 dark:text-slate-400 border border-slate-200/70 dark:border-slate-700 whitespace-nowrap shrink-0">' + esc(mm.frequency) + '</span>' : '') +
        '</div>' +
        (mm.detail ? '<p class="mt-1.5 ml-3.5 text-[11px] text-slate-500 dark:text-slate-400 leading-relaxed">' + esc(mm.detail) + '</p>' : '') +
        (mm.source ? '<div class="mt-1.5 ml-3.5 text-[10px] text-slate-400 dark:text-slate-500">来源：' + esc(mm.source) + '</div>' : '') +
        '</div>';
    }).join('');

    var tickersHtml = (active.tickers || []).map(function (t) {
      var tt = (typeof t === 'string') ? { symbol: t, name: '', role: '' } : t;
      return '<div class="p-3 rounded-xl bg-slate-50 dark:bg-slate-900/60 border border-slate-100 dark:border-slate-800">' +
        '<div class="flex items-center justify-between gap-2">' +
        '<span class="font-mono text-xs font-bold text-slate-900 dark:text-white">' + esc(tt.symbol) + '</span>' +
        (tt.name ? '<span class="text-[11px] text-slate-500 dark:text-slate-400 truncate">' + esc(tt.name) + '</span>' : '') +
        '</div>' +
        (tt.role ? '<div class="mt-1 text-[11px] text-slate-500 dark:text-slate-400 leading-relaxed">' + esc(tt.role) + '</div>' : '') +
        '</div>';
    }).join('');

    var watchArr = active.watch || [];
    var watchHtml = watchArr.length
      ? '<div class="mt-5 rounded-xl bg-indigo-50/60 dark:bg-indigo-950/30 border border-indigo-100 dark:border-indigo-900/50 p-4">' +
        '<div class="text-xs font-semibold text-indigo-800 dark:text-indigo-300 mb-2">关键验证信号</div>' +
        '<ul class="grid grid-cols-1 md:grid-cols-2 gap-2">' + watchArr.map(function (w) {
          return '<li class="flex items-start gap-2 text-xs text-slate-700 dark:text-slate-300 leading-relaxed"><span class="w-1.5 h-1.5 rounded-full bg-indigo-500 mt-1.5 shrink-0"></span><span>' + esc(w) + '</span></li>';
        }).join('') + '</ul></div>'
      : '';

    byId('ai-detail-panel').innerHTML =
      '<div class="flex flex-wrap items-center justify-between gap-2 pb-4 border-b border-slate-100 dark:border-slate-800">' +
      '<div class="flex items-center gap-2.5">' +
      '<span class="px-2.5 py-1 rounded-lg bg-indigo-50 dark:bg-indigo-500/15 text-indigo-700 dark:text-indigo-300 font-mono text-xs font-bold">环节 ' + esc(active.step) + '</span>' +
      '<h3 class="text-lg font-bold text-slate-900 dark:text-white">' + esc(active.name) + '</h3></div>' +
      '<span class="text-xs font-medium px-3 py-1 rounded-full bg-amber-50 dark:bg-amber-500/15 text-amber-700 dark:text-amber-300">' + esc(active.tag) + '</span></div>' +
      (active.thesis ? '<p class="mt-4 text-sm text-slate-600 dark:text-slate-300 leading-relaxed">' + esc(active.thesis) + '</p>' : '') +
      '<div class="grid grid-cols-1 lg:grid-cols-12 gap-6 mt-5">' +
      '<div class="lg:col-span-3 space-y-2"><div class="text-xs font-semibold uppercase tracking-wider text-slate-400">核心瓶颈与定价权</div>' +
      '<p class="text-sm text-slate-700 dark:text-slate-300 leading-relaxed">' + esc(active.bottleneck) + '</p></div>' +
      '<div class="lg:col-span-5 space-y-2.5"><div class="text-xs font-semibold uppercase tracking-wider text-slate-400">最该盯的追踪指标</div>' +
      '<div class="space-y-2.5">' + metricsHtml + '</div></div>' +
      '<div class="lg:col-span-4 space-y-2.5"><div class="text-xs font-semibold uppercase tracking-wider text-slate-400">代表观察标的</div>' +
      '<div class="space-y-2">' + tickersHtml + '</div></div></div>' + watchHtml;
  }

  // ==================== 7. 导出卡片与每日底稿 ====================
  function coreExportItems() {
    var preferred = ['pce', 'fedfunds', 'dgs10', 'hyoas', 'cape', 'erp'];
    var picked = [];
    preferred.forEach(function (id) {
      var it = findItem(id);
      if (it) picked.push(it);
    });
    if (picked.length < 6) {
      allItems().forEach(function (it) {
        if (picked.length < 6 && picked.indexOf(it) === -1) picked.push(it);
      });
    }
    return picked.slice(0, 6);
  }

  function renderExportPreview() {
    byId('export-date').textContent = updateLabel();
    byId('export-mode-note').textContent = isLive() ? '官方数据已核验' : '模拟演示数据';
    byId('export-mode-note').className = (isLive() ? 'text-emerald-400/90' : 'text-amber-400/90') + ' mt-0.5';

    var s = state.signal;
    var concl = byId('export-conclusion');
    if (concl) {
      if (s) {
        var delta = s.scoreChange;
        var dTxt = (delta === null || delta === undefined) ? '' : (delta === 0 ? '持平' : (delta > 0 ? '↑ +' : '↓ ') + delta);
        var trig = (s.triggers || []).filter(function (t) { return !t.met; }).slice(0, 2).map(function (t) {
          return (t.direction === 'down' ? '⬇ ' : '⬆ ') + t.label + '（' + t.distance + '）';
        });
        concl.innerHTML =
          '<div class="flex flex-wrap items-end justify-between gap-2">' +
            '<div class="flex flex-wrap items-baseline gap-2">' +
              '<span class="text-2xl font-extrabold" style="color:' + (REGIME_HEX[s.regime.key] || '#fff') + '">' + s.regime.emoji + ' ' + esc(s.regime.label) + '</span>' +
              '<span class="text-base font-bold text-white tabular-nums">战术分 ' + s.score + ' / 100</span>' +
              (s.prevWeekScore === null || s.prevWeekScore === undefined ? '' : '<span class="text-[11px] text-slate-400 tabular-nums">上周 ' + s.prevWeekScore + ' · ' + dTxt + '</span>') +
            '</div>' +
            '<span class="text-[11px] px-2 py-0.5 rounded-full bg-white/10 text-slate-200">相对你平时的股票仓位 ' + esc(s.regime.pos) + '</span>' +
          '</div>' +
          (function () {
            var n = s.narrative || { bearish: '', bullish: '', conclusion: s.oneLiner || '' };
            return '<div class="mt-2 space-y-1">' +
              (n.bearish ? '<p class="text-xs text-slate-200 leading-snug"><span class="text-rose-300 font-bold mr-1">利空</span>' + esc(n.bearish) + '</p>' : '') +
              (n.bullish ? '<p class="text-xs text-slate-200 leading-snug"><span class="text-emerald-300 font-bold mr-1">利多</span>' + esc(n.bullish) + '</p>' : '') +
              '<p class="text-sm font-semibold text-white leading-snug"><span class="text-indigo-300 font-bold mr-1">结论</span>' + esc(n.conclusion) + '</p>' +
            '</div>';
          })() +
          '<div class="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-[11px] text-slate-300">' +
            '<span>长期水位：' + esc(s.valuation.waterLabel) + '</span>' +
            '<span>估值只限仓位上限、不参与择时</span>' +
            '<span>象限：' + esc(s.quadrant.shortLabel || s.quadrant.label.split('（')[0]) + '</span>' +
            '<span>下次确认：' + esc(s.meta.nextConfirmLabel || '—') + '</span>' +
          '</div>' +
          (trig.length ? '<div class="mt-2 pt-2 border-t border-white/10 text-[11px] text-slate-300 leading-relaxed">下一步看什么：' + esc(trig.join('；')) + '</div>' : '');
      } else {
        concl.innerHTML = '';
      }
    }

    byId('export-overview-tags').innerHTML = (state.macro.overview || []).map(function (o) {
      var cls = EXPORT_OVERVIEW[o.status] || EXPORT_OVERVIEW.green;
      return '<span class="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg ' + cls + ' text-[11px] tabular-nums">' +
        '<span class="w-1.5 h-1.5 rounded-full bg-white/80"></span>' + esc(o.label) + '</span>';
    }).join('');

    byId('export-metrics-grid').innerHTML = coreExportItems().map(function (item) {
      var sc = statusOf(item.status);
      var win = item.percentileWindow || 20;
      var note = item.longRef
        ? '长期参照：' + item.longRef.label + '（BAA ' + item.longRef.percentile + '% 分位）'
        : '近' + win + '年 ' + item.percentile + '% 分位 · ' + esc(String(item.statusText || '').split(' · ')[0]);
      return '<div class="rounded-xl bg-white/5 border border-white/10 p-3">' +
        '<div class="flex items-center justify-between text-[11px] text-slate-300">' +
        '<span class="truncate">' + esc(item.name) + '</span>' +
        '<span class="w-1.5 h-1.5 rounded-full ' + sc.dot + ' shrink-0"></span></div>' +
        '<div class="mt-1.5 flex items-baseline gap-1.5 tabular-nums">' +
        '<span class="text-lg font-bold text-white">' + esc(item.value) + '</span>' +
        '<span class="text-[11px] text-slate-400">' + esc(item.change) + '</span></div>' +
        '<div class="mt-1 text-[10px] text-slate-400 tabular-nums">' + note + '</div></div>';
    }).join('');
    byId('export-watermark-preview').textContent = state.watermark || DEFAULT_WATERMARK;
  }

  function buildDailyBriefFromMacro() {
    var s = state.signal;
    var lines = [];
    if (s) {
      lines.push('【MacroRadar 决策雷达 · 核实底稿】' + (isLive() ? '' : '（模拟演示）'));
      lines.push('更新时间：' + updateLabel() + ' · 下次档位确认：' + (s.meta.nextConfirmLabel || '—'));
      lines.push('');
      lines.push('本周档位：' + s.regime.emoji + ' ' + s.regime.label + ' ｜ 战术分 ' + s.score + ' / 100' +
        (s.prevWeekScore === null || s.prevWeekScore === undefined ? '' : '（上周 ' + s.prevWeekScore + '）'));
      var nf = s.narrative || { bearish: '', bullish: '', conclusion: s.oneLiner || '' };
      lines.push('利空：' + nf.bearish);
      lines.push('利多：' + nf.bullish);
      lines.push('结论：' + nf.conclusion);
      lines.push('相对仓位：你平时股票仓位的 ' + s.regime.pos);
      lines.push('长期水位：' + s.valuation.waterLabel);
      lines.push('规则：估值只限制仓位上限，不参与择时（不计入战术分）。');
      lines.push('增长 × 通胀象限：' + s.quadrant.label);
      lines.push('');
      (s.pillars || []).forEach(function (p) {
        lines.push('- ' + p.name + ' ' + p.score + (p.weight ? '（权重 ' + p.weight + '%）' : '（不计分）') + '：' + p.reason);
      });
      lines.push('');
      lines.push('本周变化：' + (!s.changes || !s.changes.length ? '无变化' : s.changes.map(function (c) { return c.text; }).join('；')));
      lines.push('');
      lines.push('触发条件：');
      (s.triggers || []).forEach(function (t) {
        lines.push((t.met ? '✔' : '·') + ' [' + t.target + '] ' + t.label + ' —— ' + t.current + '，' + t.distance);
      });
      lines.push('');
    } else {
      lines.push('【MacroRadar 每日宏观核实底稿】' + (isLive() ? '' : '（模拟演示）'));
      lines.push('更新时间：' + updateLabel());
      lines.push('综合温度：' + (state.macro.overview || []).map(function (o) { return o.label; }).join(' | '));
    }
    lines.push('');
    lines.push('核心指标速览：');
    var idx = 1;
    allItems().forEach(function (it) {
      lines.push(idx + '. ' + it.name + '：' + it.value + '（' + it.change + '，' + it.caliber + '，' +
        (it.longRef ? '长期参照 ' + it.longRef.label + '（BAA ' + it.longRef.percentile + '% 分位）' : '近' + (it.percentileWindow || 20) + '年 ' + it.percentile + '% 分位') +
        '，来源：' + it.source + '）');
      idx++;
    });
    lines.push('');
    lines.push('免责声明：' + ((state.macro.meta && state.macro.meta.disclaimer) || '本底稿仅整理公开官方数据，不构成投资建议。'));
    return lines.join('\n');
  }

  function openExportModal() {
    renderExportPreview();
    var modal = byId('export-modal');
    modal.classList.remove('hidden');
    modal.classList.add('flex');
  }

  function closeExportModal() {
    var modal = byId('export-modal');
    modal.classList.add('hidden');
    modal.classList.remove('flex');
  }

  function setExportRatio(ratio) {
    state.exportRatio = ratio;
    var canvas = byId('export-card-canvas');
    var grid = byId('export-metrics-grid');
    var btn16 = byId('ratio-btn-16-9');
    var btn34 = byId('ratio-btn-3-4');
    var activeCls = 'px-3 py-1.5 rounded-lg text-xs font-medium bg-slate-900 text-white dark:bg-indigo-600 transition-all';
    var idleCls = 'px-3 py-1.5 rounded-lg text-xs font-medium bg-white dark:bg-slate-800 text-slate-600 dark:text-slate-300 border border-slate-200 dark:border-slate-700 transition-all';
    if (ratio === '16:9') {
      canvas.className = 'w-full max-w-[680px] rounded-2xl bg-gradient-to-br from-slate-900 via-[#0F172A] to-slate-900 text-white p-6 shadow-xl border border-slate-700/80 flex flex-col justify-between transition-all duration-300';
      grid.className = 'grid grid-cols-2 sm:grid-cols-3 gap-3 my-2';
      btn16.className = activeCls;
      btn34.className = idleCls;
    } else {
      canvas.className = 'w-full max-w-[390px] min-h-[520px] rounded-2xl bg-gradient-to-br from-slate-900 via-[#0F172A] to-slate-900 text-white p-6 shadow-xl border border-slate-700/80 flex flex-col justify-between transition-all duration-300';
      grid.className = 'grid grid-cols-2 gap-3 my-3';
      btn34.className = activeCls;
      btn16.className = idleCls;
    }
  }

  function downloadExportPng() {
    var el = byId('export-card-canvas');
    var btn = byId('export-download-btn');
    var label = byId('export-download-label');
    if (!window.modernScreenshot || typeof window.modernScreenshot.domToPng !== 'function') {
      showToast('导出组件未加载，请刷新页面重试');
      return;
    }
    if (btn.dataset.busy === '1') return;
    btn.dataset.busy = '1';
    label.textContent = '生成中…';
    btn.classList.add('opacity-70');

    window.modernScreenshot.domToPng(el, { scale: 2 }).then(function (dataUrl) {
      var a = document.createElement('a');
      var datePart = String(updateLabel()).slice(0, 10) || 'today';
      a.href = dataUrl;
      a.download = 'MacroRadar_' + datePart + '_' + state.exportRatio.replace(':', 'x') + '.png';
      document.body.appendChild(a);
      a.click();
      a.remove();
      showToast('已导出高清 PNG：MacroRadar_' + datePart + '_' + state.exportRatio.replace(':', 'x') + '.png');
    }).catch(function () {
      showToast('导出失败，请更换浏览器或稍后重试');
    }).then(function () {
      btn.dataset.busy = '0';
      label.textContent = '导出高清 PNG';
      btn.classList.remove('opacity-70');
    });
  }

  // ==================== 8. 主题 / Tab / 剪贴板 / Toast ====================
  function initTheme() {
    var saved = '';
    try { saved = localStorage.getItem('mr-theme') || ''; } catch (e) { saved = ''; }
    setTheme(saved === 'dark' ? 'dark' : 'light', false);
  }

  function setTheme(theme, persist) {
    document.documentElement.classList.toggle('dark', theme === 'dark');
    if (persist !== false) {
      try { localStorage.setItem('mr-theme', theme); } catch (e) { /* ignore */ }
    }
  }

  function toggleTheme() {
    var isDark = document.documentElement.classList.contains('dark');
    setTheme(isDark ? 'light' : 'dark');
  }

  function switchMainTab(tabName) {
    ['macro', 'method', 'about', '13f', 'ai'].forEach(function (t) {
      var view = byId('view-' + t);
      var btn = byId('tab-btn-' + t);
      if (!view || !btn) return;
      if (t === tabName) {
        view.classList.remove('hidden');
        btn.className = 'main-tab-btn flex-1 lg:flex-none whitespace-nowrap px-3.5 py-1.5 rounded-lg text-xs sm:text-sm font-medium transition-all bg-white dark:bg-slate-900 text-slate-900 dark:text-white shadow-sm';
      } else {
        view.classList.add('hidden');
        btn.className = 'main-tab-btn flex-1 lg:flex-none whitespace-nowrap px-3.5 py-1.5 rounded-lg text-xs sm:text-sm font-medium transition-all text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white';
      }
    });
    state.tab = tabName;
  }

  function copyText(text, message) {
    function fallback() {
      var textarea = document.createElement('textarea');
      textarea.value = text;
      textarea.style.position = 'fixed';
      textarea.style.opacity = '0';
      document.body.appendChild(textarea);
      textarea.select();
      var ok = false;
      try { ok = document.execCommand('copy'); } catch (e) { ok = false; }
      document.body.removeChild(textarea);
      showToast(ok ? message : '复制失败，请手动选中复制');
    }
    if (navigator.clipboard && window.isSecureContext) {
      navigator.clipboard.writeText(text).then(function () { showToast(message); }, fallback);
    } else {
      fallback();
    }
  }

  var toastTimer = null;
  function showToast(msg) {
    var toast = byId('toast');
    byId('toast-msg').textContent = msg;
    toast.classList.remove('opacity-0', 'translate-y-2');
    toast.classList.add('opacity-100', 'translate-y-0');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function () {
      toast.classList.add('opacity-0', 'translate-y-2');
      toast.classList.remove('opacity-100', 'translate-y-0');
    }, 2600);
  }

  // ==================== 9. 事件绑定 ====================
  function bindStaticEvents() {
    byId('theme-toggle').addEventListener('click', toggleTheme);
    byId('open-export-btn').addEventListener('click', openExportModal);

    Array.prototype.forEach.call(document.querySelectorAll('[data-tab]'), function (btn) {
      btn.addEventListener('click', function () { switchMainTab(btn.dataset.tab); });
    });

    byId('evidence-pills').addEventListener('click', function (e) {
      var btn = e.target.closest('[data-evidence-pillar]');
      if (!btn) return;
      state.evidencePillar = btn.dataset.evidencePillar;
      renderEvidencePills();
      renderEvidence();
    });

    byId('macro-sections-container').addEventListener('click', function (e) {
      var refCard = e.target.closest('[data-item-id]');
      if (refCard) { openDetailModal(refCard.dataset.itemId); return; }
      var sigCard = e.target.closest('[data-evidence-id]');
      if (sigCard) openEvidenceModal(sigCard.dataset.evidenceId);
    });

    byId('decision-pillars').addEventListener('click', function (e) {
      var btn = e.target.closest('[data-pillar-jump]');
      if (!btn) return;
      state.evidencePillar = btn.dataset.pillarJump;
      renderEvidencePills();
      renderEvidence();
      var det = byId('evidence-details');
      if (det) det.open = true;
      var target = byId('evidence-details');
      if (target && target.scrollIntoView) target.scrollIntoView({ behavior: 'smooth', block: 'start' });
    });

    byId('decision-advice').addEventListener('click', function (e) {
      var btn = e.target.closest('[data-advice-idx]');
      if (btn) openAdviceModal(Number(btn.dataset.adviceIdx));
    });

    document.addEventListener('click', function (e) {
      var goAbout = e.target.closest('[data-goto-about]');
      if (goAbout) { switchMainTab('about'); window.scrollTo({ top: 0, behavior: 'smooth' }); return; }
      var goMethod = e.target.closest('[data-goto-method]');
      if (goMethod) { switchMainTab('method'); window.scrollTo({ top: 0, behavior: 'smooth' }); return; }
      var social = e.target.closest('[data-copy-social-post]');
      if (social) { copyText(state.socialPost || '本周短文尚未生成', '已复制本周短文，可直接发公众号 / 小红书 / X'); }
    });

    byId('inst-tabs').addEventListener('click', function (e) {
      var btn = e.target.closest('[data-inst]');
      if (btn) renderInstitution(btn.dataset.inst);
    });

    byId('ai-nodes-container').addEventListener('click', function (e) {
      var btn = e.target.closest('[data-ai-node]');
      if (btn) {
        state.aiNode = btn.dataset.aiNode;
        renderAiChain();
      }
    });

    byId('copy-item-brief-btn').addEventListener('click', function () {
      var text = byId('modal-brief-text').textContent;
      copyText(text, '已复制该指标核实底稿，可直接粘贴喂给 AI');
    });

    byId('copy-daily-brief-btn').addEventListener('click', function () {
      var text = state.briefText || buildDailyBriefFromMacro();
      copyText(text, '已复制 daily_brief.txt 核实底稿，可直接喂给 AI 写帖');
    });

    byId('export-download-btn').addEventListener('click', downloadExportPng);

    Array.prototype.forEach.call(document.querySelectorAll('[data-ratio]'), function (btn) {
      btn.addEventListener('click', function () { setExportRatio(btn.dataset.ratio); });
    });

    byId('watermark-input').addEventListener('input', function (e) {
      state.watermark = e.target.value || DEFAULT_WATERMARK;
      byId('export-watermark-preview').textContent = state.watermark;
      try { localStorage.setItem('mr-watermark', state.watermark); } catch (err) { /* ignore */ }
    });

    Array.prototype.forEach.call(document.querySelectorAll('[data-close-modal]'), function (btn) {
      btn.addEventListener('click', function () {
        if (btn.dataset.closeModal === 'detail') closeDetailModal();
        else if (btn.dataset.closeModal === 'advice') closeAdviceModal();
        else closeExportModal();
      });
    });

    byId('detail-modal').addEventListener('click', function (e) {
      if (e.target.id === 'detail-modal') closeDetailModal();
    });
    byId('export-modal').addEventListener('click', function (e) {
      if (e.target.id === 'export-modal') closeExportModal();
    });
    byId('advice-modal').addEventListener('click', function (e) {
      if (e.target.id === 'advice-modal') closeAdviceModal();
    });
    document.addEventListener('keydown', function (e) {
      if (e.key === 'Escape') { closeDetailModal(); closeExportModal(); closeAdviceModal(); }
    });

    try {
      var savedWm = localStorage.getItem('mr-watermark');
      // 忽略早期模板占位水印（@你的投资专栏 / macroradar.io），统一回落到 site-config.js 的真实账号名
      if (savedWm && savedWm.indexOf('你的投资专栏') === -1 && savedWm.indexOf('macroradar.io') === -1) {
        state.watermark = savedWm;
        byId('watermark-input').value = savedWm;
        byId('export-watermark-preview').textContent = savedWm;
      }
    } catch (e) { /* ignore */ }
    byId('watermark-input').value = state.watermark || DEFAULT_WATERMARK;
    byId('export-watermark-preview').textContent = state.watermark || DEFAULT_WATERMARK;
  }

  // ==================== 10. 数据加载与启动 ====================
  async function loadMacroData() {
    var fallback = (boot && boot.macro) || null;
    try {
      var res = await fetch('data/macro.json', { cache: 'no-store' });
      if (!res.ok) throw new Error('HTTP ' + res.status);
      var data = await res.json();
      if (!data || !Array.isArray(data.sections) || !data.sections.length) throw new Error('数据格式异常');
      return data;
    } catch (err) {
      return fallback;
    }
  }

  async function loadBriefText() {
    try {
      var res = await fetch('data/daily_brief.txt', { cache: 'no-store' });
      if (!res.ok) throw new Error('HTTP ' + res.status);
      var txt = await res.text();
      if (txt && txt.trim()) return txt;
    } catch (err) { /* fallthrough */ }
    return buildDailyBriefFromMacro();
  }

  async function load13fData() {
    try {
      var res = await fetch('data/13f.json', { cache: 'no-store' });
      if (!res.ok) throw new Error('HTTP ' + res.status);
      var data = await res.json();
      if (!data || !data.institutions || !Object.keys(data.institutions).length) throw new Error('数据格式异常');
      return data;
    } catch (err) {
      return null;
    }
  }

  async function loadJsonData(url, validate) {
    try {
      var res = await fetch(url, { cache: 'no-store' });
      if (!res.ok) throw new Error('HTTP ' + res.status);
      var data = await res.json();
      if (!validate(data)) throw new Error('数据格式异常');
      return data;
    } catch (err) {
      return null;
    }
  }

  async function loadTextData(url) {
    try {
      var res = await fetch(url, { cache: 'no-store' });
      if (!res.ok) throw new Error('HTTP ' + res.status);
      return await res.text();
    } catch (err) {
      return '';
    }
  }

  function renderAll() {
    renderBanner();
    renderDecision();
    renderMethod();
    renderAbout();
    renderFollow();
    renderInstTabs();
    renderInstitution(state.inst || Object.keys(instBook())[0]);
    renderAiChain();

    var hash = String(location.hash || '').replace('#', '');
    if (hash === '13f' || hash === 'ai' || hash === 'method' || hash === 'about') switchMainTab(hash);
  }

  async function init() {
    initTheme();
    bindStaticEvents();
    var loaded = await Promise.all([
      loadMacroData(),
      load13fData(),
      loadJsonData('data/signal.json', function (d) { return !!(d && d.regime && d.pillars && d.evidence); }),
      loadJsonData('data/backtest.json', function (d) { return !!(d && d.buckets && d.curve && d.meta); }),
      loadTextData('data/social_post.txt')
    ]);
    state.macro = loaded[0];
    state.inst13f = loaded[1];
    state.signal = loaded[2];
    state.backtest = loaded[3];
    state.socialPost = loaded[4] || '';
    if (!state.macro) {
      byId('macro-sections-container').innerHTML =
        '<div class="rounded-2xl bg-white dark:bg-card-dark border border-slate-200/90 dark:border-slate-800 p-8 text-center text-sm text-slate-500">数据加载失败：请通过本地服务器或线上地址访问（直接双击打开时需保留与 data 目录的相对路径）。</div>';
      return;
    }
    state.briefText = await loadBriefText();
    renderAll();
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
