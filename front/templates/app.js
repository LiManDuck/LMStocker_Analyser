/* 量化策略选股 —— 静态站点 SPA（无构建） */
(function () {
  'use strict';
  var site = null;
  var dataCache = {};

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
    return r.name || firstStrategyName();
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
    (site.strategies || []).forEach(function (s) {
      var b = document.createElement('button');
      b.className = 'nav-item' + (s.name === cur ? ' active' : '');
      var cnt = (s.selection_count === null || s.selection_count === undefined) ? '' : s.selection_count;
      b.innerHTML = '<span>' + esc(s.display || s.name) + '</span><span class="cnt">' + esc(cnt) + '</span>';
      b.onclick = function () { location.hash = '#/' + s.name; };
      nav.appendChild(b);
    });
    $('foot').textContent = '数据日 ' + (site.data_date || '?') + ' · 生成 ' + (site.generated_at || '') + ' · 池 ' + (site.universe || '');
  }

  /* ---------- 弹层（ECharts） ---------- */
  function candlestickOption(kline, signalDate) {
    if (!window.echarts || !kline || !kline.dates) return null;
    var cats = kline.dates.map(function (d) { return d.slice(5); });
    var vals = [];
    for (var i = 0; i < kline.close.length; i++) {
      vals.push([kline.open[i], kline.close[i], kline.low[i], kline.high[i]]);
    }
    function ma(n) {
      return kline.close.map(function (_, i) {
        if (i < n - 1) return null;
        var s = 0;
        for (var j = i - n + 1; j <= i; j++) s += kline.close[j];
        return +(s / n).toFixed(3);
      });
    }
    var markPoint = [];
    if (signalDate) {
      var idx = kline.dates.indexOf(signalDate);
      if (idx >= 0) {
        markPoint = [{ name: '信号', coord: [cats[idx], kline.high[idx]], value: '信号', itemStyle: { color: '#f59e0b' } }];
      }
    }
    return {
      animation: false,
      tooltip: { trigger: 'axis', axisPointer: { type: 'cross' } },
      grid: [{ left: 50, right: 20, top: 20, height: '62%' }, { left: 50, right: 20, top: '74%', height: '16%' }],
      xAxis: [{ type: 'category', data: cats, gridIndex: 0, boundaryGap: true, axisLabel: { show: false } },
              { type: 'category', data: cats, gridIndex: 1, axisLabel: { show: false } }],
      yAxis: [{ scale: true, gridIndex: 0 }, { gridIndex: 1, axisLabel: { show: false } }],
      dataZoom: [{ type: 'inside', xAxisIndex: [0, 1], start: 55, end: 100 }],
      series: [
        { type: 'candlestick', data: vals, xAxisIndex: 0, yAxisIndex: 0,
          itemStyle: { color: '#e11d48', color0: '#059669', borderColor: '#e11d48', borderColor0: '#059669' },
          markPoint: { data: markPoint, label: { fontSize: 10 } } },
        { type: 'line', data: ma(5), xAxisIndex: 0, yAxisIndex: 0, symbol: 'none', lineStyle: { width: 1, color: '#f59e0b' }, name: 'MA5' },
        { type: 'line', data: ma(20), xAxisIndex: 0, yAxisIndex: 0, symbol: 'none', lineStyle: { width: 1, color: '#2563eb' }, name: 'MA20' },
        { type: 'bar', data: kline.volume, xAxisIndex: 1, yAxisIndex: 1,
          itemStyle: { color: function (p) { return kline.close[p.dataIndex] >= kline.open[p.dataIndex] ? '#e11d48' : '#059669'; } } }
      ]
    };
  }
  function intradayOption(intra) {
    var cats = intra.times.map(function (t) { return t.slice(0, 2) + ':' + t.slice(2); });
    return {
      animation: false,
      tooltip: { trigger: 'axis' },
      grid: { left: 50, right: 20, top: 24, bottom: 26 },
      xAxis: { type: 'category', data: cats },
      yAxis: { scale: true },
      series: [
        { type: 'line', data: intra.close, symbol: 'none', lineStyle: { color: '#2563eb', width: 1.2 },
          areaStyle: { opacity: 0.08 } },
        { type: 'line', data: intra.high, symbol: 'none', lineStyle: { color: '#e11d48', width: 0.8, opacity: 0.5 } },
        { type: 'line', data: intra.low, symbol: 'none', lineStyle: { color: '#059669', width: 0.8, opacity: 0.5 } }
      ]
    };
  }
  function openModal(title, charts) {
    var body = $('modal-body');
    body.innerHTML = '<h3>' + esc(title) + '</h3><div class="echarts-wrap"></div>';
    $('modal').classList.add('open');
    if (!window.echarts) {
      body.querySelector('.echarts-wrap').innerHTML = '<div class="empty">ECharts 未加载（需联网）</div>';
      return;
    }
    var wrap = body.querySelector('.echarts-wrap');
    (charts || []).forEach(function (c) {
      if (c.type === 'intraday') {
        var lbl = document.createElement('div');
        lbl.className = 'day';
        lbl.textContent = c.date + ' 分时';
        wrap.appendChild(lbl);
        var d = document.createElement('div');
        d.style.height = '200px';
        wrap.appendChild(d);
        var ch = window.echarts.init(d);
        ch.setOption(intradayOption(c.data));
      } else {
        var d2 = document.createElement('div');
        d2.style.height = '420px';
        wrap.appendChild(d2);
        var ch2 = window.echarts.init(d2);
        var opt = candlestickOption(c.kline, c.signalDate);
        if (opt) ch2.setOption(opt);
      }
    });
    window.scrollTo(0, 0);
  }
  function closeModal() {
    var wrap = $('modal-body').querySelector('.echarts-wrap');
    if (wrap && window.echarts) {
      var nodes = wrap.querySelectorAll('div');
      for (var i = 0; i < nodes.length; i++) {
        var inst = window.echarts.getInstanceByDom(nodes[i]);
        if (inst) inst.dispose();
      }
    }
    $('modal').classList.remove('open');
    $('modal-body').innerHTML = '';
  }

  /* ---------- 选股页 ---------- */
  function renderPageHead(meta, tab) {
    var head = document.createElement('div');
    head.className = 'page-head';
    head.innerHTML = '<div><h1>' + esc(meta.display || meta.name) + '</h1>' +
      '<div class="sub">' + esc(meta.name) +
      (meta.selection_date ? ' · 选股日期 ' + esc(meta.selection_date) : '') +
      (meta.has_backtest ? ' · 有回测' : '') + '</div></div>';
    return head;
  }
  function renderTabs(meta, tab) {
    var wrap = document.createElement('div');
    wrap.className = 'tabs';
    var t1 = document.createElement('button');
    t1.className = 'tab' + (tab === 'selection' ? ' active' : '');
    t1.textContent = '选股';
    t1.onclick = function () { location.hash = '#/' + meta.name; };
    var t2 = document.createElement('button');
    t2.className = 'tab' + (tab === 'backtest' ? ' active' : '');
    t2.textContent = '历史回测';
    t2.disabled = !(meta.has_backtest || meta.name === 'offensive_intraday');
    t2.onclick = function () { location.hash = '#/' + meta.name + '/backtest'; };
    var t3 = document.createElement('button');
    t3.className = 'tab' + (tab === 'changes' ? ' active' : '');
    t3.textContent = '选股变化';
    t3.onclick = function () { location.hash = '#/' + meta.name + '/changes'; };
    wrap.appendChild(t1); wrap.appendChild(t2); wrap.appendChild(t3);
    return wrap;
  }

  function renderChanges(meta, data) {
    var main = $('main');
    main.innerHTML = '';
    main.appendChild(renderPageHead(meta, 'changes'));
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
    var panel = document.createElement('div');
    panel.className = 'panel';
    var h = '<div class="tbl-wrap"><table><thead><tr><th class="num">#</th><th>代码</th><th>名称</th><th class="num">命中</th>';
    dates.forEach(function (d) { h += '<th class="num">' + esc(d.slice(5)) + '</th>'; });
    h += '</tr></thead><tbody>';
    codes.forEach(function (c, i) {
      h += '<tr><td class="num">' + (i + 1) + '</td><td><code>' + esc(c.code) + '</code></td><td>' + esc(c.name) + '</td>' +
        '<td class="num"><b>' + Object.keys(c.hits || {}).length + '</b></td>';
      dates.forEach(function (d) {
        h += (c.hits && c.hits[d]) ? '<td class="num" style="color:#e11d48">●</td>' : '<td class="num" style="color:#e5e7eb">·</td>';
      });
      h += '</tr>';
    });
    h += '</tbody></table></div>';
    panel.innerHTML = h;
    main.appendChild(panel);
    var note = document.createElement('div');
    note.className = 'note';
    note.textContent = '● = 当日命中该策略选股；命中列按天数降序。';
    main.appendChild(note);
  }

  function renderSelection(meta, data, noDate) {
    var main = $('main');
    main.innerHTML = '';
    main.appendChild(renderPageHead(meta, 'selection'));
    main.appendChild(renderTabs(meta, 'selection'));

    // 历史选股日期选择器（保留近10日）
    if (!noDate && meta.history_dates && meta.history_dates.length > 1) {
      var bar = document.createElement('div');
      bar.className = 'date-bar';
      var opts = meta.history_dates.map(function (d) {
        return '<option value="' + d + '">' + d + '</option>';
      }).join('');
      bar.innerHTML = '<label>选股日期：</label><select id="sel-date">' + opts + '</select>';
      main.appendChild(bar);
      $('sel-date').addEventListener('change', function () {
        var d = $('sel-date').value;
        fetchJson('data/' + meta.name + '/history/' + d + '.json').then(function (hd) {
          renderSelection(meta, hd, true);
        }).catch(function () {});
      });
    }

    if (data && data.note) {
      var note = document.createElement('div');
      note.className = 'note';
      note.textContent = data.note;
      main.appendChild(note);
    }
    var stocks = (data && data.stocks) || [];
    if (!stocks.length) {
      var e = document.createElement('div');
      e.className = 'panel';
      e.innerHTML = '<div class="empty">暂无选股结果</div>';
      main.appendChild(e);
      return;
    }
    var panel = document.createElement('div');
    panel.className = 'panel';
    var isOi = meta.name === 'offensive_intraday';
    var h = '<div class="tbl-wrap"><table><thead><tr>' +
      '<th class="num">#</th><th>代码</th><th>名称</th><th class="num">现价</th>' +
      '<th class="num">评分</th><th>说明</th><th>图表</th></tr></thead><tbody>';
    stocks.forEach(function (s, i) {
      var idx = (s.rank || (i + 1));
      h += '<tr><td class="num">' + idx + '</td>' +
        '<td><code>' + esc(s.code) + '</code></td>' +
        '<td>' + esc(s.name) + '</td>' +
        '<td class="num">' + num(s.price) + '</td>' +
        '<td class="num">' + num(s.score, 2) + '</td>' +
        '<td>' + esc(s.detail || '') + '</td>' +
        '<td><button class="btn" data-act="kline" data-i="' + i + '">K线</button>' +
        (isOi && s.intraday && s.intraday.length ? ' <button class="btn" data-act="intraday" data-i="' + i + '">分时</button>' : '') +
        '</td></tr>';
    });
    h += '</tbody></table></div>';
    panel.innerHTML = h;
    main.appendChild(panel);

    panel.addEventListener('click', function (ev) {
      var btn = ev.target;
      if (!btn || btn.tagName !== 'BUTTON') return;
      var i = Number(btn.getAttribute('data-i'));
      var s = stocks[i];
      if (!s) return;
      var act = btn.getAttribute('data-act');
      if (act === 'kline') {
        openModal(s.code + ' ' + (s.name || '') + ' · 日K线',
          s.kline ? [{ type: 'kline', kline: s.kline }] : []);
      } else if (act === 'intraday') {
        var charts = (s.intraday || []).map(function (x) {
          return { type: 'intraday', date: x.date, data: x };
        });
        openModal(s.code + ' ' + (s.name || '') + ' · 分时', charts);
      }
    });
  }

  /* ---------- 回测页 ---------- */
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
    main.appendChild(renderPageHead(meta, 'backtest'));
    main.appendChild(renderTabs(meta, 'backtest'));

    if (!data || !data.available) {
      var e = document.createElement('div');
      e.className = 'panel';
      e.innerHTML = '<div class="empty">该策略暂无回测结果（先运行对应 recall 脚本）</div>';
      main.appendChild(e);
      return;
    }
    var versions = data.versions || [];
    var vidx = (typeof vIdx === 'number' && vIdx >= 0 && vIdx < versions.length) ? vIdx : 0;
    var cur = versions.length ? versions[vidx] : { stats: data.stats, columns: data.columns, rows: data.rows };
    if (versions.length > 1) {
      var vbar = document.createElement('div');
      vbar.className = 'date-bar';
      var vopts = versions.map(function (v, i) {
        return '<option value="' + i + '"' + (i === vidx ? ' selected' : '') + '>' + esc(v.label || v.tag) + '</option>';
      }).join('');
      vbar.innerHTML = '<label>回测版本：</label><select id="ver-sel">' + vopts + '</select>';
      main.appendChild(vbar);
      $('ver-sel').addEventListener('change', function () {
        renderBacktest(meta, data, Number($('ver-sel').value));
      });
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
    var cols = cur.columns || [];
    var rows = cur.rows || [];
    if (!rows.length) {
      var p0 = document.createElement('div');
      p0.className = 'panel';
      p0.innerHTML = '<div class="empty">暂无逐笔数据</div>';
      main.appendChild(p0);
      return;
    }
    // 优先展示的关键列在前
    var prefer = ['code', 'name', 'signal_date', 'signal_date_b', 'buy_date', 'buy_price',
      'exit_date', 'exit_price', 'exit_reason', 'holding_days', 'ret_pct', 'forward_return_pct'];
    var show = [];
    prefer.forEach(function (c) { if (cols.indexOf(c) >= 0) show.push(c); });
    cols.forEach(function (c) { if (show.indexOf(c) < 0) show.push(c); });

    var panel = document.createElement('div');
    panel.className = 'panel';
    var h = '<div class="tbl-wrap"><table><thead><tr>';
    show.forEach(function (c) { h += '<th' + (c === 'ret_pct' ? ' class="num"' : '') + '>' + esc(c) + '</th>'; });
    h += '<th>图表</th></tr></thead><tbody>';
    rows.forEach(function (r, i) {
      h += '<tr>';
      show.forEach(function (c) {
        var v = r[c];
        var isNum = /_pct$|^ret|price|days|score|ratio/.test(c);
        var cell = (c === 'ret_pct' || /_pct$/.test(c)) ? pct(v) : (isNum ? num(v, (c === 'score' || /ratio/.test(c)) ? 3 : 2) : esc(v));
        var klass = (c === 'ret_pct' || /_pct$/.test(c)) ? ' class="num ' + cls(v) + '"' : (isNum ? ' class="num"' : '');
        h += '<td' + klass + '>' + cell + '</td>';
      });
      h += '<td><button class="btn" data-i="' + i + '">K线</button></td></tr>';
    });
    h += '</tbody></table></div>';
    panel.innerHTML = h;
    main.appendChild(panel);

    panel.addEventListener('click', function (ev) {
      var btn = ev.target;
      if (!btn || btn.tagName !== 'BUTTON') return;
      var r = rows[Number(btn.getAttribute('data-i'))];
      if (!r) return;
      var rv = (r.ret_pct !== undefined && r.ret_pct !== '') ? r.ret_pct : r.forward_return_pct;
      openModal((r.code || '') + ' ' + (r.name || '') + ' · 回测K线',
        r.kline ? [{ type: 'kline', kline: r.kline, signalDate: r.signal_date_ }] : []);
    });
  }

  /* ---------- 主渲染 ---------- */
  /* ---------- 大盘 / 板块 / 概念 ---------- */
  function renderMarket() {
    var main = $('main');
    main.innerHTML = '<div class="loading">加载中…</div>';
    fetchJson('data/market.json').then(function (d) {
      main.innerHTML = '';
      var head = document.createElement('div');
      head.className = 'page-head';
      head.innerHTML = '<div><h1>大盘 / 板块 / 概念</h1><div class="sub">数据日 ' + esc(d.data_date || (site && site.data_date) || '?') +
        ' · 生成 ' + esc(d.generated_at || '') + ' · 指数 ' + esc(d.index_name || '') + '</div></div>';
      main.appendChild(head);

      // 成交额 + 涨停家数
      var chartWrap = document.createElement('div');
      chartWrap.className = 'panel';
      chartWrap.style.padding = '10px';
      var chartDiv = document.createElement('div');
      chartDiv.style.height = '300px';
      chartWrap.appendChild(chartDiv);
      main.appendChild(chartWrap);
      var idx = d.index || [];
      if (idx.length && window.echarts) {
        var ch = window.echarts.init(chartDiv);
        ch.setOption({
          animation: false,
          tooltip: { trigger: 'axis' },
          legend: { data: ['成交额(亿)', '收盘点位'] },
          grid: { left: 60, right: 60, top: 30, bottom: 30 },
          xAxis: { type: 'category', data: idx.map(function (x) { return x.date.slice(5); }) },
          yAxis: [{ type: 'value', name: '成交额(亿)' }, { type: 'value', name: '点位' }],
          series: [
            { name: '成交额(亿)', type: 'bar', yAxisIndex: 0,
              data: idx.map(function (x) { return x.amount ? Math.round(x.amount / 1e8) : null; }),
              itemStyle: { color: '#93c5fd' } },
            { name: '收盘点位', type: 'line', yAxisIndex: 1, smooth: true,
              data: idx.map(function (x) { return x.close; }), lineStyle: { color: '#e11d48' } }
          ]
        });
      }

      // 涨停/跌停家数
      var ls = d.limit_stats || [];
      var h = '<div class="cards" style="margin-top:14px">';
      ls.slice(-1).forEach(function (x) {
        h += '<div class="card"><div class="k">涨停家数(' + esc(x.date) + ')</div><div class="v pos">' + x.zt + '</div></div>';
        h += '<div class="card"><div class="k">跌停家数(' + esc(x.date) + ')</div><div class="v neg">' + x.dt + '</div></div>';
      });
      h += '</div>';
      var cw = document.createElement('div'); cw.innerHTML = h; main.appendChild(cw);

      // 每日热门行业
      var hi = d.hot_industries || {};
      var dates = Object.keys(hi).sort().reverse();
      if (dates.length) {
        var p1 = document.createElement('div'); p1.className = 'panel';
        var t1 = '<div class="tbl-wrap"><table><thead><tr><th>日期</th><th>热门板块(按涨停家数)</th></tr></thead><tbody>';
        dates.forEach(function (dt) {
          var items = (hi[dt] || []).map(function (x) { return x.name + '(' + x.n + ')'; }).join('、');
          t1 += '<tr><td>' + esc(dt) + '</td><td>' + esc(items) + '</td></tr>';
        });
        t1 += '</tbody></table></div>';
        p1.innerHTML = t1;
        main.appendChild(p1);
      }

      // 热门概念
      var hc = d.hot_concepts || {};
      var cdates = Object.keys(hc).sort().reverse();
      if (cdates.length) {
        var p2 = document.createElement('div'); p2.className = 'panel'; p2.style.marginTop = '14px';
        var t2 = '<div class="tbl-wrap"><table><thead><tr><th>日期</th><th>热门概念(涨停股命中)</th></tr></thead><tbody>';
        cdates.forEach(function (dt) {
          var items = (hc[dt] || []).map(function (x) { return x.name + '(' + x.n + ')'; }).join('、');
          t2 += '<tr><td>' + esc(dt) + '</td><td>' + esc(items) + '</td></tr>';
        });
        t2 += '</tbody></table></div>';
        p2.innerHTML = t2;
        main.appendChild(p2);
      }

      // 热门概念（同花顺概念资金流排名）
      var cr = d.concept_rank || {};
      if (cr.rows && cr.rows.length) {
        var p4 = document.createElement('div'); p4.className = 'panel'; p4.style.marginTop = '14px';
        var t4 = '<div class="tbl-wrap"><table><thead><tr><th>#</th><th>概念</th><th class="num">涨跌幅</th><th class="num">净额</th><th>领涨股</th></tr></thead><tbody>';
        cr.rows.forEach(function (x, i) {
          t4 += '<tr><td class="num">' + (i + 1) + '</td><td>' + esc(x.name) + '</td><td class="num ' + cls(x.change_pct) + '">' + pct(x.change_pct) + '</td><td class="num">' + num(x.net_flow) + '</td><td>' + esc(x.lead_stock || '') + '</td></tr>';
        });
        t4 += '</tbody></table></div>';
        var hdr = document.createElement('div');
        hdr.className = 'day';
        hdr.style.padding = '8px 12px 0';
        hdr.textContent = '热门概念（' + (cr.date || '') + '，按涨跌幅）';
        p4.appendChild(hdr);
        p4.insertAdjacentHTML('beforeend', t4);
        main.appendChild(p4);
      }

      // 资金流
      var ff = d.fund_flow || {};
      if (ff.rows && ff.rows.length) {
        var p3 = document.createElement('div'); p3.className = 'panel'; p3.style.marginTop = '14px';
        var t3 = '<div class="tbl-wrap"><table><thead><tr><th>#</th><th>板块</th><th class="num">净额</th><th class="num">涨跌幅</th><th>领涨股</th></tr></thead><tbody>';
        ff.rows.forEach(function (x, i) {
          t3 += '<tr><td class="num">' + (i + 1) + '</td><td>' + esc(x.name) + '</td><td class="num">' + num(x.net_flow) + '</td><td class="num ' + cls(x.change_pct) + '">' + pct(x.change_pct) + '</td><td>' + esc(x.lead_stock || '') + '</td></tr>';
        });
        t3 += '</tbody></table></div>';
        p3.innerHTML = t3;
        main.appendChild(p3);
      }
    }).catch(function (err) {
      main.innerHTML = '<div class="panel"><div class="empty">大盘数据加载失败：' + esc(err.message) + '</div></div>';
    });
  }

  function render() {
    if (!site) return;
    renderNav();
    var name = activeName();
    var main = $('main');
    if (name === 'market') { renderMarket(); return; }
    var meta = findMeta(name);
    if (!meta) {
      main.innerHTML = '<div class="empty">请选择左侧策略</div>';
      return;
    }
    var rtab = parseRoute().tab;
    var tab = (rtab === 'backtest' || rtab === 'changes') ? rtab : 'selection';
    main.innerHTML = '<div class="loading">加载中…</div>';
    loadStrategyData(name, tab).then(function (data) {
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
        history.replaceState(null, '', '#/' + firstStrategyName());
      }
      render();
    }).catch(function (err) {
      $('main').innerHTML = '<div class="panel"><div class="empty">无法加载 data/site.json：' + esc(err.message) +
        '<br>请先运行前端构建脚本。</div></div>';
    });
  }

  window.addEventListener('hashchange', function () { render(); });
  $('modal').addEventListener('click', function (ev) {
    if (ev.target === $('modal') || ev.target.id === 'modal-close') closeModal();
  });
  document.addEventListener('keydown', function (e) { if (e.key === 'Escape') closeModal(); });
  boot();
})();
