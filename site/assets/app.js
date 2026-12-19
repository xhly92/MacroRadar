/* MacroRadar 前端逻辑：数据加载、渲染、详情弹窗、底稿复制、图片导出 */
(function () {
  'use strict';

  // ==================== 0. 常量与工具 ====================
  var boot = window.__MACRORADAR_BOOTSTRAP__ || {};
  var extras = window.__MACRORADAR_EXTRAS__ || { aiMeta: {}, aiChain: [] };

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

  var state = {
    macro: null,
    inst13f: null,
    filter: 'all',
    tab: 'macro',
    inst: null,
    aiNode: null,
    modalItem: null,
    briefText: '',
    exportRatio: '16:9',
    watermark: '@你的投资专栏 · macroradar.io'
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

  // ==================== 2. 顶部提示条与总览 ====================
  function renderBanner() {
    var meta = state.macro.meta || {};
    var live = meta.mode === 'live';
    var dot = byId('mode-banner-dot');
    var text = byId('mode-banner-text');
    var badge = byId('mode-badge');
    if (live) {
      dot.className = 'w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse';
      text.innerHTML = '当前为<strong>官方一手数据</strong>已核验看板 · 更新于 ' + esc(updateLabel()) + ' · 点击任意指标卡片可查看放大趋势并一键复制 AI 发帖核实底稿';
      badge.textContent = '实时数据';
      badge.className = 'px-2 py-0.5 text-[11px] font-medium rounded-full bg-emerald-50 text-emerald-700 border border-emerald-200/80 dark:bg-emerald-500/15 dark:text-emerald-300 dark:border-emerald-500/25';
    } else {
      dot.className = 'w-1.5 h-1.5 rounded-full bg-amber-400 animate-pulse';
      text.innerHTML = '当前为<strong>模拟演示数据</strong>高保真原型 · 点击任意指标卡片可查看放大趋势并一键复制 AI 发帖核实底稿';
      badge.textContent = '演示原型';
      badge.className = 'px-2 py-0.5 text-[11px] font-medium rounded-full bg-indigo-50 text-indigo-700 border border-indigo-200/80 dark:bg-indigo-500/15 dark:text-indigo-300 dark:border-indigo-500/30';
    }
  }

  function renderOverview() {
    var meta = state.macro.meta || {};
    byId('overview-verified').textContent = isLive() ? '数据已核验' : '原型演示';
    byId('overview-updated').textContent = (isLive() ? '官方数据更新于 ' : '模拟数据更新于 ') + updateLabel();
    byId('overview-tags').innerHTML = (state.macro.overview || []).map(function (o) {
      var c = OVERVIEW_COLOR[o.status] || OVERVIEW_COLOR.green;
      return '<div class="inline-flex items-center gap-2 px-3 py-1.5 rounded-xl ' + c.cls + ' text-xs font-medium tabular-nums">' +
        '<span class="w-2 h-2 rounded-full ' + c.dot + '"></span><span>' + esc(o.label) + '</span></div>';
    }).join('');
    var footer = byId('footer-disclaimer');
    footer.textContent = (isLive() ? '' : '当前为演示数据；') + (meta.disclaimer || '本站仅聚合公开官方统计数据与历史分位计算，不构成任何投资建议。');
  }

  function renderFilters() {
    var sections = state.macro.sections || [];
    var total = allItems().length;
    var html = '<button data-filter="all" class="filter-pill px-3 py-1.5 rounded-full text-xs font-medium transition-all ' +
      (state.filter === 'all' ? 'bg-slate-900 text-white dark:bg-indigo-600' : 'bg-slate-100 text-slate-600 hover:bg-slate-200 dark:bg-slate-800 dark:text-slate-300 dark:hover:bg-slate-700') +
      ' shrink-0">全部 (' + total + ')</button>';
    sections.forEach(function (sec) {
      var active = state.filter === sec.id;
      html += '<button data-filter="' + esc(sec.id) + '" class="filter-pill px-3 py-1.5 rounded-full text-xs font-medium transition-all ' +
        (active ? 'bg-slate-900 text-white dark:bg-indigo-600' : 'bg-slate-100 text-slate-600 hover:bg-slate-200 dark:bg-slate-800 dark:text-slate-300 dark:hover:bg-slate-700') +
        ' shrink-0">' + esc(sec.title.replace(/^[一二三四五六七八九十]+、/, '')) + ' (' + (sec.items || []).length + ')</button>';
    });
    byId('filter-pills').innerHTML = html;
  }

  // ==================== 3. 宏观指标卡片 ====================
  function renderMacroSections() {
    var sections = state.macro.sections || [];
    var filtered = state.filter === 'all' ? sections : sections.filter(function (s) { return s.id === state.filter; });
    var container = byId('macro-sections-container');
    var counter = 0;
    container.innerHTML = filtered.map(function (section) {
      var cols = section.items.length >= 4 ? 'xl:grid-cols-4' : '';
      return '<div class="space-y-3.5">' +
        '<div class="flex flex-col sm:flex-row sm:items-baseline justify-between gap-1">' +
        '<h2 class="text-base font-semibold text-slate-900 dark:text-white tracking-tight">' + esc(section.title) + '</h2>' +
        '<span class="text-xs text-slate-500 dark:text-slate-400">' + esc(section.subtitle) + '</span>' +
        '</div>' +
        '<div class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 ' + cols + ' gap-4">' +
        section.items.map(function (item) {
          var sc = statusOf(item.status);
          var toneClass = item.changeTone === 'good'
            ? 'text-emerald-600 dark:text-emerald-400'
            : item.changeTone === 'bad'
              ? 'text-rose-600 dark:text-rose-400'
              : 'text-slate-500 dark:text-slate-400';
          var win = item.percentileWindow || 20;
          var delay = (counter++ * 18) + 'ms';
          return '<article data-item-id="' + esc(item.id) + '" style="animation-delay:' + delay + '" class="mr-card-in group cursor-pointer rounded-2xl bg-white dark:bg-card-dark border border-slate-200/90 dark:border-slate-800 p-4 sm:p-5 shadow-sm hover:shadow-md hover:border-indigo-300/80 dark:hover:border-indigo-500/50 transition-all duration-200 flex flex-col justify-between">' +
            '<div>' +
            '<div class="flex items-start justify-between gap-2">' +
            '<h3 class="text-sm font-semibold text-slate-800 dark:text-slate-100 group-hover:text-indigo-600 dark:group-hover:text-indigo-400 transition-colors">' + esc(item.name) + '</h3>' +
            '<span class="inline-flex items-center gap-1.5 shrink-0 text-[11px] font-medium px-2 py-0.5 rounded-full ' + sc.badge + '">' +
            '<span class="w-1.5 h-1.5 rounded-full ' + sc.dot + '"></span>' +
            '<span>' + esc(String(item.statusText || '').split(' · ')[0]) + '</span>' +
            '</span></div>' +
            '<div class="mt-3 flex items-end justify-between gap-3">' +
            '<div>' +
            '<div class="flex items-baseline gap-2">' +
            '<span class="text-2xl sm:text-[26px] font-bold tracking-tight tabular-nums text-slate-900 dark:text-white">' + esc(item.value) + '</span>' +
            '<span class="text-xs font-semibold tabular-nums ' + toneClass + '">' + esc(item.change) + '</span>' +
            '</div>' +
            '<div class="text-[11px] text-slate-400 dark:text-slate-500 mt-1">' + esc(item.caliber) + '</div>' +
            '</div>' +
            '<div class="w-24 shrink-0">' + generateSparklineSVG(item.series, sc.stroke) + '</div>' +
            '</div>' +
            '<div class="mt-4">' +
            '<div class="flex items-center justify-between text-[11px] mb-1.5">' +
            '<span class="text-slate-500 dark:text-slate-400">历史分位</span>' +
            '<span class="font-semibold tabular-nums text-slate-700 dark:text-slate-200">近' + win + '年 ' + item.percentile + '% 分位</span>' +
            '</div>' +
            '<div class="relative h-2 w-full rounded-full overflow-hidden flex bg-slate-100 dark:bg-slate-800">' +
            '<div class="h-full w-1/3 bg-emerald-400/75 dark:bg-emerald-500/60"></div>' +
            '<div class="h-full w-1/3 bg-amber-400/75 dark:bg-amber-500/60"></div>' +
            '<div class="h-full w-1/3 bg-rose-400/80 dark:bg-rose-500/65"></div>' +
            '<div style="left: calc(' + Math.max(0, Math.min(100, Number(item.percentile) || 0)) + '% - 4px);" class="absolute top-0 bottom-0 w-2 rounded-full bg-slate-900 dark:bg-white ring-2 ring-white dark:ring-slate-900 shadow"></div>' +
            '</div>' +
            '</div>' +
            '<p class="mt-3.5 text-xs text-slate-600 dark:text-slate-300 leading-relaxed line-clamp-2">' + esc(item.summary) + '</p>' +
            '</div>' +
            '<div class="mt-4 pt-2.5 border-t border-slate-100 dark:border-slate-800/80 flex items-center justify-between text-[11px]">' +
            '<span class="text-slate-400 dark:text-slate-500 group-hover:text-indigo-500 transition-colors">点击查看详情 &amp; AI底稿 →</span>' +
            '<span class="font-mono px-1.5 py-0.5 rounded bg-slate-100 dark:bg-slate-800 text-slate-500 dark:text-slate-400">' + esc(item.source) + '</span>' +
            '</div>' +
            '</article>';
        }).join('') +
        '</div></div>';
    }).join('');
  }

  // ==================== 4. 指标详情弹窗 ====================
  function buildItemBrief(item) {
    var win = item.percentileWindow || 20;
    var tag = isLive() ? '核实一手指标底稿' : '核实一手指标底稿 · 模拟演示';
    var lines = [
      '【' + tag + '】',
      '指标名称：' + item.name,
      '本期数值：' + item.value + '（边际变化：' + item.change + '）',
      '统计口径：' + item.caliber,
      '历史分位：处于近' + win + '年 ' + item.percentile + '% 分位（' + item.statusText + '）',
      '核心解读：' + item.summary,
      '官方来源：' + item.source + (item.sourceUrl ? '（' + item.sourceUrl + '）' : ''),
      '数据更新：' + updateLabel() + (isLive() ? '' : '（模拟数据）')
    ];
    return lines.join('\n');
  }

  function openDetailModal(itemId) {
    var item = findItem(itemId);
    if (!item) return;
    state.modalItem = item;
    var sc = statusOf(item.status);
    var win = item.percentileWindow || 20;

    byId('modal-dot').className = 'w-2.5 h-2.5 rounded-full shrink-0 ' + sc.dot;
    byId('modal-title').textContent = item.name;
    var src = byId('modal-source');
    src.textContent = item.source;
    if (item.sourceUrl) {
      src.href = item.sourceUrl;
      src.classList.remove('pointer-events-none');
      src.title = '打开官方来源核对原始数据';
    } else {
      src.removeAttribute('href');
      src.classList.add('pointer-events-none');
      src.title = '';
    }
    byId('modal-value').textContent = item.value;
    var changeEl = byId('modal-change');
    changeEl.textContent = '环比/边际 ' + item.change;
    changeEl.className = 'text-sm font-semibold tabular-nums ' + (item.changeTone === 'good'
      ? 'text-emerald-600 dark:text-emerald-400'
      : item.changeTone === 'bad'
        ? 'text-rose-600 dark:text-rose-400'
        : 'text-slate-500 dark:text-slate-400');
    byId('modal-caliber').textContent = '口径与统计期：' + item.caliber + ' · 数据截至 ' + (item.asOf || '—');
    var badge = byId('modal-percentile-badge');
    badge.textContent = '近' + win + '年 ' + item.percentile + '% 分位 · ' + item.statusText;
    badge.className = 'inline-block px-2.5 py-1 rounded-lg text-xs font-medium tabular-nums ' + sc.badge;

    var vals = (item.series || []);
    var labels = item.seriesLabels || [];
    var rangeText = vals.length ? ('区间：' + fmtSeriesValue(Math.min.apply(null, vals), item.unit) + ' ~ ' + fmtSeriesValue(Math.max.apply(null, vals), item.unit)) : '';
    byId('modal-range-label').textContent = rangeText;
    var chartLabel = '近 ' + vals.length + ' 个月' + (isLive() ? '官方' : '模拟') + '走势';
    if (labels.length) chartLabel += '（' + labels[0] + ' → ' + labels[labels.length - 1] + '）';
    byId('modal-chart-label').textContent = chartLabel;
    byId('modal-chart-container').innerHTML = generateLargeChartSVG(vals, sc.stroke, labels, item.unit);
    byId('modal-desc').textContent = item.detail || item.summary || '';
    byId('modal-brief-text').textContent = buildItemBrief(item);

    var modal = byId('detail-modal');
    modal.classList.remove('hidden');
    modal.classList.add('flex');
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

    byId('export-overview-tags').innerHTML = (state.macro.overview || []).map(function (o) {
      var cls = EXPORT_OVERVIEW[o.status] || EXPORT_OVERVIEW.green;
      return '<span class="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg ' + cls + ' text-[11px] tabular-nums">' +
        '<span class="w-1.5 h-1.5 rounded-full bg-white/80"></span>' + esc(o.label) + '</span>';
    }).join('');

    byId('export-metrics-grid').innerHTML = coreExportItems().map(function (item) {
      var sc = statusOf(item.status);
      var win = item.percentileWindow || 20;
      return '<div class="rounded-xl bg-white/5 border border-white/10 p-3">' +
        '<div class="flex items-center justify-between text-[11px] text-slate-300">' +
        '<span class="truncate">' + esc(item.name) + '</span>' +
        '<span class="w-1.5 h-1.5 rounded-full ' + sc.dot + ' shrink-0"></span></div>' +
        '<div class="mt-1.5 flex items-baseline gap-1.5 tabular-nums">' +
        '<span class="text-lg font-bold text-white">' + esc(item.value) + '</span>' +
        '<span class="text-[11px] text-slate-400">' + esc(item.change) + '</span></div>' +
        '<div class="mt-1 text-[10px] text-slate-400 tabular-nums">近' + win + '年 ' + item.percentile + '% 分位 · ' + esc(String(item.statusText || '').split(' · ')[0]) + '</div></div>';
    }).join('');
    byId('export-watermark-preview').textContent = state.watermark || 'macroradar.io';
  }

  function buildDailyBriefFromMacro() {
    var lines = [];
    lines.push('【MacroRadar 每日宏观核实底稿】' + (isLive() ? '' : '（模拟演示）'));
    lines.push('更新时间：' + updateLabel());
    lines.push('综合温度：' + (state.macro.overview || []).map(function (o) { return o.label; }).join(' | '));
    lines.push('');
    lines.push('核心指标速览：');
    var idx = 1;
    allItems().forEach(function (it) {
      lines.push(idx + '. ' + it.name + '：' + it.value + '（' + it.change + '，' + it.caliber + '，近' + (it.percentileWindow || 20) + '年 ' + it.percentile + '% 分位，来源：' + it.source + '）');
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
    ['macro', '13f', 'ai'].forEach(function (t) {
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

    byId('filter-pills').addEventListener('click', function (e) {
      var btn = e.target.closest('[data-filter]');
      if (!btn) return;
      state.filter = btn.dataset.filter;
      renderFilters();
      renderMacroSections();
    });

    byId('macro-sections-container').addEventListener('click', function (e) {
      var card = e.target.closest('[data-item-id]');
      if (card) openDetailModal(card.dataset.itemId);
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
      state.watermark = e.target.value || 'macroradar.io';
      byId('export-watermark-preview').textContent = state.watermark;
      try { localStorage.setItem('mr-watermark', state.watermark); } catch (err) { /* ignore */ }
    });

    Array.prototype.forEach.call(document.querySelectorAll('[data-close-modal]'), function (btn) {
      btn.addEventListener('click', function () {
        if (btn.dataset.closeModal === 'detail') closeDetailModal();
        else closeExportModal();
      });
    });

    byId('detail-modal').addEventListener('click', function (e) {
      if (e.target.id === 'detail-modal') closeDetailModal();
    });
    byId('export-modal').addEventListener('click', function (e) {
      if (e.target.id === 'export-modal') closeExportModal();
    });
    document.addEventListener('keydown', function (e) {
      if (e.key === 'Escape') { closeDetailModal(); closeExportModal(); }
    });

    try {
      var savedWm = localStorage.getItem('mr-watermark');
      if (savedWm) {
        state.watermark = savedWm;
        byId('watermark-input').value = savedWm;
        byId('export-watermark-preview').textContent = savedWm;
      }
    } catch (e) { /* ignore */ }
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

  function renderAll() {
    renderBanner();
    renderOverview();
    renderFilters();
    renderMacroSections();
    renderInstTabs();
    renderInstitution(state.inst || Object.keys(instBook())[0]);
    renderAiChain();

    var hash = String(location.hash || '').replace('#', '');
    if (hash === '13f' || hash === 'ai') switchMainTab(hash);
  }

  async function init() {
    initTheme();
    bindStaticEvents();
    var loaded = await Promise.all([loadMacroData(), load13fData()]);
    state.macro = loaded[0];
    state.inst13f = loaded[1];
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
