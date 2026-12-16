/* 量化策略选股 —— 静态站点 SPA（无构建） */
(function () {
  'use strict';
  var site = null;
  var dataCache = {};
  const desk = createDesk({ $, computeMA, esc, num, pct, cls, fetchJson, head:renderPageHead, tabs:renderTabs, expandChart, activeName });
  let routeId=0;
  const chartObserver=new ResizeObserver(entries=>entries.forEach(({target})=>{
    if (target.clientWidth) window.echarts?.getInstanceByDom(target)?.resize();
  }));
  new MutationObserver(records=>records.forEach(record=>record.removedNodes.forEach(node=>{
    if (node.nodeType!==1) return;
    for(const el of [node,...node.querySelectorAll('[_echarts_instance_]')]) {
      if(el.isConnected || !el.hasAttribute('_echarts_instance_')) continue;
      chartObserver.unobserve(el);
      window.echarts?.getInstanceByDom(el)?.dispose();
    }
  }))).observe(document.body,{childList:true,subtree:true});

  function $(id) { return document.getElementById(id); }
  function esc(s) {
    if (s === null || s === undefined) return '';
    return String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  }
  function num(v, d) {
    if (v === null || v === undefined || v === '') return '';
    var n = Number(v);
    if (!isFinite(n)) return esc(v);
    return n.toFixed(d === undefined ? 2 : d);
  }
  function cls(v) {
    var n = Number(v);
    if (!isFinite(n)) return '';
    return n > 0 ? 'pos' : (n < 0 ? 'neg' : '');
  }
  function pct(v) {
    if (v === null || v === undefined || v === '') return '';
    var n = Number(v);
    if (!isFinite(n)) return esc(v);
    return (n > 0 ? '+' : '') + n.toFixed(2) + '%';
  }

  function fetchJson(url) {
    return fetch(url + '?t=' + Date.now()).then(function (r) {
      if (!r.ok) throw new Error('HTTP ' + r.status + ' ' + url);
      return r.json();
    });
  }
  function loadStrategyData(name, tab) {
    var key = name + '/' + tab;
    if (dataCache[key]) return Promise.resolve(dataCache[key]);
    return fetchJson('data/' + name + '/' + tab + '.json').then(function (d) {
      dataCache[key] = d;
      return d;
    });
  }

  /* ---------- 路由 ---------- */
  function parseRoute() {
    var h = (location.hash || '#/').replace(/^#\/?/, '');
    var parts = h.split('/').filter(Boolean);
    return { name: parts[0] || '', tab: parts[1] || 'selection' };
  }
  function firstStrategyName() {
    var arr = (site && site.strategies) || [];
    return arr.length ? arr[0].name : '';
  }
  function activeName() {
    var r = parseRoute();
    return r.name || 'market';
  }
  function findMeta(name) {
    var arr = (site && site.strategies) || [];
    for (var i = 0; i < arr.length; i++) if (arr[i].name === name) return arr[i];
    return null;
  }

  /* ---------- 侧边栏 ---------- */
  function renderNav() {
    var nav = $('nav');
    nav.innerHTML = '';
    var cur = activeName();
    var mk = document.createElement('button');
    mk.className = 'nav-item' + (cur === 'market' ? ' active' : '');
    mk.innerHTML = '<span>大盘 / 板块 / 概念</span>';
    mk.onclick = function () { location.hash = '#/market'; };
    nav.appendChild(mk);
    const lab=document.createElement('button');
    lab.className='nav-item'+(cur==='lab'?' active':'');
    lab.textContent='策略对照';
    lab.onclick=()=>location.hash='#/lab';
    nav.appendChild(lab);
    const find=document.createElement('input');
    find.className='nav-filter';
    find.placeholder='筛选策略或来源';
    find.setAttribute('aria-label','筛选策略');
    nav.appendChild(find);
    const title=document.createElement('div');
    title.className='group-title';
    title.textContent='主板策略';
    nav.appendChild(title);
    function folder(label) {
      const el=document.createElement('details'), head=document.createElement('summary');
      el.className='nav-folder';
      head.textContent=label;
      el.appendChild(head);
      return el;
    }
    const refs=folder('参考策略'), groups=new Map();
    (site.strategies || []).forEach(s=>{
      let parent=nav;
      if (s.reference) {
        if (!groups.has(s.reference)) {
          const group=folder(s.reference);
          groups.set(s.reference,group);
          refs.appendChild(group);
        }
        parent=groups.get(s.reference);
        if (s.name===cur) refs.open=parent.open=true;
      }
      const b=document.createElement('button');
      b.dataset.strategy=[s.display,s.name,s.reference].join(' ').toLowerCase();
      b.className='nav-item'+(s.name===cur?' active':'');
      const label=(s.display||s.name).replace(/^参考·/,'').replace(/[(](Sequoia-X|KHunter)[)]$/,'').replace('KHunter·','');
      b.innerHTML='<span>'+esc(label)+'</span>'+(s.reference?'':'<span class="cnt">'+esc(s.selection_count??'')+'</span>');
      b.onclick=()=>{location.hash='#/'+s.name+(s.research_only?'/study':'');};
      parent.appendChild(b);
    });
    if (groups.size) nav.appendChild(refs);
    find.oninput=()=>{
      const q=find.value.trim().toLowerCase();
      nav.querySelectorAll('[data-strategy]').forEach(b=>{b.hidden=!b.dataset.strategy.includes(q);});
      for (const el of [...groups.values(),refs]) {
        el.hidden=!el.querySelector('[data-strategy]:not([hidden])');
        el.open=q ? !el.hidden : !!el.querySelector('.active');
      }
    };
    $('foot').textContent = '数据日 ' + (site.data_date || '?') + ' · 生成 ' + (site.generated_at || '') + ' · 池 ' + (site.universe || '');
  }

  /* ---------- 图表公共 ---------- */
  function computeMA(closes, n) {
    var out = [];
    for (var i = 0; i < closes.length; i++) {
      if (i < n - 1) { out.push(null); continue; }
      var s = 0;
      for (var j = i - n + 1; j <= i; j++) s += closes[j];
      out.push(+(s / n).toFixed(3));
    }
    return out;
  }
  function marksToPoints(kline, marks) {
    var pts = [];
    (marks || []).forEach(function (m) {
      var i = kline.dates.indexOf(m.date);
      if (i < 0) return;
      var y = (m.price !== null && m.price !== undefined) ? m.price : kline.high[i];
      pts.push({ name: m.label, coord: [kline.dates[i], y], value: m.label,
                 itemStyle: { color: m.color || '#f59e0b' } });
    });
    return pts;
  }
  function klineOption(kline, opts) {
    opts = opts || {};
    if (!window.echarts || !kline || !kline.dates || !kline.dates.length) return null;
    var cats = kline.dates;
    var vals = [];
    for (var i = 0; i < cats.length; i++) {
      vals.push([kline.open[i], kline.close[i], kline.low[i], kline.high[i]]);
    }
    var maSeries = [];
    if (kline.ma && typeof kline.ma === 'object') {
      Object.keys(kline.ma).forEach(function (p) {
        maSeries.push({ name: 'MA' + p, type: 'line', data: kline.ma[p], symbol: 'none',
                        lineStyle: { width: 1, color: ({10:'#d97706',20:'#2563eb',250:'#8b5cf6'})[p] || '#2563eb' } });
      });
    } else {
      maSeries.push({ name: 'MA5', type: 'line', data: computeMA(kline.close, 5), symbol: 'none',
                      lineStyle: { width: 1, color: '#f59e0b' } });
      maSeries.push({ name: 'MA20', type: 'line', data: computeMA(kline.close, 20), symbol: 'none',
                      lineStyle: { width: 1, color: '#2563eb' } });
    }
    var benchSeries = null;
    if (opts.benchmark && opts.benchmark.dates && opts.benchmark.close) {
      var bmap = {};
      for (var j = 0; j < opts.benchmark.dates.length; j++) bmap[opts.benchmark.dates[j]] = opts.benchmark.close[j];
      var baseB = null, baseS = null;
      for (var k = 0; k < cats.length; k++) {
        if (bmap[cats[k]] !== undefined) { baseB = bmap[cats[k]]; baseS = kline.close[k]; break; }
      }
      if (baseB) {
        var scaled = cats.map(function (d) {
          var b = bmap[d];
          return (b !== undefined && baseS) ? +(b / baseB * baseS).toFixed(3) : null;
        });
        benchSeries = { name: '沪深300(缩放)', type: 'line', data: scaled, symbol: 'none',
                        lineStyle: { width: 1.2, color: '#059669', type: 'dashed' } };
      }
    }
    var markPts = marksToPoints(kline, opts.marks);
    var markLines = (opts.lines || []).map(function (l) {
      return { yAxis: l.value, name: l.label, label: { formatter: l.label, fontSize: 10 } };
    });
    var candle = {
      type: 'candlestick', data: vals, itemStyle: {
        color: '#e11d48', color0: '#059669', borderColor: '#e11d48', borderColor0: '#059669'
      },
      markPoint: { data: markPts, label: { fontSize: 10 }, symbolSize: 40 },
      markLine: { symbol: 'none', silent: true, data: markLines }
    };
    var series = [candle].concat(maSeries);
    if (benchSeries) series.push(benchSeries);
    series.push({
      name: '成交量', type: 'bar', xAxisIndex: 1, yAxisIndex: 1,
      data: kline.volume,
      itemStyle: { color: function (p) { return kline.close[p.dataIndex] >= kline.open[p.dataIndex] ? '#e11d48' : '#059669'; } }
    });
    return {
      animation: false,
      tooltip: { trigger: 'axis', axisPointer: { type: 'cross' } },
      legend: { data: (opts.legend || ['K线'].concat(maSeries.map(function (m) { return m.name; })).concat(benchSeries ? [benchSeries.name] : [])), top: 0, textStyle: { fontSize: 10 } },
      grid: [{ left: 56, right: 18, top: 26, height: '54%' }, { left: 56, right: 18, top: '75%', height: '15%' }],
      xAxis: [{ type: 'category', data: cats, gridIndex: 0, boundaryGap: true, axisLabel: { show: false } },
              { type: 'category', data: cats, gridIndex: 1, axisLabel: { fontSize: 10, hideOverlap: true, formatter: function (v) { return String(v).slice(5); } } }],
      yAxis: [{ scale: true, gridIndex: 0 }, { gridIndex: 1, axisLabel: { show: false }, splitLine: { show: false } }],
      dataZoom: [{ type: 'inside', xAxisIndex: [0, 1], start: opts.marks?.length ? 0 : 35, end: 100 }],
      series: series
    };
  }
  function intradayOption(intra) {
    var cats = intra.times.map(function (t) { return t.slice(0, 2) + ':' + t.slice(2); });
    return {
      animation: false,
      tooltip: { trigger: 'axis' },
      grid: { left: 46, right: 14, top: 16, bottom: 22 },
      xAxis: { type: 'category', data: cats },
      yAxis: { scale: true },
      series: [
        { type: 'line', data: intra.close, symbol: 'none', lineStyle: { color: '#2563eb', width: 1.2 }, areaStyle: { opacity: 0.08 } },
        { type: 'line', data: intra.high, symbol: 'none', lineStyle: { color: '#e11d48', width: 0.8, opacity: 0.5 } },
        { type: 'line', data: intra.low, symbol: 'none', lineStyle: { color: '#059669', width: 0.8, opacity: 0.5 } }
      ]
    };
  }
  function ensureChart(div, opt) {
    if (!window.echarts || !opt) return null;
    var ch = window.echarts.getInstanceByDom(div);
    if (!ch) { ch = window.echarts.init(div); chartObserver.observe(div); }
    ch.setOption(opt, true);
    return ch;
  }
  function chartPanel(title, height) {
    var p = document.createElement('div');
    p.className = 'panel chart-panel';
    if (title) {
      var h = document.createElement('div');
      h.className = 'chart-title';
      h.textContent = title;
      p.appendChild(h);
    }
    var d = document.createElement('div');
    d.className = 'chart';
    d.style.height = (height || 320) + 'px';
    p.appendChild(d);
    return { panel: p, div: d };
  }

  /* ---------- 页面头部 / 标签 ---------- */
  function renderPageHead(meta) {
    var head = document.createElement('div');
    head.className = 'page-head';
    head.innerHTML = '<div><h1>' + esc(meta.display || meta.name) + '</h1>' +
      '<div class="sub">' + (meta.reference ? '参考策略 / '+esc(meta.reference)+' · 不参与日更 · ' : '') + (meta.research_only?'研究版本 ':'选股版本 ')+esc(meta.version || '未标号') +
      (meta.data_date ? ' · 数据日 ' + esc(meta.data_date) : '') +
      (meta.selection_date && meta.selection_date !== meta.data_date ? ' · 选股更新至 ' + esc(meta.selection_date) : '') +
      (meta.history_total ? ' · 历史 ' + meta.history_total + ' 天' : '') + '</div></div>';
    return head;
  }
  function renderTabs(meta, tab) {
    var wrap = document.createElement('div');
    wrap.className = 'tabs';
    var tabs = [
      ['selection', meta.reference?'归档选股':'当日选股'],
      ['history', '历史选股'],
      ['tracking', '后续走势'],
      ['changes', '命中变化'],
      ...(meta.study ? [['study', '回测与版本']] : [['backtest', '历史回测']])
    ];
    if(meta.research_only) tabs=tabs.filter(t=>t[0]==='study');
    tabs.forEach(function (t) {
      var b = document.createElement('button');
      b.className = 'tab' + (tab === t[0] ? ' active' : '');
      b.textContent = t[1];
      if (t[0] === 'backtest') b.disabled = !(meta.has_backtest || meta.name === 'offensive_intraday');
      if (t[0] === 'tracking') b.disabled = !meta.tracking;
      if (t[0] === 'history') b.disabled = !(meta.history_total);
      b.onclick = function () {
        location.hash = '#/' + meta.name + (t[0] === 'selection' ? '' : '/' + t[0]);
      };
      wrap.appendChild(b);
    });
    return wrap;
  }

  /* ---------- 内联 K 线表格 ---------- */
  function expandChart(stock, payload, mode) {
    var box = document.createElement('div');
    box.className = 'expand-box';
    if (!stock.kline) {
      box.textContent='正在加载日线…';
      desk.candles({...stock,day:stock.signal_date||stock.signal_date_||payload.scan_date})
        .then(chart=>box.replaceChildren(chart)).catch(err=>{box.textContent=err.message;});
      return box;
    }
    var marks, lines;
    if (mode === 'backtest') {
      marks = [];
      var r = stock;
      function add(d, l) { if (d) marks.push({ date: String(d).slice(0, 10), label: l }); }
      if (r.a_date) add(r.a_date, 'A板');
      if (r.signal_date_b) add(r.signal_date_b, 'B板');
      if (!r.signal_date_b && (r.signal_date || r.signal_date_)) add(r.signal_date || r.signal_date_, '信号');
      if (r.buy_date) add(r.buy_date, '买');
      if (r.exit_date || r.sell_date) add(r.exit_date || r.sell_date, '卖');
      if (r.f1_sell_date) add(r.f1_sell_date, '1日');
      lines = [];
      if (r.y_close) lines.push({ label: '昨收', value: Number(r.y_close) });
    } else {
      marks = stock.marks || [];
      lines = stock.lines || [];
    }
    var title = stock.code + ' ' + (stock.name || '');
    if (mode === 'backtest') {
      var bits = [];
      if (stock.buy_date) bits.push('买入 ' + stock.buy_date + '@' + num(stock.buy_price));
      var sd = stock.exit_date || stock.sell_date;
      if (sd) bits.push('卖出 ' + sd + '@' + num(stock.exit_price || stock.sell_price));
      if (stock.ret_pct !== undefined && stock.ret_pct !== '') bits.push('收益 ' + pct(stock.ret_pct));
      if (bits.length) title += ' · ' + bits.join(' ');
    } else if (stock.detail) {
      title += ' · ' + stock.detail;
    }
    var th = document.createElement('div');
    th.className = 'expand-title';
    th.textContent = title;
    box.appendChild(th);
    var cd = document.createElement('div');
    cd.className = 'chart';
    cd.style.height = '300px';
    box.appendChild(cd);
    setTimeout(function () {
      ensureChart(cd, klineOption(stock.kline, { marks: marks, lines: lines, benchmark: payload.benchmark }));
    }, 0);
    if (stock.intraday && stock.intraday.length) {
      stock.intraday.slice(0, 5).forEach(function (it) {
        var lbl = document.createElement('div');
        lbl.className = 'expand-sub';
        lbl.textContent = it.date + ' 分时';
        box.appendChild(lbl);
        var id = document.createElement('div');
        id.className = 'chart';
        id.style.height = '180px';
        box.appendChild(id);
        setTimeout(function () { ensureChart(id, intradayOption(it)); }, 0);
      });
    }
    return box;
  }

  function stockTable(stocks, meta, payload, mode) {
    var panel = document.createElement('div');
    panel.className = 'panel';
    var isBt = mode === 'backtest';
    var cols = isBt ? (payload.columns || []) : [];
    var prefer = ['code', 'name', 'signal_date', 'signal_date_b', 'a_date', 'buy_date', 'buy_price',
      'exit_date', 'exit_price', 'exit_reason', 'holding_days', 'ret_pct', 'forward_return_pct'];
    var show = [];
    if (isBt) {
      prefer.forEach(function (c) { if (cols.indexOf(c) >= 0) show.push(c); });
      cols.forEach(function (c) { if (show.indexOf(c) < 0) show.push(c); });
    }
    var wrap = document.createElement('div');
    wrap.className = 'tbl-wrap';
    var table = document.createElement('table');
    var html = '<thead><tr>';
    if (isBt) {
      show.forEach(function (c) { html += '<th' + (/ret|price|days|ratio|pct/.test(c) ? ' class="num"' : '') + '>' + esc(c) + '</th>'; });
      html += '<th>K线</th></tr></thead><tbody>';
    } else {
      html += '<th class="num">#</th><th>代码</th><th>名称</th><th class="num">'+(payload.source==='auction_live'?'开盘价':'现价')+'</th>' +
        '<th class="num">评分</th><th>说明</th><th>K线</th></tr></thead><tbody>';
    }
    stocks.forEach(function (s, i) {
        html += '<tr class="stock-row" data-i="' + i + '">';
        if (isBt) {
          show.forEach(function (c) {
            var v = s[c];
            var cell = (/ret_pct$|_pct$/.test(c)) ? pct(v) : (/\d/.test(String(v)) && /_price$|days|score|ratio/.test(c) ? num(v, 2) : esc(v));
            var klass = (/ret_pct$|_pct$/.test(c)) ? ' class="num ' + cls(v) + '"' : (/price|days|score|ratio/.test(c) ? ' class="num"' : '');
            html += '<td' + klass + '>' + cell + '</td>';
          });
          html += '<td><button class="btn js-expand" data-i="' + i + '">展开K线</button></td></tr>';
        } else {
          const v=s.values;
          const volume=payload.source==='auction_live' && v?.prev_auction_days && v.auction_volume!=null
            ? esc(v.volume_source||'竞价')+' '+num(v.auction_volume,0)+' 手 · 前 '+num(v.prev_auction_days,0)+' 日首笔均量 '+num(v.prev_auction_avg,2)+' 手'
            : '';
          html += '<td class="num">' + esc(s.rank || (i + 1)) + '</td>' +
            '<td><code>' + esc(s.code) + '</code></td>' +
            '<td><b>' + esc(s.name) + '</b><div class="industry">' + esc(s.industry||'') + '</div></td>' +
            '<td class="num">' + num(s.price) + '</td>' +
            '<td class="num">' + num(s.score, 2) +
              (meta.cuts?.length && s.score!=null && payload.version===meta.research?.tag && payload.source!=='auction_live'
               ? ' <small>档 '+(1+meta.cuts.filter(x=>s.score>x).length)+'</small>' : '') + '</td>' +
            '<td class="desc">' + esc(s.detail || '') + '<div class="industry">'+(volume || esc((s.concepts||[]).slice(-4).join(' · ')))+'</div></td>' +
            '<td><button class="btn js-expand" data-i="' + i + '">展开K线</button></td></tr>';
        }
        html += '<tr class="expand-row" style="display:none" data-i="' + i + '"><td colspan="' + (isBt ? show.length + 1 : 7) + '"><div class="expand-host"></div></td></tr>';
    });
    html += '</tbody>';
    table.innerHTML = html;
    wrap.appendChild(table);
    panel.appendChild(wrap);
    var opened = {};
    function toggle(i, forceOpen) {
      var exp = panel.querySelector('tr.expand-row[data-i="' + i + '"]');
      if (!exp) return;
      var host = exp.querySelector('.expand-host');
      var btn = panel.querySelector('button.js-expand[data-i="' + i + '"]');
      if (!opened[i] && forceOpen===false) return;
      if (opened[i] && !forceOpen) {
        exp.style.display = 'none';
        host.replaceChildren();
        opened[i] = false;
        if (btn) btn.textContent = '展开K线';
        return;
      }
      exp.style.display = '';
      if (!opened[i]) {
        opened[i] = true;
        host.innerHTML = '';
        host.appendChild(expandChart(stocks[i], payload, mode));
        if (btn) btn.textContent = '收起K线';
      }
    }
    panel.addEventListener('click', function (ev) {
      var btn = ev.target.closest ? ev.target.closest('button.js-expand') : null;
      if (!btn) return;
      toggle(Number(btn.getAttribute('data-i')));
    });
    panel._toggleAll = function (open) {
      stocks.forEach(function (_, i) { toggle(i, open); });
    };
    return panel;
  }

  function expandAllBar(panel) {
    var bar = document.createElement('div');
    bar.className = 'toolbar';
    var b1 = document.createElement('button');
    b1.className = 'btn'; b1.textContent = '一键展开全部K线';
    b1.onclick = function () { if (panel && panel._toggleAll) panel._toggleAll(true); };
    var b2 = document.createElement('button');
    b2.className = 'btn'; b2.textContent = '收起全部';
    b2.onclick = function () { if (panel && panel._toggleAll) panel._toggleAll(false); };
    var note = document.createElement('span');
    note.className = 'toolbar-note';
    note.textContent = 'K线标注为策略专属信号（虎捕A/B板、火车轨轨线、大盘阶段叠加指数等）';
    bar.appendChild(b1); bar.appendChild(b2); bar.appendChild(note);
    return bar;
  }

  /* ---------- 当日选股 ---------- */
  function renderSelection(meta, data) {
    var main = $('main');
    main.innerHTML = '';
    main.appendChild(renderPageHead({...meta,version:data?.version || meta.version}));
    main.appendChild(renderTabs(meta, 'selection'));
    if (data && data.note) {
      var n = document.createElement('div');
      n.className = 'note';
      n.textContent = data.note;
      main.appendChild(n);
    }
    var stocks = (data && data.stocks) || [];
    if (!stocks.length) {
      var e = document.createElement('div');
      e.className = 'panel';
      e.innerHTML = '<div class="empty">暂无选股结果</div>';
      main.appendChild(e);
      return;
    }
    const host=document.createElement('div');
    desk.selectionTools(main, stocks, data, rows=>{
      const panel=stockTable(rows, meta, data, 'selection');
      host.replaceChildren(expandAllBar(panel),panel);
    });
    main.appendChild(host);
  }

  function renderHistoryPage(meta) {
    var main = $('main');
    main.innerHTML = '';
    main.appendChild(renderPageHead(meta));
    main.appendChild(renderTabs(meta, 'history'));
    var dates = meta.history_dates || [];
    if (!dates.length) {
      var e = document.createElement('div');
      e.className = 'panel';
      e.innerHTML = '<div class="empty">暂无历史选股（每天运行一次会自动累积）</div>';
      main.appendChild(e);
      return;
    }
    var bar = document.createElement('div');
    bar.className = 'date-bar';
    bar.innerHTML = '<label>选股日期（近 ' + dates.length + ' 天）：</label>';
    var sel = document.createElement('select');
    dates.forEach(function (d) {
      var o = document.createElement('option');
      o.value = d; o.textContent = d;
      sel.appendChild(o);
    });
    bar.appendChild(sel);
    main.appendChild(bar);
    var host = document.createElement('div');
    main.appendChild(host);
    function load(d) {
      host.innerHTML = '<div class="loading">加载中…</div>';
      fetchJson('data/' + meta.name + '/history/' + d + '.json').then(function (hd) {
        if (sel.value!==d) return;
        for(const stock of hd.stocks||[]) {
          if (!stock.signal_date) stock.signal_date=d;
        }
        host.innerHTML = '';
        if (hd.note) {
          var nn = document.createElement('div'); nn.className = 'note'; nn.textContent = hd.note;
          host.appendChild(nn);
        }
        const source=document.createElement('p');
        source.className='caption';
        source.textContent=(hd.version||'旧版')+' · '+(hd.source==='replay'||hd.recomputed?'历史回放':hd.source==='auction_live'?'竞价快照':'选股记录')+' · 已保存 '+(hd.stocks||[]).length+' / '+hd.count+' 只';
        host.appendChild(source);
        host.appendChild(expandAllBar(null));
        var p = stockTable((hd.stocks || []), meta, hd, 'selection');
        host.appendChild(p);
        var t = host.querySelector('.toolbar');
        if (t) {
          t.querySelectorAll('button')[0].onclick = function () { p._toggleAll(true); };
          t.querySelectorAll('button')[1].onclick = function () { p._toggleAll(false); };
        }
      }).catch(function (err) {
        host.innerHTML = '<div class="panel"><div class="empty">加载失败：' + esc(err.message) + '</div></div>';
      });
    }
    sel.onchange = function () { load(sel.value); };
    load(sel.value);
  }

  /* ---------- 选股变化（图表） ---------- */
  function renderChanges(meta, data) {
    var main = $('main');
    main.innerHTML = '';
    main.appendChild(renderPageHead(meta));
    main.appendChild(renderTabs(meta, 'changes'));
    var dates = (data && data.dates) || [];
    var codes = (data && data.codes) || [];
    if (!dates.length || !codes.length) {
      var e = document.createElement('div');
      e.className = 'panel';
      e.innerHTML = '<div class="empty">暂无历史选股数据（需多日运行后累积）</div>';
      main.appendChild(e);
      return;
    }
    var showDates = dates.slice().reverse();  // 旧 -> 新（横轴）
    var top = codes.slice(0, 40);
    var cd = document.createElement('div');
    cd.className = 'charts';
    main.appendChild(cd);
    var cp = chartPanel('近 ' + showDates.length + ' 日选股重叠（横轴=日期，纵轴=股票；命中次多的排前，最多展示 40 只）', 60 + top.length * 22);
    cd.appendChild(cp.panel);
    var xIdx = {};
    showDates.forEach(function (d, i) { xIdx[d] = i; });
    var hm = [];
    top.forEach(function (c, yi) {
      showDates.forEach(function (d) {
        hm.push([xIdx[d], yi, (c.hits && c.hits[d]) ? 1 : 0]);
      });
    });
    ensureChart(cp.div, {
      animation: false,
      tooltip: {
        formatter: function (p) {
          var c = top[p.value[1]];
          return c ? (c.code + ' ' + c.name + '<br>' + showDates[p.value[0]] + (p.value[2] ? ' · 命中' : ' · 未命中')) : '';
        }
      },
      grid: { left: 150, right: 30, top: 16, bottom: 46 },
      xAxis: { type: 'category', data: showDates, splitArea: { show: true }, axisLabel: { fontSize: 10 } },
      yAxis: { type: 'category', data: top.map(function (c) { return c.code + ' ' + c.name; }), axisLabel: { fontSize: 10 } },
      visualMap: { show: false, min: 0, max: 1, inRange: { color: ['#f3f4f6', '#e11d48'] } },
      series: [{ type: 'heatmap', data: hm, emphasis: { itemStyle: { borderColor: '#111', borderWidth: 1 } } }]
    });
    // 叠加统计：每只股票命中次数条形图
    var cp2 = chartPanel('命中天数排行（谁一直命中）', 60 + top.length * 20);
    cd.appendChild(cp2.panel);
    ensureChart(cp2.div, {
      animation: false,
      tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' } },
      grid: { left: 150, right: 30, top: 12, bottom: 30 },
      xAxis: { type: 'value', minInterval: 1 },
      yAxis: { type: 'category', data: top.map(function (c) { return c.code + ' ' + c.name; }).reverse(), axisLabel: { fontSize: 10 } },
      series: [{ type: 'bar', data: top.map(function (c) { return Object.keys(c.hits || {}).length; }).reverse(),
                 itemStyle: { color: '#2563eb' }, label: { show: true, position: 'right', fontSize: 10 } }]
    });
    var note = document.createElement('div');
    note.className = 'note';
    note.textContent = '命中数按历史选股文件统计（最近 ' + dates.length + ' 天）。';
    main.appendChild(note);
  }

  /* ---------- 回测 ---------- */
  function statCards(stats) {
    var cards = [];
    function add(k, v, klass) { cards.push({ k: k, v: v, c: klass || '' }); }
    if (stats.total_signals != null) add('信号数', stats.total_signals);
    if (stats.win_rate != null) add('胜率', num(stats.win_rate, 1) + '%');
    if (stats.avg_return_pct != null) add('平均收益', pct(stats.avg_return_pct), cls(stats.avg_return_pct));
    if (stats.median_return_pct != null) add('中位收益', pct(stats.median_return_pct), cls(stats.median_return_pct));
    if (stats.max_return_pct != null) add('最大盈利', pct(stats.max_return_pct), 'pos');
    if (stats.min_return_pct != null) add('最大亏损', pct(stats.min_return_pct), 'neg');
    if (stats.avg_holding_days != null) add('平均持有', num(stats.avg_holding_days, 1) + '日');
    if (stats.sharpe != null) add('夏普', num(stats.sharpe, 3));
    return cards;
  }
  function renderBacktest(meta, data, vIdx) {
    var main = $('main');
    main.innerHTML = '';
    main.appendChild(renderPageHead(meta));
    main.appendChild(renderTabs(meta, 'backtest'));
    if (!data || !data.available) {
      var e = document.createElement('div');
      e.className = 'panel';
      e.innerHTML = '<div class="empty">该策略暂无回测结果</div>';
      main.appendChild(e);
      return;
    }
    var versions = data.versions || [];
    var vidx = (typeof vIdx === 'number' && vIdx >= 0 && vIdx < versions.length) ? vIdx : 0;
    var cur = versions.length ? versions[vidx] : { stats: data.stats, columns: data.columns, rows: data.rows };
    var bar = document.createElement('div');
    bar.className = 'date-bar';
    var vopts = versions.map(function (v, i) {
      return '<option value="' + i + '"' + (i === vidx ? ' selected' : '') + '>' + esc(v.label || v.tag) + '</option>';
    }).join('');
    bar.innerHTML = '<label>回测版本：</label><select id="ver-sel">' + vopts + '</select>';
    main.appendChild(bar);
    var note = document.createElement('div');
    note.className = 'note';
    note.textContent = '版本语义：' + (cur.note || cur.label || cur.tag || '');
    main.appendChild(note);
    $('ver-sel').onchange = function () { renderBacktest(meta, data, Number($('ver-sel').value)); };
    // 所有版本语义列表
    if (versions.length > 1) {
      var det = document.createElement('details');
      det.className = 'versions';
      var sum = document.createElement('summary');
      sum.textContent = '全部版本语义（' + versions.length + ' 个）';
      det.appendChild(sum);
      versions.forEach(function (v, i) {
        var row = document.createElement('div');
        row.className = 'ver-row' + (i === vidx ? ' active' : '');
        row.innerHTML = '<b>' + esc(v.tag) + '</b> — ' + esc(v.note || '');
        row.onclick = function () { renderBacktest(meta, data, i); };
        det.appendChild(row);
      });
      main.appendChild(det);
    }
    var cards = statCards(cur.stats || {});
    if (cards.length) {
      var cw = document.createElement('div');
      cw.className = 'cards';
      cw.innerHTML = cards.map(function (c) {
        return '<div class="card"><div class="k">' + esc(c.k) + '</div><div class="v ' + c.c + '">' + esc(c.v) + '</div></div>';
      }).join('');
      main.appendChild(cw);
    }
    var rows = cur.rows || [];
    if (!rows.length) {
      var p0 = document.createElement('div');
      p0.className = 'panel';
      p0.innerHTML = '<div class="empty">暂无逐笔数据</div>';
      main.appendChild(p0);
      return;
    }
    cur.benchmark = cur.benchmark || data.benchmark;
    main.appendChild(expandAllBar(null));
    var panel = stockTable(rows, meta, cur, 'backtest');
    main.appendChild(panel);
    var t = main.querySelector('.toolbar');
    if (t) {
      t.querySelectorAll('button')[0].onclick = function () { panel._toggleAll(true); };
      t.querySelectorAll('button')[1].onclick = function () { panel._toggleAll(false); };
    }
  }

  /* ---------- 大盘 ---------- */
  function renderMarket() {
    const token=routeId;
    var main = $('main');
    main.innerHTML = '<div class="loading">加载中…</div>';
    fetchJson('data/market.json').then(function (d) {
      if (token!==routeId) return;
      main.innerHTML = '';
      var head = document.createElement('div');
      head.className = 'page-head';
      head.innerHTML = '<div><h1>大盘 / 板块 / 概念</h1><div class="sub">数据日 ' + esc((site && site.data_date) || '?') +
        ' · 指数 ' + esc(d.index_name || '') + ' · 生成 ' + esc(d.generated_at || '') + '</div></div>';
      main.appendChild(head);
      desk.sectors(main,d,site);

      /* 1. 指数 K 线 + 成交额 */
      var idx = d.index || [];
      if (idx.length) {
        var mk = {
          dates: idx.map(function (x) { return x.date; }),
          open: idx.map(function (x) { return x.open; }),
          high: idx.map(function (x) { return x.high; }),
          low: idx.map(function (x) { return x.low; }),
          close: idx.map(function (x) { return x.close; }),
          volume: idx.map(function (x) { return x.volume; })
        };
        var cp = chartPanel('沪深300 日K线（近 ' + idx.length + ' 日）· 下图为指数成交量', 330);
        main.appendChild(cp.panel);
        ensureChart(cp.div, klineOption(mk, {}));
      }

      /* 2. 涨跌停家数 / 比例 / 连板比 / 赚钱效应 */
      var ls = (d.limit_stats || []).filter(function (x) { return x.zt || x.dt; });
      if (ls.length) {
        var ldates = ls.map(function (x) { return x.date_iso || x.date; });
        var lcp = chartPanel('全市场涨跌停与连板 · 主板赚钱效应', 300);
        main.appendChild(lcp.panel);
        ensureChart(lcp.div, {
          animation: false,
          tooltip: { trigger: 'axis' },
          legend: { top: 0, textStyle: { fontSize: 10 }, data: ['涨停家数', '跌停家数', '涨跌停比例(%)', '连板/涨停(%)', '赚钱效应(%)'] },
          grid: { left: 56, right: 56, top: 30, bottom: 30 },
          xAxis: { type: 'category', data: ldates, axisLabel: { fontSize: 10, hideOverlap: true } },
          yAxis: [{ type: 'value', name: '家数' }, { type: 'value', name: '%', max: 100 }],
          series: [
            { name: '涨停家数', type: 'bar', data: ls.map(function (x) { return x.zt; }), itemStyle: { color: '#e11d48' } },
            { name: '跌停家数', type: 'bar', data: ls.map(function (x) { return x.dt; }), itemStyle: { color: '#059669' } },
            { name: '涨跌停比例(%)', type: 'line', yAxisIndex: 1, data: ls.map(function (x) { return x.zt_ratio; }), symbol: 'none', lineStyle: { color: '#2563eb' } },
            { name: '连板/涨停(%)', type: 'line', yAxisIndex: 1, data: ls.map(function (x) { return x.lianban_ratio; }), symbol: 'none', lineStyle: { color: '#f59e0b' } },
            { name: '赚钱效应(%)', type: 'line', yAxisIndex: 1, data: ls.map(function (x) { return x.profit_effect; }), symbol: 'none', lineStyle: { color: '#7c3aed' } }
          ]
        });
        // 最新一天卡片
        var last = ls[ls.length - 1];
        var cards = [
          ['涨停家数', last.zt, 'pos'], ['跌停家数', last.dt, 'neg'],
          ['涨跌停比例', (last.zt_ratio == null ? '-' : last.zt_ratio + '%'), ''],
          ['连板/涨停比', (last.lianban_ratio == null ? '-' : last.lianban_ratio + '%'), ''],
          ['赚钱效应指数', (last.profit_effect == null ? '-' : last.profit_effect + '%'), '']
        ];
        var cw = document.createElement('div');
        cw.className = 'cards';
        cw.innerHTML = cards.map(function (c) {
          return '<div class="card"><div class="k">' + esc(c[0]) + '</div><div class="v ' + c[2] + '">' + esc(c[1]) + '</div></div>';
        }).join('');
        main.appendChild(cw);
      }

      /* 3. 每日热门板块（多日） */
      var hi = d.hot_industries || {};
      var hdates = Object.keys(hi).sort().reverse();
      if (hdates.length) {
        var p1 = document.createElement('div');
        p1.className = 'panel';
        p1.innerHTML = '<div class="chart-title">每日热门板块（按涨停家数）</div>' +
          '<div class="tbl-wrap"><table><thead><tr><th>日期</th><th>热门板块</th></tr></thead><tbody>' +
          hdates.map(function (dt) {
            var items = (hi[dt] || []).map(function (x) { return x.name + '(' + x.n + ')'; }).join('、');
            return '<tr><td>' + esc(dt) + '</td><td>' + esc(items) + '</td></tr>';
          }).join('') + '</tbody></table></div>';
        main.appendChild(p1);
      }

      /* 4. 热门概念：多周期排行（即时/3/5/10/20日） */
      var cpp = d.concept_periods || {};
      if (cpp.periods && Object.keys(cpp.periods).length) {
        var periods = Object.keys(cpp.periods);
        var p2 = document.createElement('div');
        p2.className = 'panel';
        p2.innerHTML = '<div class="chart-title">热门概念排行（同花顺 concept fund-flow ranking，' + esc(cpp.date || '') + '）</div>' +
          '<div class="toolbar" id="cp-bar"></div><div class="tbl-wrap" id="cp-tbl"></div>';
        main.appendChild(p2);
        var cbar = p2.querySelector('#cp-bar');
        var ctbl = p2.querySelector('#cp-tbl');
        var actP = periods.indexOf('即时') >= 0 ? '即时' : periods[0];
        function drawConcept(pKey) {
          actP = pKey;
          var rows = (cpp.periods[pKey] || []);
          var h = '<table><thead><tr><th>#</th><th>概念</th><th class="num">涨跌幅</th><th class="num">净额</th><th>领涨股</th></tr></thead><tbody>';
          rows.forEach(function (x, i) {
            h += '<tr><td class="num">' + (i + 1) + '</td><td>' + esc(x.name) + '</td><td class="num ' + cls(x.change_pct) + '">' + pct(x.change_pct) + '</td><td class="num">' + num(x.net_flow) + '</td><td>' + esc(x.lead_stock || '') + '</td></tr>';
          });
          h += '</tbody></table>';
          ctbl.innerHTML = h;
          cbar.querySelectorAll('button').forEach(function (b) {
            b.classList.toggle('active', b.getAttribute('data-p') === actP);
          });
        }
        periods.forEach(function (p) {
          var b = document.createElement('button');
          b.className = 'btn' + (p === actP ? ' active' : '');
          b.setAttribute('data-p', p);
          b.textContent = p;
          b.onclick = function () { drawConcept(p); };
          cbar.appendChild(b);
        });
        drawConcept(actP);
      }

      /* 5. 资金流（最新） */
      var ff = d.fund_flow || {};
      if (ff.rows && ff.rows.length) {
        var p3 = document.createElement('div');
        p3.className = 'panel';
        p3.innerHTML = '<div class="chart-title">板块资金流排行（' + esc(ff.date || '') + '）</div>' +
          '<div class="tbl-wrap"><table><thead><tr><th>#</th><th>板块</th><th class="num">净额</th><th class="num">涨跌幅</th><th>领涨股</th></tr></thead><tbody>' +
          ff.rows.map(function (x, i) {
            return '<tr><td class="num">' + (i + 1) + '</td><td>' + esc(x.name) + '</td><td class="num">' + num(x.net_flow) + '</td><td class="num ' + cls(x.change_pct) + '">' + pct(x.change_pct) + '</td><td>' + esc(x.lead_stock || '') + '</td></tr>';
          }).join('') + '</tbody></table></div>';
        main.appendChild(p3);
      }

      /* 6. 每日热门概念快照（若已积累多日） */
      var hc = d.hot_concepts || {};
      var cdates = Object.keys(hc).sort().reverse();
      if (cdates.length) {
        var p4 = document.createElement('div');
        p4.className = 'panel';
        p4.innerHTML = '<div class="chart-title">每日热门概念（按日累积）</div>' +
          '<div class="tbl-wrap"><table><thead><tr><th>日期</th><th>热门概念（涨跌幅）</th></tr></thead><tbody>' +
          cdates.map(function (dt) {
            var items = (hc[dt] || []).map(function (x) { return x.name + '(' + (x.change_pct == null ? '-' : pct(x.change_pct)) + ')'; }).join('、');
            return '<tr><td>' + esc(dt) + '</td><td>' + esc(items) + '</td></tr>';
          }).join('') + '</tbody></table></div>';
        main.appendChild(p4);
      }
    }).catch(function (err) {
      main.innerHTML = '<div class="panel"><div class="empty">大盘数据加载失败：' + esc(err.message) + '</div></div>';
    });
  }

  /* ---------- 主渲染 ---------- */
  function render() {
    if (!site) return;
    const token=++routeId;
    desk.close();
    renderNav();
    var name = activeName();
    var main = $('main');
    if (name === 'lab') {desk.overview(site);return;}
    if (name === 'market') { renderMarket(); return; }
    var meta = findMeta(name);
    if (!meta) {
      main.innerHTML = '<div class="empty">请选择左侧策略</div>';
      return;
    }
    meta.data_date = meta.reference ? (meta.selection_date || '') : meta.data_date || (site && site.data_date);
    var rtab = parseRoute().tab;
    if (meta.research_only) rtab='study';
    if (rtab==='tracking' || ((rtab==='study'||rtab==='backtest') && meta.study)) {
      (rtab==='tracking'?desk.tracking(meta):desk.study(meta)).catch(e=>{
        if(token===routeId) main.append(document.createTextNode(e.message));
      });
      return;
    }
    var tab = (rtab === 'backtest' || rtab === 'changes' || rtab === 'history') ? rtab : 'selection';
    main.innerHTML = '<div class="loading">加载中…</div>';
    if (tab === 'history') {
      renderHistoryPage(meta);
      return;
    }
    loadStrategyData(name, tab).then(function (data) {
      if(token!==routeId) return;
      if (!parseRoute().name) { location.hash = '#/' + name; }
      if (tab === 'backtest') renderBacktest(meta, data);
      else if (tab === 'changes') renderChanges(meta, data);
      else renderSelection(meta, data);
    }).catch(function (err) {
      main.innerHTML = '<div class="panel"><div class="empty">加载失败：' + esc(err.message) + '</div></div>';
    });
  }

  function boot() {
    fetchJson('data/site.json').then(function (s) {
      site = s;
      if (!parseRoute().name && firstStrategyName()) {
        history.replaceState(null, '', '#/market');
      }
      render();
    }).catch(function (err) {
      $('main').innerHTML = '<div class="panel"><div class="empty">无法加载 data/site.json：' + esc(err.message) +
        '<br>请先运行前端构建脚本。</div></div>';
    });
  }

  window.addEventListener('hashchange', function () { render(); });
  boot();
})();
