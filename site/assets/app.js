/* MacroRadar 前端逻辑：宏观水位面板、指标详情、导出图卡、13F / AI 产业链 / 数据说明 / 关于作者 */
(function () {
  'use strict';

  // ==================== 0. 常量与工具 ====================
  var extras = window.__MACRORADAR_EXTRAS__ || { aiMeta: {}, aiChain: [] };
  var siteCfg = window.__MACRORADAR_SITE__ || {};
  var DEFAULT_WATERMARK = siteCfg.watermark || '@xhly92 · MacroRadar';

  var state = {
    panel: null,
    inst13f: null,
    activeGroup: 'all',
    cardView: 'featured',
    search: '',
    selectedId: null,
    detailOpen: false,
    detailRange: 'long',
    tab: 'macro',
    inst: null,
    aiNode: null,
    briefText: '',
    socialPost: '',
    site: siteCfg,
    exportRatio: '16:9',
    exportTone: 'red',
    watermark: DEFAULT_WATERMARK
  };

  function byId(id) { return document.getElementById(id); }

  function esc(value) {
    return String(value == null ? '' : value).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }

  function clamp(v, lo, hi) { return Math.max(lo, Math.min(hi, v)); }

  function groupById(id) {
    var groups = (state.panel && state.panel.groups) || [];
    for (var i = 0; i < groups.length; i++) if (groups[i].id === id) return groups[i];
    return null;
  }

  // 精选 8 项兜底（旧快照缺 featured 字段时仍可用）
  var FEATURED_FALLBACK = ['cape', 'erp', 'dgs10', 'netliq', 'corecpi', 'nfp', 'fng', 'drawdown'];

  function isFeatured(card) {
    if (!card) return false;
    if (card.featured != null) return !!card.featured;
    return FEATURED_FALLBACK.indexOf(card.id) >= 0;
  }

  // 以分组里的 cards 列表为准，避免卡片 group 字段与分组表不一致
  function groupOfCard(card) {
    if (!card) return {};
    var groups = (state.panel && state.panel.groups) || [];
    for (var i = 0; i < groups.length; i++) {
      if ((groups[i].cards || []).indexOf(card.id) >= 0) return groups[i];
    }
    return groupById(card.group) || {};
  }

  function cardQuestion(card) { return (card && (card.question || card.name)) || ''; }

  function cardBadge(card) {
    if (card && card.badge) return card.badge;
    return pctText(card) + ' · ' + card.zone;
  }

  // 卡片正面的“人话版”环比变化：bps / pp 已在 ETL 翻译为 -0.12% 这类写法
  function deltaPlainLine(card) {
    var d = (card && card.delta) || {};
    if (!d.text || d.text === '0') return '较上月持平';
    return '较上月 ' + (d.plain || d.text);
  }

  function allCards() {
    var out = [];
    if (!state.panel) return out;
    (state.panel.groups || []).forEach(function (g) {
      (g.cards || []).forEach(function (cid) {
        var c = state.panel.cards && state.panel.cards[cid];
        if (c) out.push(c);
      });
    });
    return out;
  }

  function findCard(id) {
    if (!state.panel || !state.panel.cards) return null;
    return state.panel.cards[id] || null;
  }

  function selectedCard() {
    return findCard(state.selectedId) || allCards()[0] || null;
  }

  function fmtVal(v, card) {
    if (v == null || !isFinite(v)) return '—';
    var d = (card && card.digits != null) ? card.digits : 2;
    var fmt = card && card.fmt;
    var signed = card && card.signed;
    switch (fmt) {
      case 'x': return Number(v).toFixed(d) + 'x';
      case 'pct': return (signed && v > 0 ? '+' : '') + Number(v).toFixed(d) + '%';
      case 'num': return (signed && v > 0 ? '+' : '') + Number(v).toFixed(d);
      case 'k': return Math.round(v) + 'K';
      case 't': return '$' + Number(v).toFixed(d) + 'T';
      case 'score': return Math.round(v) + ' / 100';
      case 'count': return Math.round(v) + ' / ' + (card.denom || 11);
      case 'pp': return (v > 0 ? '+' : '') + Number(v).toFixed(d) + 'pp';
      default: return Number(v).toFixed(d);
    }
  }

  function fmtAxis(v, card) {
    if (card && card.fmt === 'count') return String(Math.round(v));
    return fmtVal(v, card);
  }

  function pctText(card) {
    var p = card.percentile;
    if (p <= 0) return '历史 <1% 分位';
    if (p >= 100) return '历史 >99% 分位';
    return '历史 ' + p + '% 分位';
  }

  function deltaLine(card) {
    var d = card.delta || {};
    var txt = d.text === '0' ? '持平' : d.text;
    return '较上月 ' + txt + '（' + (d.trend || '区间震荡') + '）';
  }

  function toneClass(tone) { return 'tone-' + (tone || 'slate'); }

  // ==================== 1. 图形 ====================
  function sparkSvg(values) {
    if (!values || values.length < 2) return '';
    var W = 76, H = 30, pad = 2.5;
    var min = Math.min.apply(null, values), max = Math.max.apply(null, values);
    if (!isFinite(min) || !isFinite(max)) return '';
    if (max - min < 1e-12) { max += 1; min -= 1; }
    var n = values.length;
    var pts = values.map(function (v, i) {
      var x = pad + (W - pad * 2) * (i / (n - 1));
      var y = pad + (H - pad * 2) * (1 - (v - min) / (max - min));
      return x.toFixed(1) + ',' + y.toFixed(1);
    });
    var last = pts[n - 1].split(',');
    var area = 'M' + pad + ',' + (H - pad) + ' L' + pts.join(' L') + ' L' + (W - pad) + ',' + (H - pad) + ' Z';
    return '<svg viewBox="0 0 ' + W + ' ' + H + '" width="100%" height="100%" aria-hidden="true">' +
      '<path d="' + area + '" fill="currentColor" opacity="0.10"></path>' +
      '<polyline points="' + pts.join(' ') + '" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linejoin="round" stroke-linecap="round"></polyline>' +
      '<circle cx="' + last[0] + '" cy="' + last[1] + '" r="2.2" fill="currentColor"></circle>' +
      '</svg>';
  }

  function buildLineChart(labels, values, card, opts) {
    opts = opts || {};
    var W = opts.width || 440, H = opts.height || 200;
    var padL = opts.compact ? 36 : 44, padR = 12, padT = 12, padB = 24;
    var n = values ? values.length : 0;
    if (n < 2) return '<div class="text-xs text-slate-500 p-4">历史数据不足</div>';
    var min = Math.min.apply(null, values), max = Math.max.apply(null, values);
    if (!isFinite(min) || !isFinite(max)) return '';
    if (max - min < 1e-12) { max += 1; min -= 1; }
    var span = max - min;
    var lo = min - span * 0.08, hi = max + span * 0.08;
    var innerW = W - padL - padR, innerH = H - padT - padB;
    function xAt(i) { return padL + innerW * (i / (n - 1)); }
    function yAt(v) { return padT + innerH * (1 - (v - lo) / (hi - lo)); }
    var pts = [];
    for (var i = 0; i < n; i++) pts.push(xAt(i).toFixed(1) + ',' + yAt(values[i]).toFixed(1));
    var area = 'M' + padL + ',' + (padT + innerH) + ' L' + pts.join(' L') + ' L' + (padL + innerW) + ',' + (padT + innerH) + ' Z';
    var grid = '';
    var tickCount = opts.compact ? 3 : 4;
    for (var t = 0; t < tickCount; t++) {
      var val = lo + (hi - lo) * (t / (tickCount - 1));
      var gy = yAt(val).toFixed(1);
      grid += '<line x1="' + padL + '" y1="' + gy + '" x2="' + (W - padR) + '" y2="' + gy + '" stroke="currentColor" stroke-opacity="0.14" stroke-width="1" stroke-dasharray="3 4"></line>';
      grid += '<text x="' + (padL - 6) + '" y="' + (Number(gy) + 3) + '" text-anchor="end" font-size="' + (opts.compact ? 8.5 : 9.5) + '" fill="currentColor" fill-opacity="0.55" style="font-variant-numeric:tabular-nums">' + esc(fmtAxis(val, card)) + '</text>';
    }
    var idxs = [0];
    if (n >= 4) idxs = [0, Math.round((n - 1) / 3), Math.round((n - 1) * 2 / 3), n - 1];
    else if (n > 2) idxs = [0, n - 1];
    var xlabels = '';
    idxs.forEach(function (idx, k) {
      var lab = String(labels[idx] || '');
      if (opts.compact) lab = lab.slice(0, 7);
      var anchor = k === 0 ? 'start' : (k === idxs.length - 1 ? 'end' : 'middle');
      xlabels += '<text x="' + xAt(idx).toFixed(1) + '" y="' + (H - 6) + '" text-anchor="' + anchor + '" font-size="' + (opts.compact ? 8.5 : 9.5) + '" fill="currentColor" fill-opacity="0.55">' + esc(lab) + '</text>';
    });
    var lx = xAt(n - 1).toFixed(1), ly = yAt(values[n - 1]).toFixed(1);
    var dot = opts.compact ? '' : '<circle cx="' + lx + '" cy="' + ly + '" r="3.2" fill="currentColor" stroke="var(--p-surface)" stroke-width="1.6"></circle>';
    return '<svg viewBox="0 0 ' + W + ' ' + H + '" width="100%" height="100%" preserveAspectRatio="' + (opts.compact ? 'none' : 'xMidYMid meet') + '" aria-hidden="true">' +
      grid +
      '<path d="' + area + '" fill="currentColor" opacity="0.09"></path>' +
      '<polyline points="' + pts.join(' ') + '" fill="none" stroke="currentColor" stroke-width="' + (opts.compact ? 1.8 : 2.1) + '" stroke-linejoin="round" stroke-linecap="round"></polyline>' +
      dot + xlabels + '</svg>';
  }

  function gaugeHtml(card) {
    var st = card.stats || {};
    var pos = clamp(card.percentile, 2, 98);
    return '<div class="detail-gauge">' +
      '<div class="detail-gauge-track"><div class="detail-gauge-dot" style="left:' + pos + '%"></div></div>' +
      '<div class="detail-gauge-labels">' +
      '<span>10% 分位 ' + esc(st.lowLabel || '—') + '</span>' +
      '<span>中位 ' + esc(st.medianLabel || '—') + '</span>' +
      '<span>90% 分位 ' + esc(st.highLabel || '—') + '</span>' +
      '</div></div>';
  }

  // ==================== 2. 首屏概览 / 筛选 / 卡片墙 ====================
  function dataAgeDays(meta) {
    if (!meta) return 0;
    var raw = meta.generatedAt || meta.updatedLabel;
    if (!raw) return 0;
    var ts = Date.parse(raw);
    if (!isFinite(ts)) return 0;
    return Math.floor((Date.now() - ts) / 86400000);
  }

  function horizonBadgeHtml(card) {
    var hz = card && card.horizon;
    var label = card && card.horizonShort;
    if (!hz || !label) return '';
    return '<span class="hz-pill hz-' + esc(hz) + '" title="' + esc(card.horizonLabel + (card.horizonNote ? '：' + card.horizonNote : '')) + '">' + esc(label) + '</span>';
  }

  function renderHeaderMeta() {
    var pill = byId('sync-pill');
    var txt = byId('sync-pill-text');
    var banner = byId('stale-banner');
    if (pill && txt) {
      if (!state.panel) { txt.textContent = '数据暂不可用'; pill.classList.add('is-stale'); }
      else {
        var m = state.panel.meta || {};
        var age = dataAgeDays(m);
        txt.textContent = '数据更新: ' + (m.updatedLabel || '—') + (age > 2 ? (' · 已 ' + age + ' 天未更新') : ' · 每日同步');
        pill.classList.toggle('is-stale', !!(m.failed && m.failed.length) || age > 2);
        pill.title = (m.failed && m.failed.length ? ('部分指标沿用上次快照：' + m.failed.join('、') + '；') : '') + '官方数据最近一次成功同步时间';
      }
    }
    if (banner) {
      if (!state.panel) {
        banner.classList.add('hidden');
        banner.innerHTML = '';
      } else {
        var meta = state.panel.meta || {};
        var days = dataAgeDays(meta);
        if (days > 2) {
          banner.innerHTML = '<span>⚠ <strong>数据已 ' + days + ' 天未更新</strong>（最后同步于 ' + esc(meta.updatedLabel || '—') + '），可能是抓取接口或定时工作流异常，以下读数仅供参考。</span>';
          banner.classList.remove('hidden');
        } else {
          banner.classList.add('hidden');
          banner.innerHTML = '';
        }
      }
    }
  }

  function renderInsights() {
    var host = byId('panel-insights');
    if (!host) return;
    if (!state.panel) { host.classList.add('hidden'); host.innerHTML = ''; return; }
    var align = state.panel.alignment;
    var changes = state.panel.changes || [];
    if (!align && !changes.length) { host.classList.add('hidden'); host.innerHTML = ''; return; }
    var html = '';
    if (align && align.items && align.items.length) {
      html += '<div class="panel-insight-card panel-align">' +
        '<div class="panel-insight-head">' +
          '<span class="panel-insight-title">信号一致还是打架</span>' +
          '<span class="panel-align-headline">' + esc(align.headline || '') + '</span>' +
        '</div>' +
        '<div class="panel-align-grid">' +
        align.items.map(function (it) {
          return '<div class="panel-align-item ' + toneClass(it.tone) + '">' +
            '<div class="panel-align-top"><span class="hz-pill hz-' + esc(it.horizon) + '">' + esc(it.label) + '</span>' +
            '<span class="panel-align-state">' + esc(it.state) + '</span></div>' +
            '<div class="panel-align-sub">' + esc(it.sub) + ' · ' + esc(it.summary || '') + '</div>' +
          '</div>';
        }).join('') +
        '</div></div>';
    }
    if (changes.length) {
      html += '<div class="panel-insight-card panel-changes">' +
        '<div class="panel-insight-head">' +
          '<span class="panel-insight-title">近期值得留意的变化</span>' +
          '<span class="panel-insight-muted">点击条目查看详情</span>' +
        '</div>' +
        '<ul class="panel-changes-list">' +
        changes.map(function (ch) {
          return '<li><button type="button" data-jump-card="' + esc(ch.id) + '" class="panel-change-row ' + toneClass(ch.tone) + '">' +
            '<span class="panel-change-tag">' + esc(ch.tag) + '</span>' +
            '<span class="panel-change-text"><strong>' + esc(ch.name) + '</strong>：' + esc(ch.text) + '</span>' +
          '</button></li>';
        }).join('') +
        '</ul></div>';
    }
    host.innerHTML = html;
    host.classList.remove('hidden');
  }

  function renderOverview() {
    var host = byId('overview-items');
    if (host) {
      if (!state.panel) { host.innerHTML = ''; }
      else {
        host.innerHTML = (state.panel.overview || []).map(function (o) {
          return '<span class="ov-item ' + toneClass(o.tone) + '">' + esc(o.label) + '：历史 ' + o.percentile + '% 分位（' + esc(o.zone) + '）</span>';
        }).join('');
      }
    }
    renderInsights();
  }

  function viewCards() {
    var list = allCards();
    if (state.cardView !== 'featured') return list;
    return list.filter(isFeatured);
  }

  function renderViewSwitch() {
    var host = byId('view-switch');
    if (!host || !state.panel) return;
    var all = allCards();
    var featCount = all.filter(isFeatured).length;
    function btn(view, label, count) {
      var active = state.cardView === view;
      return '<button type="button" data-view="' + view + '" class="panel-view-btn' + (active ? ' is-active' : '') + '" aria-pressed="' + (active ? 'true' : 'false') + '">' + label + ' <span class="opacity-70">' + count + '</span></button>';
    }
    host.innerHTML = btn('featured', '精选', featCount + ' 项') + btn('all', '全部', all.length + ' 项');
  }

  function renderFilterPills() {
    var host = byId('filter-pills');
    if (!host || !state.panel) return;
    var groups = state.panel.groups || [];
    var base = viewCards();
    var html = '<button type="button" data-group="all" class="panel-pill' + (state.activeGroup === 'all' ? ' is-active' : '') + '">全部指标 <span class="opacity-75">(' + base.length + ')</span></button>';
    groups.forEach(function (g) {
      var cnt = base.filter(function (c) { return (groupOfCard(c).id || '') === g.id; }).length;
      if (!cnt) return;
      html += '<button type="button" data-group="' + esc(g.id) + '" class="panel-pill' + (state.activeGroup === g.id ? ' is-active' : '') + '">' + esc(g.label) + ' <span class="opacity-75">(' + cnt + ')</span></button>';
    });
    host.innerHTML = html;
  }

  function searchQuery() { return state.search.trim().toLowerCase(); }

  function cardMatches(card, group) {
    var q = searchQuery();
    // 搜索时自动覆盖全部指标，不受“精选”范围限制
    if (state.cardView === 'featured' && !q && !isFeatured(card)) return false;
    var cg = groupOfCard(card);
    if (state.activeGroup !== 'all' && cg.id !== state.activeGroup) return false;
    if (!q) return true;
    var hay = [card.name, card.question, card.enName, card.take, card.seriesId, card.definition, card.horizonShort, group ? group.label : ''].join(' ').toLowerCase();
    return hay.indexOf(q) >= 0;
  }

  function visibleCards() {
    var out = [];
    allCards().forEach(function (c) {
      if (cardMatches(c, groupOfCard(c))) out.push(c);
    });
    return out;
  }

  function renderCardWall() {
    var host = byId('panel-groups');
    if (!host) return;
    if (!state.panel) {
      host.innerHTML = '<div class="panel-box p-8 text-center text-sm text-slate-500">数据加载失败：请通过本地服务器或线上地址访问（直接双击打开时需保留与 data 目录的相对路径）。</div>';
      return;
    }
    var groups = state.panel.groups || [];
    var html = '';
    var shown = 0;
    groups.forEach(function (g) {
      var cards = (g.cards || []).map(findCard).filter(function (c) { return c && cardMatches(c, g); });
      if (!cards.length) return;
      shown += cards.length;
      html += '<div class="panel-group" data-group-block="' + esc(g.id) + '">' +
        '<div class="panel-group-title"><span class="bracket">【</span>' + esc(g.label) + ' <span class="en">- ' + esc(g.en) + '</span><span class="bracket">】</span></div>' +
        '<div class="panel-cards">' + cards.map(function (c) {
          var active = state.detailOpen && c.id === state.selectedId;
          var cmpHtml = (c.compare && c.compare.value)
            ? '<div class="panel-card-compare" title="' + esc(c.compare.note || '') + '">实际利率口径 ' + esc(c.compare.value) + '</div>'
            : '';
          return '<div class="panel-card-cell" data-card-cell="' + esc(c.id) + '">' +
            '<button type="button" data-card-id="' + esc(c.id) + '" class="panel-card ' + toneClass(c.tone) + (active ? ' is-active' : '') + '" aria-pressed="' + (active ? 'true' : 'false') + '" aria-expanded="' + (active ? 'true' : 'false') + '" aria-haspopup="dialog">' +
            '<div class="panel-card-head">' +
              '<div class="panel-card-name">' + esc(cardQuestion(c)) + '<span class="panel-card-en">' + esc(c.name + ' · ' + c.enName) + '</span></div>' +
              horizonBadgeHtml(c) +
            '</div>' +
            '<div class="panel-card-mid">' +
              '<div class="panel-card-value-wrap">' +
                '<div class="panel-card-value">' + esc(c.value) + '</div>' +
                '<div class="panel-card-chg">' + esc(deltaPlainLine(c)) + '</div>' +
                cmpHtml +
              '</div>' +
              '<div class="panel-card-spark">' + sparkSvg(c.spark) + '</div>' +
            '</div>' +
            '<div class="panel-card-pill">' + esc(cardBadge(c)) + '</div>' +
            (c.take
              ? '<div class="panel-card-take" title="' + esc(c.take) + '">' + esc(c.take) + '</div>'
              : '<div class="panel-card-delta">' + esc(deltaLine(c)) + '</div>') +
          '</button></div>';
        }).join('') + '</div></div>';
    });
    if (!shown) {
      html = '<div class="panel-box p-8 text-center text-sm text-slate-500">没有匹配「' + esc(state.search) + '」的指标，试试换个关键词或清空搜索。</div>';
    }
    host.dataset.view = state.cardView; // 精选视图用 2 列大卡铺满，全部视图用 4 列紧凑卡
    host.innerHTML = html;
    // 卡片墙重建后，如详情浮层仍处于打开状态则重新挂载
    if (state.detailOpen) { renderDetail(); mountDetail(); }
  }

  function syncActiveCard() {
    Array.prototype.forEach.call(document.querySelectorAll('[data-card-id]'), function (btn) {
      var active = !!state.detailOpen && btn.dataset.cardId === state.selectedId;
      btn.classList.toggle('is-active', active);
      btn.setAttribute('aria-pressed', active ? 'true' : 'false');
      btn.setAttribute('aria-expanded', active ? 'true' : 'false');
    });
  }

  // ==================== 3. 指标详情（第三层） ====================
  function rangeOptions(card) {
    var opts = ['1y'];
    if (card.historyYears >= 5) opts.push('5y');
    if (card.historyYears > 5) opts.push('long');
    return opts;
  }

  function rangeLabel(card, key) {
    if (key === '1y') return '近1年';
    if (key === '5y') return '近5年';
    return '近' + card.historyYears + '年';
  }

  function rangeSeries(card, key) {
    if (key === '1y') return card.recent || { labels: [], values: [] };
    var n = key === '5y' ? 60 : 99999;
    var L = (card.hist && card.hist.labels) || [];
    var V = (card.hist && card.hist.values) || [];
    return { labels: L.slice(-n), values: V.slice(-n) };
  }

  function rangeTitle(card, key, series) {
    var labels = series.labels || [];
    if (!labels.length) return '历史走势';
    var first = String(labels[0]), last = String(labels[labels.length - 1]);
    if (key === '1y') return '近 1 年历史走势（' + first.slice(0, 7) + ' 至 ' + last.slice(0, 7) + '）';
    if (key === '5y') return '近 5 年历史走势（' + first.slice(0, 4) + ' - ' + last.slice(0, 4) + '）';
    return '近 ' + card.historyYears + ' 年历史走势（' + first.slice(0, 4) + ' - ' + last.slice(0, 4) + '）';
  }

  function fmtSignedPct(v) {
    if (v == null || !isFinite(v)) return '—';
    return (v > 0 ? '+' : '') + Number(v).toFixed(1) + '%';
  }

  function forwardStatsHtml(card) {
    var fs = card && card.forwardStats;
    if (!fs || !fs.rows || !fs.rows.length) return '';
    var rowsHtml = fs.rows.map(function (r) {
      return '<tr>' +
        '<td>' + esc(r.label) + '</td>' +
        '<td class="num">' + r.n + '</td>' +
        '<td class="num font-semibold">' + esc(fmtSignedPct(r.median)) + '</td>' +
        '<td class="num">' + esc(fmtSignedPct(r.p10)) + ' ~ ' + esc(fmtSignedPct(r.p90)) + '</td>' +
        '<td class="num">' + r.positivePct + '%</td>' +
      '</tr>';
    }).join('');
    return '<div class="detail-fwd">' +
      '<div class="detail-notes-title">历史同类读数后的标普500表现分布</div>' +
      '<div class="detail-fwd-sub">当前处于：<strong>' + esc(fs.bucketLabel) + '</strong> · 样本区间 ' + esc(fs.samplePeriod) + '</div>' +
      '<div class="detail-fwd-wrap"><table class="detail-fwd-table">' +
        '<thead><tr><th>观察期</th><th class="num">月样本</th><th class="num">中位收益</th><th class="num">10%–90% 区间</th><th class="num">上涨占比</th></tr></thead>' +
        '<tbody>' + rowsHtml + '</tbody>' +
      '</table></div>' +
      '<div class="detail-fwd-caveat">' + esc(fs.caveat || '') + '</div>' +
    '</div>';
  }

  function compareBoxHtml(card) {
    var cmp = card && card.compare;
    if (!cmp) return '';
    return '<div class="detail-compare">' +
      '<div class="detail-compare-head">' +
        '<span>' + esc(cmp.label) + '</span>' +
        '<strong>' + esc(cmp.value) + '</strong>' +
      '</div>' +
      '<div class="detail-compare-meta">近 ' + cmp.window + ' 年 ' + cmp.percentile + '% 分位 · 截至 ' + esc(cmp.asOf) + '</div>' +
      '<div class="detail-compare-note">' + esc(cmp.note || '') + '</div>' +
    '</div>';
  }

  function renderDetail() {
    var host = byId('detail-panel');
    if (!host) return;
    var card = selectedCard();
    if (!card) {
      host.innerHTML = '<div class="panel-detail"><div class="detail-empty">没有可展示的指标</div></div>';
      return;
    }
    var opts = rangeOptions(card);
    if (opts.indexOf(state.detailRange) === -1) state.detailRange = opts[opts.length - 1];
    var series = rangeSeries(card, state.detailRange);
    var rangeBtns = opts.map(function (k) {
      return '<button type="button" data-range="' + k + '" class="detail-range-btn' + (k === state.detailRange ? ' is-active' : '') + '">' + esc(rangeLabel(card, k)) + '</button>';
    }).join('');
    var g = groupOfCard(card) || {};
    var pctDetail;
    if (card.percentile <= 0) pctDetail = '历史分位 &lt;1%';
    else if (card.percentile >= 100) pctDetail = '历史分位 &gt;99%';
    else pctDetail = '历史分位 ' + card.percentile + '%';
    var hzLine = card.horizonLabel
      ? '<div class="detail-horizon">' + horizonBadgeHtml(card) + '<span><strong>' + esc(card.horizonLabel) + '</strong>：' + esc(card.horizonNote || '') + '</span></div>'
      : '';
    host.innerHTML = '<div class="panel-detail ' + toneClass(card.tone) + '">' +
      '<div class="detail-head">' +
        '<div class="min-w-0">' +
          '<div class="detail-kicker"><span class="detail-dot"></span>指标详情 · ' + esc(g.label || '') + '</div>' +
          '<h3 id="detail-title" class="detail-title">' + esc(cardQuestion(card)) + '</h3>' +
          '<div class="detail-official">' + esc(card.name) + ' · ' + esc(card.enName) + '</div>' +
          '<div class="detail-sub">' + esc(card.caliber) + '</div>' +
        '</div>' +
        '<button type="button" data-detail-close class="detail-close" aria-label="关闭详情">' +
          '<svg class="w-5 h-5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path stroke-linecap="round" stroke-linejoin="round" d="M6 18L18 6M6 6l12 12"></path></svg>' +
        '</button>' +
      '</div>' +
      '<div class="detail-top">' +
        '<div>' +
          '<div class="detail-value">' + esc(card.value) + '</div>' +
          '<div class="detail-delta">' + esc(deltaLine(card)) + '</div>' +
        '</div>' +
        '<div class="detail-chip">近 ' + card.percentileWindow + ' 年' + pctDetail + ' · ' + esc(card.zone) + '</div>' +
      '</div>' +
      hzLine +
      (card.take ? '<div class="detail-take">' + esc(card.take) + '</div>' : '') +
      compareBoxHtml(card) +
      gaugeHtml(card) +
      '<div class="detail-chart-head">' +
        '<div class="detail-chart-title">' + esc(rangeTitle(card, state.detailRange, series)) + '</div>' +
        '<div class="detail-range">' + rangeBtns + '</div>' +
      '</div>' +
      '<div class="detail-chart">' + buildLineChart(series.labels, series.values, card, { height: 176 }) + '</div>' +
      forwardStatsHtml(card) +
      '<div class="detail-notes">' +
        '<div class="detail-notes-title">投研常识与参考</div>' +
        '<p><span class="detail-tag">【定义与逻辑】</span>' + esc(card.definition) + '</p>' +
        '<p><span class="detail-tag">【历史标尺】</span>' + esc(card.statsNote) + esc(card.historyNote) + '</p>' +
      '</div>' +
      '<div class="detail-actions">' +
        '<button type="button" data-copy-indicator class="detail-btn-ghost" title="复制完整指标底稿，可直接粘贴给 AI 或笔记">' +
          '<svg class="w-4 h-4 shrink-0" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="9" y="9" width="13" height="13" rx="2" ry="2"></rect><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"></path></svg>' +
          '<span>复制指标底稿</span></button>' +
        '<button type="button" data-open-export class="detail-btn-primary">' +
          '<svg class="w-4 h-4 shrink-0" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3v12"></path><path d="m7 8 5-5 5 5"></path><path d="M5 15v4a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2v-4"></path></svg>' +
          '<span>导出分享图卡</span></button>' +
      '</div>' +
      '<div class="detail-source">数据源：<a href="' + esc(card.sourceUrl) + '" target="_blank" rel="noopener noreferrer">' + esc(card.source) + ' ↗</a><span>·</span><span>' + esc(card.frequency) + '更新</span><span>·</span><span>截至 ' + esc(card.asOf) + '</span></div>' +
    '</div>';
  }

  // ==================== 3.1 指标详情弹窗：点击卡片后在屏幕正中弹出，不再常驻占位 ====================
  function lockPageScroll(lock) {
    var body = document.body;
    if (lock) {
      // 锁定背景滚动时补齐滚动条宽度，避免页面左右跳动
      var gap = window.innerWidth - document.documentElement.clientWidth;
      body.style.setProperty('--mr-scrollbar-gap', gap > 0 ? gap + 'px' : '0px');
      body.classList.add('detail-modal-open');
    } else {
      body.classList.remove('detail-modal-open');
      body.style.removeProperty('--mr-scrollbar-gap');
    }
  }

  function closeDetail(opts) {
    opts = opts || {};
    var wasOpen = state.detailOpen;
    var host = byId('detail-panel');
    var backdrop = byId('detail-backdrop');
    var focusWasInside = !!(host && document.activeElement && host.contains(document.activeElement));
    state.detailOpen = false;
    if (host) {
      host.classList.remove('is-open');
      host.removeAttribute('aria-modal');
      if (host.parentNode !== document.body) document.body.appendChild(host);
    }
    if (backdrop) backdrop.classList.remove('is-open');
    lockPageScroll(false);
    syncActiveCard();
    if (wasOpen && opts.restoreFocus !== false && state.selectedId) {
      var ae = document.activeElement;
      var shouldRestore = focusWasInside || !ae || ae === document.body;
      if (shouldRestore) {
        var anchor = document.querySelector('[data-card-cell="' + state.selectedId + '"] [data-card-id]');
        if (anchor && anchor.focus) { try { anchor.focus({ preventScroll: true }); } catch (e) { /* ignore */ } }
      }
    }
  }

  function mountDetail() {
    var host = byId('detail-panel');
    var backdrop = byId('detail-backdrop');
    if (!host) return;
    var card = findCard(state.selectedId);
    host.setAttribute('role', 'dialog');
    host.setAttribute('aria-modal', 'true');
    host.setAttribute('aria-label', (card ? card.name : '指标') + ' 详情');
    if (host.parentNode !== document.body) document.body.appendChild(host);
    if (backdrop) backdrop.classList.add('is-open');
    lockPageScroll(true);
    host.classList.add('is-open');
  }

  function openDetail(id, opts) {
    opts = opts || {};
    var card = findCard(id);
    if (!card) return;
    if (state.detailOpen && state.selectedId === id && opts.toggle !== false) { closeDetail(); return; }
    state.selectedId = id;
    state.detailOpen = true;
    var ropts = rangeOptions(card);
    state.detailRange = ropts[ropts.length - 1];
    syncActiveCard();
    renderDetail();
    mountDetail();
    var host = byId('detail-panel');
    var closeBtn = host && host.querySelector('[data-detail-close]');
    if (closeBtn && closeBtn.focus) { try { closeBtn.focus({ preventScroll: true }); } catch (e) { /* ignore */ } }
  }

  function closeDetailOverlay() { closeDetail(); }

  function applyFilters() {
    closeDetail({ restoreFocus: false });
    renderFilterPills();
    renderCardWall();
  }

  function buildIndicatorBrief(card) {
    if (!card) return '';
    var g = groupOfCard(card) || {};
    var lines = [
      '【MacroRadar 指标底稿】' + cardQuestion(card) + ' —— ' + card.name + '（' + card.enName + '）',
      '分组：' + (g.label || '') + ' · 数据截至：' + card.asOf + '（' + card.frequency + '）',
      '读数：' + card.value + ' ｜ 近 ' + card.percentileWindow + ' 年历史分位：' + card.percentile + '% · ' + card.zone,
      '变化：' + deltaPlainLine(card) + '（' + ((card.delta && card.delta.trend) || '区间震荡') + '）',
    ];
    if (card.take) lines.push('一句话解读：' + card.take);
    lines = lines.concat([
      '区间统计：' + card.statsNote,
      '定义：' + card.definition,
      '常见解读：' + card.historyNote,
      '数据源：' + card.source + '（' + card.seriesId + '）',
      '原始来源：' + card.sourceUrl,
      '',
      '定位：仅整理公开数据与历史分位，不构成任何买卖建议或投资预测。'
    ]);
    return lines.join('\n');
  }

  // ==================== 4. 关注作者 / 关于 / 数据说明 ====================
  function renderFollow() {
    var cfg = state.site || {};
    var channels = (cfg.channels || []).filter(function (c) { return c && c.url; });
    var zone = byId('follow-zone');
    var foot = byId('footer-follow');
    var author = cfg.author || 'xhly92';
    if (zone) {
      var links = channels.map(function (c) {
        var ext = /^https?:/.test(c.url) ? ' target="_blank" rel="noopener noreferrer"' : '';
        return '<a href="' + esc(c.url) + '"' + ext + ' class="panel-follow-link" title="' + esc(c.desc || '') + '">' + esc(c.name) + ' <span class="opacity-60">' + esc(c.handle || '') + '</span></a>';
      }).join('');
      zone.innerHTML = '<div class="panel-follow">' +
        '<div class="panel-follow-text"><strong>关注作者 ' + esc(author) + '</strong><span>每周数据快照自动生成一篇可直接发布的短文；渠道与源码都公开。</span></div>' +
        '<div class="panel-follow-actions">' + links +
          (state.socialPost ? '<button type="button" data-copy-social-post class="panel-follow-btn">复制本周短文</button>' : '') +
          '<button type="button" data-goto-about class="panel-follow-btn">关于作者 →</button>' +
        '</div></div>';
    }
    if (foot) {
      var flinks = channels.filter(function (c) { return c.primary !== false; }).map(function (c) {
        var ext = /^https?:/.test(c.url) ? ' target="_blank" rel="noopener noreferrer"' : '';
        return '<a href="' + esc(c.url) + '"' + ext + ' class="text-indigo-600 dark:text-indigo-400 hover:underline">' + esc(c.name) + '</a>';
      }).join('<span class="text-slate-300 dark:text-slate-700">·</span>');
      foot.innerHTML = '<div class="flex flex-wrap items-center gap-2 text-xs text-slate-500 dark:text-slate-400">' +
        '<span>作者 <strong class="text-slate-700 dark:text-slate-200">' + esc(author) + '</strong></span>' +
        '<span class="text-slate-300 dark:text-slate-700">·</span>' + flinks +
        '<span class="text-slate-300 dark:text-slate-700">·</span>' +
        '<button type="button" data-goto-about class="text-indigo-600 dark:text-indigo-400 hover:underline">关于作者</button>' +
        '<span class="text-slate-300 dark:text-slate-700">·</span>' +
        '<button type="button" data-goto-method class="text-indigo-600 dark:text-indigo-400 hover:underline">数据说明与来源</button>' +
      '</div>';
      var fb = byId('footer-brand');
      if (fb) fb.textContent = (cfg.brand || 'MacroRadar 美股宏观与市场水位面板');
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
      '<div class="panel-box p-5 sm:p-7">' +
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
        '<div class="panel-box p-5">' +
          '<h2 class="text-base font-semibold text-slate-900 dark:text-white mb-2">我是谁</h2>' +
          '<p class="text-sm text-slate-600 dark:text-slate-300 leading-relaxed">' + esc(ab.who || '') + '</p>' +
          '<h3 class="text-sm font-semibold text-slate-900 dark:text-white mt-4 mb-2">为什么做这个站</h3>' +
          '<p class="text-sm text-slate-600 dark:text-slate-300 leading-relaxed">' + esc(ab.why || '') + '</p>' +
        '</div>' +
        '<div class="panel-box p-5">' +
          '<h2 class="text-base font-semibold text-slate-900 dark:text-white mb-2">做站原则</h2>' +
          '<ul class="space-y-2 text-sm text-slate-600 dark:text-slate-300 leading-relaxed list-disc pl-5">' +
            (ab.philosophy || []).map(function (t) { return '<li>' + esc(t) + '</li>'; }).join('') +
          '</ul>' +
        '</div>' +
      '</div>' +
      '<div class="panel-box p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-3">' +
        '<div>' +
          '<h2 class="text-base font-semibold text-slate-900 dark:text-white">把标尺公开，把决策留给你</h2>' +
          '<p class="text-xs text-slate-500 dark:text-slate-400 mt-1 leading-relaxed">数据与分位算法全部公开，欢迎在 GitHub 或邮箱纠错。' + (state.socialPost ? '本周数据短文已生成，可直接复制发布。' : '') + '</p>' +
        '</div>' +
        '<div class="flex flex-wrap gap-2 shrink-0">' +
          (state.socialPost ? '<button type="button" data-copy-social-post class="px-3.5 py-2 rounded-lg text-xs font-medium bg-slate-900 hover:bg-slate-800 dark:bg-indigo-600 dark:hover:bg-indigo-500 text-white">复制本周短文</button>' : '') +
          '<button type="button" data-goto-method class="px-3.5 py-2 rounded-lg text-xs font-medium bg-slate-100 dark:bg-slate-800 text-slate-700 dark:text-slate-200 hover:bg-slate-200 dark:hover:bg-slate-700">数据说明与来源 →</button>' +
        '</div>' +
      '</div>' +
      '<p class="text-xs text-slate-400 dark:text-slate-500 px-1">' + esc(ab.disclaimer || '') + '</p>';
  }

  function renderNotes() {
    var host = byId('method-content');
    if (!host) return;
    if (!state.panel) {
      host.innerHTML = '<div class="panel-box p-8 text-center text-sm text-slate-500">数据尚未加载，请稍后重试。</div>';
      return;
    }
    var p = state.panel;
    var n = p.notes || {};
    var sourcesHtml = (n.sources || []).map(function (s) {
      return '<a href="' + esc(s.url) + '" target="_blank" rel="noopener noreferrer" class="panel-source-item">' +
        '<span class="panel-source-name">' + esc(s.name) + ' ↗</span>' +
        '<span class="panel-source-use">' + esc(s.use) + '</span></a>';
    }).join('');
    var rows = allCards().map(function (card) {
      var g = groupOfCard(card) || {};
      return '<tr>' +
        '<td><button type="button" data-jump-card="' + esc(card.id) + '" class="note-link">' + esc(card.name) + ' <span class="text-slate-400 dark:text-slate-500 font-normal">' + esc(card.enName) + '</span></button></td>' +
        '<td>' + horizonBadgeHtml(card) + '</td>' +
        '<td>' + esc(g.label || '') + '</td>' +
        '<td><a href="' + esc(card.sourceUrl) + '" target="_blank" rel="noopener noreferrer" class="note-link">' + esc(card.seriesId) + ' ↗</a><div class="text-[10px] text-slate-400 dark:text-slate-500">' + esc(card.source) + '</div></td>' +
        '<td>' + esc(card.frequency) + '</td>' +
        '<td>近 ' + card.percentileWindow + ' 年</td>' +
        '<td>' + esc(card.asOf) + '</td>' +
      '</tr>';
    }).join('');
    host.innerHTML =
      '<div class="panel-box p-5 sm:p-6">' +
        '<div class="flex flex-col sm:flex-row sm:items-start justify-between gap-4">' +
          '<div>' +
            '<h2 class="text-lg font-bold text-slate-900 dark:text-white">数据说明与来源</h2>' +
            '<p class="text-sm text-slate-600 dark:text-slate-300 mt-2 leading-relaxed max-w-3xl">' + esc(n.positioning || '') + '</p>' +
          '</div>' +
          '<div class="flex flex-wrap gap-2 shrink-0">' +
            '<button type="button" data-copy-digest class="px-3.5 py-2 rounded-lg text-xs font-medium bg-slate-900 hover:bg-slate-800 dark:bg-indigo-600 dark:hover:bg-indigo-500 text-white">复制全部指标底稿</button>' +
            '<a href="feed.xml" target="_blank" rel="noopener noreferrer" class="px-3.5 py-2 rounded-lg text-xs font-medium bg-slate-100 dark:bg-slate-800 text-slate-700 dark:text-slate-200 hover:bg-slate-200 dark:hover:bg-slate-700">RSS 数据快照</a>' +
          '</div>' +
        '</div>' +
      '</div>' +
      '<div class="grid grid-cols-1 lg:grid-cols-2 gap-4">' +
        '<div class="panel-box p-5"><h3 class="panel-note-h">分位与区间怎么算</h3><p class="panel-note-p">' + esc(n.percentile || '') + '</p></div>' +
        '<div class="panel-box p-5"><h3 class="panel-note-h">状态胶囊与刻度词</h3><p class="panel-note-p">' + esc(n.zones || '') + '</p></div>' +
        '<div class="panel-box p-5"><h3 class="panel-note-h">更新机制与容错</h3><p class="panel-note-p">' + esc(n.updates || '') + '</p></div>' +
        '<div class="panel-box p-5"><h3 class="panel-note-h">使用边界</h3><p class="panel-note-p">本站不提供买卖建议、目标价、仓位建议或策略预测，也不做收益或回撤承诺。历史分位与同类读数后的表现分布只是对历史数据的客观描述，历史表现不代表未来。</p></div>' +
      '</div>' +
      '<div class="panel-box p-5 sm:p-6"><h3 class="panel-note-h">数据源</h3><div class="panel-sources">' + sourcesHtml + '</div></div>' +
      '<div class="panel-box p-5 sm:p-6">' +
        '<h3 class="panel-note-h">指标清单（' + allCards().length + ' 项）</h3>' +
        '<div class="panel-table-wrap"><table class="panel-table"><thead><tr><th>指标</th><th>周期</th><th>分组</th><th>数据源与代码</th><th>频率</th><th>分位窗口</th><th>数据截至</th></tr></thead><tbody>' + rows + '</tbody></table></div>' +
        '<p class="text-[11px] text-slate-400 dark:text-slate-500 mt-3">注：分位窗口按该指标可得历史自动截取（最长 30 年）；CNN 恐慌贪婪指数公开接口仅提供约 1 年历史，因此其分位窗口为近 1 年。</p>' +
      '</div>' +
      '<p class="text-xs text-slate-400 dark:text-slate-500 px-1">' + esc((p.meta && p.meta.disclaimer) || '') + '</p>';
  }

  // ==================== 5. 13F 机构异动（SEC EDGAR 实时抓取） ====================
  function instBook() { return (state.inst13f && state.inst13f.institutions) || {}; }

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
    var host = byId('inst-tabs');
    if (!host) return;
    if (!keys.length) { host.innerHTML = ''; renderInstMeta(); return; }
    if (!state.inst || !inst[state.inst]) state.inst = keys[0];
    host.innerHTML = keys.map(function (key) {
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
    var main, sub;
    if (ticker) {
      main = '<span class="font-mono text-sm font-bold text-slate-900 dark:text-white leading-none" title="' + titleAttr + '">' + esc(ticker) + '</span>';
      sub = '<div class="text-[11px] text-slate-500 dark:text-slate-400 mt-1 leading-snug">' + esc(it.issuer) + '</div>';
    } else {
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
        '<span class="text-[11px] px-2 py-0.5 rounded-full font-medium ' + badgeCls + ' whitespace-nowrap">' + esc(count) + '</span>' +
      '</div>' +
      '<div class="space-y-2.5">' +
        (items.length ? items.map(renderItem).join('') : '<div class="p-3 text-xs text-slate-400 dark:text-slate-500">' + esc(emptyText) + '</div>') +
      '</div></div>';
  }

  function renderInstitution(instKey) {
    var host = byId('inst-content-container');
    if (!host) return;
    var inst = instBook();
    var keys = Object.keys(inst);
    var data = inst[instKey] || inst[keys[0]];
    if (!data) {
      host.innerHTML = state.inst13f
        ? '<div class="rounded-2xl bg-white dark:bg-card-dark border border-slate-200/90 dark:border-slate-800 p-8 text-center text-sm text-slate-500">13F 数据尚未生成或加载失败：请通过本地服务器或线上地址访问，或运行 <code class="font-mono text-xs">python etl/fetch_13f.py</code> 后刷新。</div>'
        : '<div class="rounded-2xl bg-white dark:bg-card-dark border border-slate-200/90 dark:border-slate-800 p-8 text-center text-sm text-slate-500">13F 数据加载中……</div>';
      return;
    }
    state.inst = data.id || instKey;
    var aumChg = data.aumChangePct;
    var aumSub = (aumChg === null || aumChg === undefined) ? '较上季 —' : '较上季 ' + (aumChg >= 0 ? '+' : '') + Number(aumChg).toFixed(1) + '%';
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
        '</div>' +
      '</div>' +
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
          '<span class="text-[11px] text-slate-400 tabular-nums">按季末市值排序 · 合计占组合 ' + topSum.toFixed(1) + '%</span>' +
        '</div>' +
        '<div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">' +
          tops.map(function (it) {
            var tickerHtml = it.ticker ? '<span class="font-mono text-sm font-bold text-slate-900 dark:text-white leading-none" title="' + esc(it.issuer + ' · CUSIP ' + it.cusip) + '">' + esc(it.ticker) + '</span>' : '';
            var nameCls = it.ticker ? 'text-[11px] text-slate-500 dark:text-slate-400 truncate' : 'text-xs font-semibold text-slate-800 dark:text-slate-100';
            return '<div class="p-3 rounded-xl bg-slate-50 dark:bg-slate-900/60 border border-slate-100 dark:border-slate-800">' +
              '<div class="flex items-center justify-between text-[10px] text-slate-400 font-mono"><span>#' + esc(it.rank) + '</span><span>' + esc(it.valueLabel) + '</span></div>' +
              '<div class="mt-1.5 flex items-baseline gap-1.5 min-w-0">' + tickerHtml + '<span class="' + nameCls + ' leading-snug">' + esc(it.issuer) + '</span></div>' +
              '<div class="mt-2 flex items-center justify-between gap-2">' +
                '<span class="text-[10px] px-1.5 py-0.5 rounded font-medium ' + instTypeBadge(it.type) + '">' + esc(it.type) + '</span>' +
                '<span class="text-base font-bold tabular-nums text-slate-900 dark:text-white">' + esc(it.weight) + '</span>' +
              '</div></div>';
          }).join('') +
        '</div></div>';
    }
    host.innerHTML = html;
    renderInstTabs();
  }

  // ==================== 6. AI 产业链图谱（结构化静态数据） ====================
  function renderAiChain() {
    var nodes = extras.aiChain || [];
    var meta = extras.aiMeta || {};
    if (byId('ai-title') && meta.title) byId('ai-title').textContent = meta.title;
    if (byId('ai-subtitle') && meta.subtitle) byId('ai-subtitle').textContent = meta.subtitle;
    if (byId('ai-meta-badge')) byId('ai-meta-badge').textContent = meta.badge || '结构化静态维护';
    if (byId('ai-meta-note')) {
      byId('ai-meta-note').textContent = [meta.note || '', meta.updatedLabel ? '数据维护：' + meta.updatedLabel : ''].filter(Boolean).join(' · ');
    }
    if (!byId('ai-detail-panel')) return;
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
          '<span class="text-[10px] px-1.5 py-0.5 rounded ' + (sel ? 'bg-white/15 text-white' : 'bg-white dark:bg-slate-800 text-slate-500 dark:text-slate-400') + '">' + esc(node.tag) + '</span>' +
        '</div>' +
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

  // ==================== 7. 导出图卡 ====================
  function applyExportCanvasClass() {
    var canvas = byId('export-card-canvas');
    if (!canvas) return;
    var base = 'export-canvas tone-' + (state.exportTone || 'slate') + ' rounded-2xl text-white p-6 shadow-xl border border-slate-700/80 flex flex-col justify-between transition-all duration-300';
    if (state.exportRatio === '3:4') canvas.className = base + ' is-portrait w-full max-w-[400px] min-h-[560px]';
    else canvas.className = base + ' w-full max-w-[700px]';
  }

  function renderExportPreview() {
    var card = selectedCard();
    if (!card) return;
    var g = groupOfCard(card) || {};
    state.exportTone = card.tone;
    applyExportCanvasClass();
    byId('export-date').textContent = '数据截至 ' + card.asOf;
    byId('export-name').textContent = cardQuestion(card);
    byId('export-en').textContent = card.name + ' · ' + card.enName;
    byId('export-value').textContent = card.value;
    var pctTxt = card.percentile <= 0 ? '<1%' : (card.percentile >= 100 ? '>99%' : card.percentile + '%');
    byId('export-chip').textContent = (g.label || '') + ' · 近 ' + card.percentileWindow + ' 年 ' + pctTxt + ' 分位 · ' + card.zone;
    byId('export-delta').textContent = deltaLine(card);
    byId('export-gauge').innerHTML = gaugeHtml(card);
    var L = (card.hist && card.hist.labels) || [], V = (card.hist && card.hist.values) || [];
    if (L.length > 120) { L = L.slice(-120); V = V.slice(-120); }
    byId('export-chart').innerHTML = buildLineChart(L, V, card, { width: 320, height: 130, compact: true });
    byId('export-definition').textContent = '【定义】' + card.definition;
    byId('export-stats').textContent = '【历史标尺】' + card.statsNote;
    byId('export-source').textContent = '数据源：' + card.source + ' · ' + card.frequency + ' · 截至 ' + card.asOf;
    byId('export-watermark-preview').textContent = state.watermark || DEFAULT_WATERMARK;
    byId('watermark-input').value = state.watermark || DEFAULT_WATERMARK;
  }

  function openExportModal() {
    renderExportPreview();
    var modal = byId('export-modal');
    modal.classList.remove('hidden');
    modal.classList.add('flex');
  }

  function closeExportModal() {
    var modal = byId('export-modal');
    if (!modal) return;
    modal.classList.add('hidden');
    modal.classList.remove('flex');
  }

  function setExportRatio(ratio) {
    state.exportRatio = ratio === '3:4' ? '3:4' : '16:9';
    applyExportCanvasClass();
    var btn16 = byId('ratio-btn-16-9'), btn34 = byId('ratio-btn-3-4');
    var activeCls = 'px-3 py-1.5 rounded-lg text-xs font-medium bg-slate-900 text-white dark:bg-indigo-600 transition-all';
    var idleCls = 'px-3 py-1.5 rounded-lg text-xs font-medium bg-white dark:bg-slate-800 text-slate-600 dark:text-slate-300 border border-slate-200 dark:border-slate-700 transition-all';
    if (btn16) btn16.className = state.exportRatio === '16:9' ? activeCls : idleCls;
    if (btn34) btn34.className = state.exportRatio === '3:4' ? activeCls : idleCls;
    renderExportPreview();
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
    var card = selectedCard();
    window.modernScreenshot.domToPng(el, { scale: 2 }).then(function (dataUrl) {
      var a = document.createElement('a');
      var datePart = String((card && card.asOf) || '').slice(0, 10) || 'today';
      var fname = 'MacroRadar_' + datePart + '_' + ((card && card.id) || 'indicator') + '_' + state.exportRatio.replace(':', 'x') + '.png';
      a.href = dataUrl;
      a.download = fname;
      document.body.appendChild(a);
      a.click();
      a.remove();
      showToast('已导出高清 PNG：' + fname);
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
    // 默认深色（与产品主视觉一致）；用户手动切换后持久化
    setTheme(saved === 'light' ? 'light' : 'dark', false);
  }

  function setTheme(theme, persist) {
    var dark = theme === 'dark';
    document.documentElement.classList.toggle('dark', dark);
    var meta = document.querySelector('meta[name="theme-color"]');
    if (meta) meta.setAttribute('content', dark ? '#070d16' : '#f4f7fb');
    if (persist !== false) {
      try { localStorage.setItem('mr-theme', dark ? 'dark' : 'light'); } catch (e) { /* ignore */ }
    }
  }

  function toggleTheme() {
    setTheme(document.documentElement.classList.contains('dark') ? 'light' : 'dark');
  }

  var TABS = ['macro', '13f', 'ai', 'method', 'about'];
  function switchMainTab(name) {
    if (TABS.indexOf(name) === -1) name = 'macro';
    TABS.forEach(function (t) {
      var view = byId('view-' + t);
      if (view) view.classList.toggle('hidden', t !== name);
    });
    Array.prototype.forEach.call(document.querySelectorAll('[data-tab]'), function (btn) {
      btn.classList.toggle('is-active', btn.dataset.tab === name);
    });
    state.tab = name;
    if (name !== 'macro') closeDetailOverlay();
    try {
      var target = name === 'macro' ? location.pathname + location.search : ('#' + name);
      history.replaceState(null, '', target);
    } catch (e) { /* ignore */ }
    window.scrollTo(0, 0);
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
    if (!toast) return;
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
  function closeOverlaysOnEscape() {
    var modal = byId('export-modal');
    if (modal && !modal.classList.contains('hidden')) { closeExportModal(); return; }
    if (byId('detail-panel') && byId('detail-panel').classList.contains('is-open')) closeDetailOverlay();
  }

  function bindStaticEvents() {
    var themeBtn = byId('theme-toggle');
    if (themeBtn) themeBtn.addEventListener('click', toggleTheme);

    var refreshBtn = byId('refresh-btn');
    if (refreshBtn) refreshBtn.addEventListener('click', function () { refreshData(true); });

    var search = byId('panel-search');
    if (search) {
      search.addEventListener('input', function () {
        state.search = search.value || '';
        applyFilters();
      });
      search.addEventListener('keydown', function (e) {
        if (e.key === 'Escape') { search.value = ''; state.search = ''; applyFilters(); }
      });
    }

    var pills = byId('filter-pills');
    if (pills) {
      pills.addEventListener('click', function (e) {
        var btn = e.target.closest('[data-group]');
        if (!btn) return;
        state.activeGroup = btn.dataset.group;
        applyFilters();
      });
    }

    var viewSwitch = byId('view-switch');
    if (viewSwitch) {
      viewSwitch.addEventListener('click', function (e) {
        var btn = e.target.closest('[data-view]');
        if (!btn) return;
        var next = btn.dataset.view === 'all' ? 'all' : 'featured';
        if (state.cardView === next) return;
        state.cardView = next;
        try { localStorage.setItem('mr-card-view', next); } catch (err) { /* ignore */ }
        closeDetail({ restoreFocus: false });
        renderViewSwitch();
        renderFilterPills();
        renderCardWall();
      });
    }

    var groupsHost = byId('panel-groups');
    if (groupsHost) {
      groupsHost.addEventListener('click', function (e) {
        var cardBtn = e.target.closest('[data-card-id]');
        if (cardBtn) openDetail(cardBtn.dataset.cardId);
      });
    }

    var backdrop = byId('detail-backdrop');
    if (backdrop) backdrop.addEventListener('click', function () { closeDetail(); });

    var detail = byId('detail-panel');
    if (detail) {
      detail.addEventListener('click', function (e) {
        // 弹窗内点击由下方逻辑处理，阻止冒泡避免被“点击外部关闭”误判（区间切换会重绘按钮导致目标脱离文档）
        e.stopPropagation();
        if (e.target === detail) { closeDetailOverlay(); return; }
        var closeBtn = e.target.closest('[data-detail-close]');
        if (closeBtn) { closeDetailOverlay(); return; }
        var rangeBtn = e.target.closest('[data-range]');
        if (rangeBtn) { state.detailRange = rangeBtn.dataset.range; renderDetail(); return; }
        var copyBtn = e.target.closest('[data-copy-indicator]');
        if (copyBtn) { copyText(buildIndicatorBrief(selectedCard()), '已复制指标底稿，可直接粘贴给 AI 或笔记'); return; }
        var exportBtn = e.target.closest('[data-open-export]');
        if (exportBtn) { openExportModal(); return; }
      });
      // 模态弹窗内 Tab 焦点循环
      detail.addEventListener('keydown', function (e) {
        if (e.key !== 'Tab' || !state.detailOpen) return;
        var items = detail.querySelectorAll('button, a[href], input, select, textarea, [tabindex]:not([tabindex="-1"])');
        if (!items.length) return;
        var first = items[0], last = items[items.length - 1];
        if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
        else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
      });
    }

    document.addEventListener('click', function (e) {
      if (!document.contains(e.target)) return;
      var tabEl = e.target.closest('[data-tab]');
      if (tabEl) {
        e.preventDefault();
        switchMainTab(tabEl.dataset.tab);
        return;
      }
      var goAbout = e.target.closest('[data-goto-about]');
      if (goAbout) { switchMainTab('about'); return; }
      var goMethod = e.target.closest('[data-goto-method]');
      if (goMethod) { switchMainTab('method'); return; }
      var social = e.target.closest('[data-copy-social-post]');
      if (social) {
        copyText(state.socialPost || '本周短文尚未生成', '已复制本周数据短文，可直接发布到公众号 / 小红书 / X');
        return;
      }
      var digest = e.target.closest('[data-copy-digest]');
      if (digest) {
        copyText(state.briefText || '数据底稿尚未生成', '已复制全部指标底稿');
        return;
      }
      var jump = e.target.closest('[data-jump-card]');
      if (jump) {
        var jumpCard = findCard(jump.dataset.jumpCard);
        // 从数据说明跳转到非精选卡片时，自动切到「全部」视图
        if (jumpCard && state.cardView === 'featured' && !isFeatured(jumpCard)) {
          state.cardView = 'all';
          try { localStorage.setItem('mr-card-view', 'all'); } catch (err2) { /* ignore */ }
          renderViewSwitch();
          renderFilterPills();
        }
        if (state.activeGroup !== 'all' && jumpCard && groupOfCard(jumpCard).id !== state.activeGroup) {
          state.activeGroup = 'all';
          renderFilterPills();
        }
        renderCardWall();
        switchMainTab('macro');
        openDetail(jump.dataset.jumpCard, { toggle: false });
        setTimeout(function () {
          var el = document.querySelector('[data-card-cell="' + jump.dataset.jumpCard + '"]');
          if (el && el.scrollIntoView) el.scrollIntoView({ behavior: 'smooth', block: 'center' });
        }, 40);
        return;
      }
      var closeModal = e.target.closest('[data-close-modal="export"]');
      if (closeModal) { closeExportModal(); return; }
      // 点击浮层和卡片以外的区域时收起详情
      if (state.detailOpen) {
        if (e.target.closest('#detail-panel')) return;
        if (e.target.closest('[data-card-cell]')) return;
        if (e.target.closest('#export-modal')) return;
        closeDetail();
      }
    });

    var instTabs = byId('inst-tabs');
    if (instTabs) {
      instTabs.addEventListener('click', function (e) {
        var btn = e.target.closest('[data-inst]');
        if (btn) renderInstitution(btn.dataset.inst);
      });
    }

    var aiNodes = byId('ai-nodes-container');
    if (aiNodes) {
      aiNodes.addEventListener('click', function (e) {
        var btn = e.target.closest('[data-ai-node]');
        if (btn) { state.aiNode = btn.dataset.aiNode; renderAiChain(); }
      });
    }

    var exportModal = byId('export-modal');
    if (exportModal) {
      exportModal.addEventListener('click', function (e) {
        if (e.target.id === 'export-modal') closeExportModal();
      });
    }

    var downloadBtn = byId('export-download-btn');
    if (downloadBtn) downloadBtn.addEventListener('click', downloadExportPng);

    var copyExport = byId('copy-export-brief-btn');
    if (copyExport) copyExport.addEventListener('click', function () {
      copyText(buildIndicatorBrief(selectedCard()), '已复制指标底稿，可直接粘贴给 AI 或笔记');
    });

    var openExport = byId('open-export-btn');
    if (openExport) openExport.addEventListener('click', openExportModal);

    Array.prototype.forEach.call(document.querySelectorAll('[data-ratio]'), function (btn) {
      btn.addEventListener('click', function () { setExportRatio(btn.dataset.ratio); });
    });

    var wm = byId('watermark-input');
    if (wm) {
      wm.addEventListener('input', function (e) {
        state.watermark = e.target.value || DEFAULT_WATERMARK;
        var prev = byId('export-watermark-preview');
        if (prev) prev.textContent = state.watermark;
        try { localStorage.setItem('mr-watermark', state.watermark); } catch (err) { /* ignore */ }
      });
    }

    document.addEventListener('keydown', function (e) {
      if (e.key === 'Escape') closeOverlaysOnEscape();
    });

    // 恢复水印（忽略早期模板占位水印）
    try {
      var savedWm = localStorage.getItem('mr-watermark');
      if (savedWm && savedWm.indexOf('你的投资专栏') === -1 && savedWm.indexOf('macroradar.io') === -1) {
        state.watermark = savedWm;
      }
    } catch (e) { /* ignore */ }
    if (wm) wm.value = state.watermark || DEFAULT_WATERMARK;
    if (byId('export-watermark-preview')) byId('export-watermark-preview').textContent = state.watermark || DEFAULT_WATERMARK;
  }

  // ==================== 10. 数据加载与启动 ====================
  async function fetchJson(url) {
    var res = await fetch(url, { cache: 'no-store' });
    if (!res.ok) throw new Error('HTTP ' + res.status);
    return res.json();
  }

  async function fetchText(url) {
    try {
      var res = await fetch(url, { cache: 'no-store' });
      if (!res.ok) return '';
      return await res.text();
    } catch (e) { return ''; }
  }

  async function refreshData(showMsg) {
    var pill = byId('sync-pill');
    var txt = byId('sync-pill-text');
    if (txt) txt.textContent = '正在同步最新数据…';
    if (pill) pill.classList.remove('is-stale');
    try {
      var qs = '?t=' + Date.now();
      var results = await Promise.all([
        fetchJson('data/panel.json' + qs),
        fetchText('data/daily_brief.txt' + qs),
        fetchText('data/social_post.txt' + qs)
      ]);
      if (!results[0] || !results[0].cards || !results[0].groups) throw new Error('数据格式异常');
      state.panel = results[0];
      state.briefText = results[1] || state.briefText;
      state.socialPost = results[2] || state.socialPost;
      if (!findCard(state.selectedId)) state.selectedId = null;
      renderHeaderMeta(); renderOverview(); renderViewSwitch(); renderFilterPills(); renderCardWall(); renderFollow(); renderNotes(); renderAbout();
      if (state.detailOpen) { renderDetail(); mountDetail(); }
      if (showMsg) showToast('已重新加载最新数据（' + ((state.panel.meta && state.panel.meta.updatedLabel) || '') + '）');
    } catch (err) {
      if (txt) txt.textContent = '同步失败，显示上次结果';
      if (pill) pill.classList.add('is-stale');
      if (showMsg) showToast('刷新失败，请稍后重试');
    }
  }

  function renderAll() {
    renderHeaderMeta();
    renderOverview();
    renderViewSwitch();
    renderFilterPills();
    renderCardWall();
    if (state.detailOpen) { renderDetail(); mountDetail(); }
    renderFollow();
    renderNotes();
    renderAbout();
    renderInstTabs();
    renderInstitution(state.inst || Object.keys(instBook())[0]);
    renderAiChain();
    var hash = String(location.hash || '').replace('#', '');
    if (hash === '13f' || hash === 'ai' || hash === 'method' || hash === 'about') switchMainTab(hash);
  }

  async function init() {
    initTheme();
    bindStaticEvents();
    // 默认只展示「精选 8 项」，用户手动切换后被记住
    try { state.cardView = localStorage.getItem('mr-card-view') === 'all' ? 'all' : 'featured'; } catch (e) { state.cardView = 'featured'; }
    var loaded = await Promise.all([
      fetchJson('data/panel.json').catch(function () { return null; }),
      fetchText('data/daily_brief.txt'),
      fetchText('data/social_post.txt')
    ]);
    state.panel = loaded[0];
    state.briefText = loaded[1] || '';
    state.socialPost = loaded[2] || '';
    renderAll();
    // 13F 数据体积较大且只服务于「机构 13F」页，放到宏观首屏渲染之后异步加载，避免拖慢首屏
    fetchJson('data/13f.json').catch(function () { return null; }).then(function (d) {
      state.inst13f = d;
      renderInstTabs();
      renderInstitution(state.inst || Object.keys(instBook())[0]);
    });
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
