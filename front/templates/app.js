/* 量化策略选股 —— 静态站点 SPA（无构建） */
(function () {
  'use strict';
  var site = null;
  var dataCache = {};
  const desk = createDesk({ $, renderNav, ensureChart, computeMA, esc, num, pct, cls, fetchJson, head:renderPageHead, tabs:renderTabs, expandChart, activeName });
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

  function fetchJson(url, signal) {
    return fetch(url + '?t=' + Date.now(),{signal}).then(function (r) {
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
    overviewLink('rsi','超买超卖');
    const lab=document.createElement('button');
    lab.className='nav-item'+(cur==='lab'?' active':'');
    lab.textContent='策略对照';
    lab.onclick=()=>location.hash='#/lab';
    nav.appendChild(lab);
    overviewLink('shapes','历史走势回顾');
    const title=document.createElement('div');
    title.className='group-title';
    title.textContent='短线策略';
    nav.appendChild(title);
    function overviewLink(key,name) {
      const b=document.createElement('button');
      b.className='nav-item nav-summary'+(cur===key?' active':'');
      b.textContent=name;
      b.dataset.strategy=name;
      b.onclick=()=>location.hash='#/'+key;
      nav.append(b);
    }
    overviewLink('sentiment','短线看盘');
    function folder(label) {
      const el=document.createElement('details'), head=document.createElement('summary');
      el.className='nav-folder';
      head.textContent=label;
      el.appendChild(head);
      return el;
    }
    const refs=folder('参考策略'), groups=new Map();
    const bottom=folder('异动观察');
    bottom.open=cur==='volume_rally'||cur==='bottom_surge'||cur==='bottom_volume_board';
    const tiger=folder('Tiger 策略');
    tiger.classList.add('tiger-nav');
    tiger.open=cur==='tiger'||cur.startsWith('tiger_');
    const total=document.createElement('button');
    total.className='nav-item'+(cur==='tiger'?' active':'');
    total.dataset.strategy='tiger 策略 总回测 底部双涨停 底部震荡向上 九阳 峨眉山 虎捕 泰格';
    total.textContent='总回测 · 60 日分布';
    total.onclick=()=>{location.hash='#/tiger';};
    tiger.append(total);
    const ordered=(site.strategies||[]).slice().sort((a,b)=>Number(a.name==='railroad_strategy')-Number(b.name==='railroad_strategy'));
    ordered.forEach(s=>{
      let parent=nav;
      if(s.name==='railroad_strategy'){
        const h=title.cloneNode();
        h.textContent='日线主升浪';
        nav.append(h);
        overviewLink('trend','主升浪总览');
      }
      if(s.name==='volume_rally'||s.name==='bottom_surge'||s.name==='bottom_volume_board'){
        if(!bottom.isConnected)nav.append(bottom);
        parent=bottom;
      }
      if(s.family==='tiger'){
        if(!tiger.isConnected)nav.appendChild(tiger);
        parent=tiger;
      }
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
      b.dataset.strategy=[s.display,s.name,s.reference,s.family==='tiger'?(s.name==='tiger_capture'?'虎捕 九阳':'泰格二次突破 峨眉山'):''].join(' ').toLowerCase();
      b.className='nav-item'+(s.name===cur?' active':'');
      const label=(s.display||s.name).replace(/^Tiger · /,'').replace(/^参考·/,'').replace(/[(](Sequoia-X|KHunter)[)]$/,'').replace('KHunter·','');
      b.innerHTML='<span>'+esc(label)+'</span>'+(s.reference?'':'<span class="cnt">'+esc(desk.rally.count(s)??'')+'</span>');
      b.onclick=()=>{location.hash='#/'+s.name+(s.research_only?'/study':'');};
      parent.appendChild(b);
    });
    if (groups.size) nav.appendChild(refs);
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
    if(meta.family==='tiger') {
      tabs=tabs.filter(t=>!['backtest','study'].includes(t[0]));
      tabs.push(['study','60 日分布回测'],['tiger','Tiger 总回测']);
      if(meta.archive_study)tabs.push(['legacy','旧版研究']);
    }
    if(meta.research_only) tabs=tabs.filter(t=>t[0]!=='selection');
    tabs.forEach(function (t) {
      var b = document.createElement('button');
      b.className = 'tab' + (tab === t[0] ? ' active' : '');
      b.textContent = t[1];
      if (t[0] === 'backtest') b.disabled = !(meta.has_backtest || meta.name === 'offensive_intraday');
      if (t[0] === 'tracking') b.disabled = !meta.tracking;
      if (t[0] === 'history') b.disabled = !(meta.history_total);
      b.onclick = function () {
        if(t[0]==='tiger'){location.hash='#/tiger';return;}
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
    const key=stock.key||activeName();
    const row={...stock,day:stock.day||stock.signal_date||stock.signal_date_||stock.signal_date_b||payload.scan_date,
      version:stock.version||payload.version,source:stock.source||payload.source};
    if (!stock.kline || (payload.source==='auction_live' && site.data_date>=row.day)) {
      box.textContent='正在加载日线…';
      desk.candles(row).then(chart=>box.replaceChildren(chart)).catch(err=>{
        if(stock.kline) strategyChart(box,row,payload,key,{esc,num,pct,computeMA,ensureChart,unpack:desk.unpack});
        else box.textContent=err.message;
      });
      return box;
    }
    strategyChart(box,row,payload,key,{esc,num,pct,computeMA,ensureChart,unpack:desk.unpack});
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
          const cuts=s.rankingTag?meta.rank_cuts?.[s.rankingTag]:payload.version===meta.research?.tag?meta.cuts:null;
          const volume=payload.source==='auction_live' && v?.prev_auction_days && v.auction_volume!=null
            ? esc(v.volume_source||'竞价')+' '+num(v.auction_volume,0)+' 手 · 前 '+num(v.prev_auction_days,0)+' 日首笔均量 '+num(v.prev_auction_avg,2)+' 手'
            : '';
          html += '<td class="num">' + esc(s.rank || (i + 1)) + '</td>' +
            '<td><code>' + esc(s.code) + '</code></td>' +
            '<td><b>' + esc(s.name) + '</b>' + desk.rally.badge(meta,payload.scan_date,s.code) + (s.monster?'<span class="spike" title="'+esc(s.monster[2]+' 至 '+s.monster[0])+'">历史妖股 · '+num(s.monster[1],0)+'%</span>':'')+'<div class="industry">' + esc(s.industry||'') + '</div></td>' +
            '<td class="num">' + num(s.price) + '</td>' +
            '<td class="num">' + num(s.score, 2) +
              (cuts?.length && s.score!=null && payload.source!=='auction_live'
               ? ' <small>档 '+(1+cuts.filter(x=>s.score>x).length)+'</small>' : '') + '</td>' +
            '<td class="desc">' + (v?.forces?'<strong>前天 → 昨天 → 当天　'+v.forces.map(x=>x==null?'—':num(x,1)).join(' → ')+'</strong><br>':'')+esc(s.detail || '')+(v?.board_10!=null?'<div class="industry">近 5 / 10 日封板 '+v.board_5+' / '+v.board_10+' 次'+(v.last_board?' · 最近 '+esc(v.last_board)+(v.board_exact?'':'（复权估算）'):'')+'</div>':'')+'<div class="industry">'+(volume ? volume+'<br>' : '')+((s.topics||[]).length?'<strong>'+esc(s.topics.join(' · '))+'</strong><br>':'')+esc((s.concepts||[]).slice(-4).join(' · '))+'</div></td>' +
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
    if(meta.name==='volume_rally'){
      const strip=document.createElement('div');
      strip.className='toolbar';
      strip.innerHTML='<strong>分时复核</strong>';
      for(const [day,code,name] of [['2026-12-25','002580','圣阳股份'],['2026-12-15','002045','国光电器']]){
        if(!meta.history_dates?.includes(day))continue;
        const example=document.createElement('button');
        example.className='btn rally-case';
        example.textContent=name+' · '+day;
        example.onclick=async()=>{
          const data=await fetchJson('data/volume_rally/tracking.json');
          const row=data.rows.find(r=>r.day===day&&r.code===code&&r.primary);
          if(row&&strip.isConnected)desk.inspect(row);
          else location.hash='#/volume_rally/history/'+day;
        };
        strip.appendChild(example);
      }
      if(strip.children.length>1)main.appendChild(strip);
    }
    if(meta.name==='offensive_intraday'){
      const strip=document.createElement('div');
      strip.className='toolbar';
      strip.innerHTML='<button class="btn wave-case">复核徐家汇 · 2026-12-14</button><span class="caption">一波有效，一波回吐。展开选股也可对照分时量和过滤原因。</span>';
      strip.firstChild.onclick=()=>desk.inspect({code:'002561',name:'徐家汇',day:'2026-12-14',version:'W1 形态复核',
        values:{window_dates:'2026-12-14'},panorama:true,waveCase:true});
      main.appendChild(strip);
    }
    if (data && data.note) {
      var n = document.createElement('div');
      n.className = 'note';
      n.textContent = data.note;
      main.appendChild(n);
    }
    var stocks = ((data && data.stocks) || []).map(s=>withTopics(s,site.taxonomy));
    if (!stocks.length) {
      desk.rally.control(meta,main,()=>{});
      var e = document.createElement('div');
      e.className = 'panel';
      e.innerHTML = '<div class="empty">暂无选股结果</div>';
      main.appendChild(e);
      return;
    }
    const host=document.createElement('div');
    desk.selectionTools(main, stocks, data, rows=>{
      if(!rows.length&&meta.name==='volume_rally'){
        host.innerHTML='<div class="empty">当前筛选条件下没有入选股票。</div>';
        return;
      }
      const panel=stockTable(rows, meta, data, 'selection');
      host.replaceChildren(expandAllBar(panel),panel);
    },meta);
    main.appendChild(host);
  }

  function renderChanges(meta, data) {
    var main = $('main');
    main.innerHTML = '';
    main.appendChild(renderPageHead(meta));
    main.appendChild(renderTabs(meta, 'changes'));
    var dates = (data && data.dates) || [];
    desk.rally.control(meta,main,()=>renderChanges(meta,data));
    var codes = desk.rally.changes(meta,(data && data.codes) || []);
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
  function renderMarket(onlyRSI) {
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
      if (onlyRSI) {
        head.querySelector('h1').textContent='超买超卖';
        head.querySelector('.sub').textContent='行业与概念指数 · 分别按最新可用收盘日统计';
        desk.panorama.rsi(main,d.rotation);
        return;
      }
      const openConcept = mountConceptHistory(main, d.data_date, {fetchJson, ensureChart, esc, pct, cls});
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
      var audit = d.concept_audit || {};
      var periods = Object.keys(cpp.periods || {}).filter(function (key) { return cpp.periods[key].length; });
      if (periods.length) {
        var p2 = document.createElement('div');
        p2.className = 'panel';
        var late = cpp.date < d.data_date ? ' · 数据滞后，站点行情已到 ' + esc(d.data_date) : '';
        p2.innerHTML = '<div class="chart-title">热门概念 · 涨幅前 20　' + esc(cpp.date || '') + late + '</div>' +
          '<div class="caption">取自同花顺概念资金流表，按区间涨幅排序，剔除榜单和部分非题材标签。这里的排名与人气热榜、资金净流入排名口径不同。仅列有数据的周期。</div>' +
          '<div class="toolbar" id="cp-bar"></div><div class="tbl-wrap" id="cp-tbl"></div>';
        main.appendChild(p2);
        var cbar = p2.querySelector('#cp-bar');
        var ctbl = p2.querySelector('#cp-tbl');
        var actP = periods.indexOf('即时') >= 0 ? '即时' : periods[0];
        function drawConcept(pKey) {
          actP = pKey;
          var rows = (cpp.periods[pKey] || []);
          var h = '<table><thead><tr><th>#</th><th>概念</th><th class="num">涨跌幅</th><th class="num">净额（亿元）</th><th>领涨股</th></tr></thead><tbody>';
          rows.forEach(function (x, i) {
            h += '<tr><td class="num">' + (i + 1) + '</td><td>' + esc(x.name) + '</td><td class="num ' + cls(x.change_pct) + '">' + pct(x.change_pct) + '</td><td class="num">' + (num(x.net_flow) || '—') + '</td><td>' + esc(x.lead_stock || '—') + '</td></tr>';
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
          b.textContent = p === '即时' ? '当日' : p;
          b.onclick = function () { drawConcept(p); };
          cbar.appendChild(b);
        });
        drawConcept(actP);
      } else {
        main.insertAdjacentHTML('beforeend', '<div class="panel"><div class="empty">暂无可用的同花顺概念涨幅快照</div></div>');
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
        const windowStart = Date.parse(d.data_date) - 13 * 86400000;
        p4.innerHTML = '<div class="chart-title">每日热门概念 · 涨幅前 8</div>' +
          '<div class="caption">仅列有快照的交易日。用同花顺同名指数的收盘涨幅核对日期，允许相差 0.01 个百分点。核对数量按过滤前的同名概念统计。</div>' +
          '<div class="tbl-wrap"><table class="daily-concepts"><thead><tr><th>交易日</th><th>同花顺概念资金流表 · 按涨幅排序</th><th>涨幅吻合 / 可比</th></tr></thead><tbody>' +
          cdates.map(function (dt) {
            var check = audit[dt] || {};
            var stamp = check.captured && check.captured !== dt ? '<br><small>' + esc(check.captured) + ' 采集</small>' : '';
            var excluded = check.excluded_top8 || [];
            var note = excluded.length ? '<br><small>原前八中已剔除 ' + esc(excluded.join('、')) + '</small>' : '';
            var items = hc[dt].map(function (x) {
              const label = Date.parse(dt) >= windowStart ? '<button class="stock-link" data-day="' + esc(dt) +
                '" data-name="' + esc(x.name) + '">' + esc(x.name) + '</button>' : esc(x.name);
              return '<span>' + label + ' <b class="' + cls(x.change_pct) + '">' + pct(x.change_pct) + '</b></span>';
            }).join(' ');
            var status = check.verified ? esc(check.matched) + ' / ' + esc(check.compared) : '未核验';
            return '<tr><td>' + esc(dt) + stamp + '</td><td>' + items + note + '</td><td>' + status + '</td></tr>';
          }).join('') + '</tbody></table></div>';
        p4.addEventListener('click', e => {
          const b = e.target.closest('[data-day]');
          if (b) openConcept(b.dataset.name, b.dataset.day);
        });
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
    if (name === 'shapes') {
      main.innerHTML='<div class="loading">正在载入历史走势…</div>';
      fetchJson('data/shape_review.json').then(data=>{
        if (token===routeId) renderShapeReview(main,data,{esc,ensureChart,pct,cls,expandChart});
      }).catch(err=>{
        if (token===routeId) main.innerHTML='<div class="empty">走势载入失败 · '+esc(err.message)+' · 请刷新重试</div>';
      });
      return;
    }
    if (name === 'market'||name === 'rsi') { renderMarket(name === 'rsi'); return; }
    if(['trend','sentiment'].includes(name)){
      desk.panorama.page(name).catch(err=>{if(token===routeId)main.append(document.createTextNode(err.message));});
      return;
    }
    if(name==='tiger'){
      desk.tiger.report(site).catch(err=>{if(token===routeId)main.append(document.createTextNode(err.message));});
      return;
    }
    var meta = findMeta(name);
    if (!meta) {
      main.innerHTML = '<div class="empty">请选择左侧策略</div>';
      return;
    }
    meta.data_date = meta.reference ? (meta.selection_date || '') : meta.data_date || (site && site.data_date);
    var rtab = parseRoute().tab;
    if (meta.research_only && rtab==='selection') rtab='study';
    if(meta.family==='tiger'&&['backtest','study','legacy'].includes(rtab)){
      const view=rtab==='legacy'&&meta.archive_study?
        desk.study(meta,meta.archive_study):desk.tiger.report(site,meta);
      view.catch(e=>{if(token===routeId)main.append(document.createTextNode(e.message));});
      return;
    }
    if (rtab==='tracking' || ((rtab==='study'||rtab==='backtest') && meta.study)) {
      (rtab==='tracking'?desk.tracking(meta):desk.study(meta)).catch(e=>{
        if(token===routeId) main.append(document.createTextNode(e.message));
      });
      return;
    }
    var tab = (rtab === 'backtest' || rtab === 'changes' || rtab === 'history') ? rtab : 'selection';
    main.innerHTML = '<div class="loading">加载中…</div>';
    if (tab === 'history') {
      desk.history(meta).catch(e=>{if(token===routeId)main.append(document.createTextNode(e.message));});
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
