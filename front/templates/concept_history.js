/* 仅用于市场概览。每日排名和涨幅来自同一列，个股按页面选中的交易日重排。 */
function conceptStocks(data, name, index, mainOnly, query) {
  const needle = query.trim().toLowerCase();
  return data.concepts[name].codes.map(code => {
    const [stock, values, raw] = data.stocks[code];
    return {code, stock, pct:values[index], raw};
  }).filter(row => (!mainOnly || /^(60|00)\d{4}$/.test(row.code)) &&
    (!needle || (row.code + row.stock).toLowerCase().includes(needle)))
    .sort((a,b) => (b.pct ?? -Infinity) - (a.pct ?? -Infinity) || a.code.localeCompare(b.code));
}

function mountConceptHistory(main, dataDate, {fetchJson, ensureChart, esc, pct, cls}) {
  const panel = document.createElement('section');
  panel.className = 'panel concept-history';
  panel.setAttribute('aria-label', '近两周热门概念');
  panel.innerHTML = '<div class="loading">正在加载近两周热门概念…</div>';
  main.appendChild(panel);
  const $ = selector => panel.querySelector(selector);
  const colors = ['#087969', '#5063c8', '#c67616', '#ae5387', '#3285ae'];
  const source = day => ({snapshot:'同花顺涨幅榜', index:'同花顺指数日线补算', missing:'当日数据不足'})[day.source];
  const percent = v => v == null ? '—' : '<b class="' + cls(v) + '">' + pct(v) + '</b>';
  let open;
  const ready = fetchJson('data/concept_history.json').then(data => {
    if (!panel.isConnected) return;
    const {days, concepts} = data;
    const dates = days.map(d => d.date);
    let index = days.findLastIndex(d => d.top.length);
    if (index < 0) {
      panel.innerHTML = '<div class="empty">近两周暂无可用的概念榜。</div>';
      return;
    }
    const names = Object.keys(concepts).sort((a,b) => a.localeCompare(b,'zh-CN'));
    let selected = days[index].top[0], metric = 0, chart;
    const gap = dates.at(-1) !== dataDate ? ' · 大盘行情截至 ' + esc(dataDate) : '';
    panel.innerHTML = `
      <div class="ch-head">
        <div><h2>热门概念走势 <small>近两周</small></h2>
          <small>${esc(dates[0])} 至 ${esc(dates.at(-1))} · ${days.length} 个交易日 · ${names.length} 个概念上榜${gap}</small>
        </div>
        <div class="ch-tools">
          <select class="field ch-picker" aria-label="选择两周内上榜的概念">${names.map(n => '<option>'+esc(n)+'</option>').join('')}</select>
          <div class="switcher"><button class="btn" data-metric="0">涨跌幅</button><button class="btn" data-metric="1">排名</button></div>
        </div>
      </div>
      <div class="ch-overview">
        <div class="ch-plot">
          <div class="ch-legend"></div>
          <div class="ch-chart" role="img"></div>
          <small>显示当日涨幅前 4 及所选概念。虚线标记所选日，点曲线或榜单查看成分股。<button class="stock-link ch-jump">查看明细 ↓</button></small>
        </div>
        <div class="ch-side">
          <div class="ch-date">
            <strong>涨幅前 8</strong><button class="btn" aria-label="上一交易日">‹</button>
            <select aria-label="选择交易日">${dates.map((d,i) => '<option value="'+i+'">'+esc(d.slice(5))+'</option>').join('')}</select>
            <button class="btn" aria-label="下一交易日">›</button>
          </div>
          <div class="ch-ranks"></div><small class="ch-source"></small>
        </div>
      </div>
      <div class="ch-detail">
        <div class="ch-head">
          <div aria-live="polite" class="ch-title"></div>
          <div class="ch-tools">
            <select class="field ch-scope" aria-label="个股范围"><option value="all">全部市场</option><option value="main">沪深主板</option></select>
            <input type="search" class="field" placeholder="股票代码或名称" aria-label="筛选股票">
          </div>
        </div>
        <div class="ch-info"></div>
        <div class="ch-table tbl-wrap" tabindex="0"></div>
      </div>
      <details><summary>数据来源与计算方法</summary>
        <p>每日按同花顺概念资金流表的涨幅排序，过滤榜单和部分非题材标签。缺少快照时，按同名指数相邻交易日的收盘价补算。排名以当日有效概念为准，缺数保留空白。</p>
        <p>个股按同花顺行情页及个股 F10 采集到的名单回看，历史日期的实际成分可能不同。公开行情页最多提供前 50 只，较大概念可能漏股。涨幅按相邻交易日的腾讯前复权收盘价计算，带 * 的个股用新浪未复权日线。停牌或缺少可比价格时置于末尾。</p>
      </details>`;

    const picker = $('.ch-picker'), dateSelect = $('.ch-date select'), search = $('input');
    function stocks() {
      const g = concepts[selected], cell = g.series[index];
      const rows = conceptStocks(data, selected, index, $('.ch-scope').value === 'main', search.value);
      const measured = rows.filter(r => r.pct != null);
      const up = measured.filter(r => r.pct > 0).length, down = measured.filter(r => r.pct < 0).length;
      const stamp = g.start === g.end ? g.start : g.start + ' 至 ' + g.end;
      const link = /^\d{6}$/.test(g.code) ? '<a href="https://q.10jqka.com.cn/gn/detail/code/'+g.code+'/" target="_blank" rel="noopener noreferrer">同花顺原页 ↗</a>' : '';
      $('.ch-title').innerHTML = '<h3>' + esc(selected) + ' · 成分股</h3><small>' + esc(dates[index]) +
        (cell ? '　概念 ' + percent(cell[0]) + '　涨幅第 ' + cell[1] + ' 名' : '　概念涨幅缺失') + '</small>';
      const count = g.codes.length;
      const coverage = g.total && g.total === count ? '已收录 ' + count + ' 只' :
        '<span class="ch-partial">已收录 ' + count + (g.total ? ' / ' + g.total : '') + ' 只 · 仅按已收录股票排名</span>';
      $('.ch-info').innerHTML = count ? '<span>' + coverage + ' · 按 ' + esc(stamp) + ' 采集的成分回看</span>' +
        '<span>显示 ' + rows.length + ' 只　<b class="pos">涨 ' + up + '</b>　平 ' + (measured.length-up-down) +
        '　<b class="neg">跌 ' + down + '</b>' + (rows.length > measured.length ? '　无行情 ' + (rows.length-measured.length) : '') + '</span>' + link : link;
      const scale = Math.max(1, ...measured.map(r => Math.abs(r.pct)));
      const container = $('.ch-table');
      container.innerHTML = rows.length ? '<table><thead><tr><th>#</th><th>股票</th><th>市场</th><th class="num" aria-sort="descending">当日涨幅 ↓</th><th class="ch-bars"></th></tr></thead><tbody>' +
        rows.map((r,i) => {
          const board = /^(00|60)/.test(r.code) ? '沪深主板' : r.code.startsWith('30') ? '创业板' : r.code.startsWith('68') ? '科创板' : '北交所';
          const width = Math.abs(r.pct || 0) / scale * 50;
          return '<tr><td>' + (r.pct == null ? '—' : i+1) + '</td><td><strong>' + esc(r.stock) +
            (r.raw ? '<sup title="新浪未复权日线">*</sup>' : '') + '</strong> <small>' + esc(r.code) + '</small></td><td>' + board +
            '</td><td class="num">' + percent(r.pct) + '</td><td class="ch-bars"><div><i class="' +
            cls(r.pct) + '" style="width:' + width + '%;left:' + (r.pct < 0 ? 50-width : 50) + '%"></i></div></td></tr>';
        }).join('') + '</tbody></table>' : '<div class="empty">' + (count ? '当前筛选下没有匹配的股票' : '暂无可用的同花顺成分名单') + '</div>';
      container.scrollTop = 0;
    }

    function draw() {
      const day = days[index];
      picker.value = selected;
      dateSelect.value = index;
      $('.ch-date button').disabled = index === 0;
      $('.ch-date button:last-child').disabled = index === days.length-1;
      panel.querySelectorAll('[data-metric]').forEach(b => b.setAttribute('aria-pressed', Number(b.dataset.metric) === metric));
      const lines = day.top.slice(0,4);
      if (!lines.includes(selected)) lines.push(selected);
      const button = (name, label) => '<button data-concept="' + esc(name) + '" aria-pressed="' + (name === selected) + '">' + label + '</button>';
      $('.ch-ranks').innerHTML = day.top.map((name,i) => button(name, '<span>' + (i+1) + '</span><strong>' + esc(name) + '</strong>' +
        percent(concepts[name].series[index][0]))).join('') || '<div class="empty">缺少当日排名</div>';
      $('.ch-source').textContent = source(day) + (day.n ? ' · ' + day.n + ' 个概念' : '');
      $('.ch-legend').innerHTML = lines.map((n,i) => button(n, '<i style="background:' + colors[i] + '"></i>' + esc(n))).join('');
      const plot = $('.ch-chart');
      plot.setAttribute('aria-label', lines.join('、') + '近两周每日' + (metric ? '排名' : '涨跌幅'));
      chart = ensureChart(plot, {
        animation:false, color:colors, grid:{left:8,right:18,top:14,bottom:10,containLabel:true},
        tooltip:{trigger:'axis',confine:true,formatter:items => {
          if (!items.length) return '';
          const i = items[0].dataIndex;
          return '<b>'+esc(dates[i])+'</b> · '+source(days[i])+'<br>' + items.map(p => {
            const cell = concepts[p.seriesName].series[i];
            return p.marker + esc(p.seriesName) + '　' + (cell ? percent(cell[0])+' · 第 '+cell[1]+' 名' : '—');
          }).join('<br>');
        }},
        xAxis:{type:'category',boundaryGap:false,data:dates,triggerEvent:true,axisTick:{show:false},
          axisLine:{onZero:false,lineStyle:{color:'#cedbe1'}},axisLabel:{color:'#506577',hideOverlap:true,formatter:d=>d.slice(5)}},
        yAxis:{type:'value',inverse:!!metric,min:metric?1:undefined,minInterval:metric?1:undefined,
          axisLabel:{color:'#506577',formatter:metric?'{value}':'{value}%'},splitLine:{lineStyle:{color:'#e9eff2'}}},
        series:lines.map((name,i) => ({
          name,type:'line',triggerLineEvent:true,connectNulls:false,symbol:'circle',showAllSymbol:true,
          data:concepts[name].series.map(cell=>cell?.[metric] ?? null),symbolSize:name===selected?8:6,
          z:name===selected?5:2,lineStyle:{width:name===selected?3:1.7,opacity:name===selected?1:.72},
          emphasis:{focus:'series'},markLine:i ? undefined : {silent:true,symbol:'none',label:{show:false},
            lineStyle:{color:'#76919d',type:'dashed'},data:[{xAxis:day.date}]}
        }))
      });
      if (chart) {
        chart.off('click');
        chart.on('click', p => {
          if (p.componentType === 'xAxis') choose(selected, dates.indexOf(p.value));
          else if (p.componentType === 'series') choose(p.seriesName, Number.isInteger(p.dataIndex) ? p.dataIndex : index);
        });
      } else plot.textContent = '图表未加载，可通过榜单查看明细。';
      stocks();
    }

    function choose(name, i) {
      if (!concepts[name] || !days[i]) return;
      if (selected !== name) search.value = '';
      selected = name;
      index = i;
      draw();
    }
    $('.ch-jump').onclick = () => $('.ch-detail').scrollIntoView({block:'start'});
    picker.onchange = () => choose(picker.value, index);
    dateSelect.onchange = () => choose(selected, Number(dateSelect.value));
    $('.ch-date button').onclick = () => choose(selected, index-1);
    $('.ch-date button:last-child').onclick = () => choose(selected, index+1);
    $('.ch-scope').onchange = stocks;
    search.oninput = stocks;
    panel.addEventListener('click', event => {
      const b = event.target.closest('button');
      if (b?.dataset.concept) choose(b.dataset.concept, index);
      if (b?.dataset.metric != null) { metric = Number(b.dataset.metric); draw(); }
    });
    draw();
    open = (name, day) => {
      choose(name, dates.indexOf(day));
      panel.scrollIntoView({block:'start'});
    };
  }).catch(err => {
    panel.innerHTML = '<div class="empty">热门概念走势加载失败，其他行情仍可查看。</div>';
    console.warn('热门概念走势', err);
  });
  return (name, day) => ready.then(() => open?.(name, day));
}
