/* 主板研究台。明细与日 K 在用户打开时加载。 */
function createDesk({ $, computeMA, esc, num, pct, cls, fetchJson, head, tabs, expandChart, activeName }) {
  const fmt = v => v == null ? '—' : num(v);
  const pc = v => v == null ? '—' : '<span class="' + cls(v) + '">' + pct(v) + '</span>';
  // 百分比先用胜场和样本数算至基点，避免摘要的三位小数再次舍入。
  const winPct=(wins,n)=>Math.floor((20000*wins+n)/(2*n))/100;
  const rate=g=>g?.n && Number.isInteger(g.wins)?winPct(g.wins,g.n):g?.win;
  const tags = {daily:'收盘', auction_live:'竞价', replay:'回放', legacy:'旧版'};
  const years = {train:'训练', validation:'验证', test:'2026 复查', all:'全期', early:'早期复核'};
  const cached = new Map();

  async function unpack(url) {
    if (cached.has(url)) return cached.get(url);
    const r = await fetch(url);
    if (!r.ok) throw Error('未找到对应行情或分片');
    const data = await new Response(r.body.pipeThrough(new DecompressionStream('gzip'))).json();
    if (cached.size >= 5) cached.delete(cached.keys().next().value);
    cached.set(url, data);
    return data;
  }

  function make(tag, style='', html='') {
    const el = document.createElement(tag);
    el.className = style;
    el.innerHTML = html;
    return el;
  }
  function table(labels, rows, empty='暂无满足条件的记录') {
    return '<div class="tbl-wrap"><table><thead><tr>' +
      labels.map(x => '<th>' + esc(x) + '</th>').join('') +
      '</tr></thead><tbody>' + rows.join('') + '</tbody></table>' +
      (rows.length ? '' : '<div class="empty">' + esc(empty) + '</div>') + '</div>';
  }
  function tr(values, className='') {
    return '<tr class="' + className + '">' + values.map(v => '<td>' + v + '</td>').join('') + '</tr>';
  }
  function select(label, choices, value) {
    const node = make('select','field');
    node.setAttribute('aria-label', label);
    for (const [v,t] of choices) node.add(new Option(t, v));
    node.value = value;
    return node;
  }
  function search(label) {
    const field = make('input','field');
    field.type = 'search';
    field.placeholder = label;
    field.setAttribute('aria-label',label);
    return field;
  }
  function routeHeader(meta, tab) {
    const section = make('div');
    section.append(head(meta), tabs(meta, tab));
    $('main').replaceChildren(section);
    return section;
  }
  function metric(label, value) {
    return '<div class="card"><div class="k">' + esc(label) + '</div><div class="v">' + value + '</div></div>';
  }
  function menuLink(key, text, tab='') {
    return '<a href="#/' + esc(key) + (tab ? '/' + tab : '') + '">' + esc(text) + '</a>';
  }
  function conclusion(q) {
    if (!q || q.days<30) return "样本不足";
    if (q.win<50) return '胜率低于一半';
    return "继续观察";
  }

  function overview(site) {
    const root = make('section','overview');
    root.innerHTML = '<div class="page-head"><div><h1>策略对照</h1><div class="sub">沪深主板 · 日线截至 ' + esc(site.data_date) + ' · 2026 年复查段</div></div></div>';
    const list = site.strategies.filter(s => s.research && !s.reference);
    root.append(make('p','caption','先按原始得分取榜首和前三，停牌或开盘近涨停不补位。逐笔统计扣费后正收益占比，观察至参考开盘后第 5 个交易日收盘。'));
    root.append(make('div','panel',table(['策略','最新选股','研究版本','有效日','榜首胜率','前三胜率','前三中位数','前三下十分位','复查结论','复盘'],
      list.map(s => {
        const {top,first,tag} = s.research;
        // 盘前快照的日期可能晚于最新完整日线，单列日期，不借用日线研究版本。
        const auction=s.source==='auction_live' && s.selection_date && s.selection_date>=site.data_date;
        const latest=auction ? menuLink(s.name,s.selection_date+' 竞价 '+s.selection_count+' 只')
          : s.selection_date===site.data_date ? s.selection_count : '未更新';
        return tr([menuLink(s.name,s.display), latest,
          esc(tag),top.days,pc(rate(first)),pc(rate(top)),pc(top.median),pc(top.tail),conclusion(top),menuLink(s.name,'版本明细','study')]);
      }))));
    root.append(make('p','caption','2026 年走势已用于分析失败模式。复查只能说明历史差异。分时和竞价样本集中在少数交易日。'));
    $('main').replaceChildren(root);
  }

  function sectors(root, d, site) {
    const b = (d.breadth || {})[d.data_date] || {};
    const index = d.index || [], last = index.at(-1), prev = index.at(-2);
    const delta = last && prev ? 100*(last.close/prev.close-1) : null;
    const stats = make('div','cards market-cards',
      metric('沪深 300',fmt(last?.close) + ' <small>' + pc(delta) + '</small>') +
      metric('主板上涨 / 下跌','<span class="pos">' + (b.up ?? '—') + '</span> / <span class="neg">' + (b.down ?? '—') + '</span>') +
      metric('上涨占比',b.up_ratio == null ? '—' : num(b.up_ratio,1)+'%') +
      metric('当日行情覆盖',(site.coverage ?? '—')+' <small>/ '+ (site.pool ?? '—') + '</small>'));
    root.append(stats);
    const promotion=(d.promotion||[]).slice(-15).reverse();
    if(promotion.length) {
      const group=make('section','panel','<div class="chart-title">昨日涨停股表现 · 主板</div>');
      const day=select('复盘交易日',promotion.map(x=>[x.day,x.day]),promotion[0].day);
      const stats=make('div'),controls=make('div','toolbar');
      controls.append(day);
      group.append(controls,stats);
      const drawPromotion=()=>{
        const item=promotion.find(x=>x.day===day.value);
        const high=item.leaders.map(r=>'<span><b>'+r.height+' 板</b> '+esc(r.name)+' <small>'+esc(r.industry)+'</small></span>');
        stats.innerHTML=table(['可比数','当日涨幅中位数','收红占比','首板晋级','二板晋级','三板以上晋级'],
          [tr([item.n,pc(item.median),pc(item.positive),...item.levels.map(([hit,n])=>n?hit+' / '+n:'—')])])+
          '<div class="attributes ladder">'+(high.join('')||'当日无连板记录')+'</div>';
      };
      day.onchange=drawPromotion;
      drawPromotion();
      root.append(group);
    }
    if (!d.sectors?.length) return;
    const panel=make('section','panel sector-panel','<div class="chart-title">主板行业与板块</div>');
    const controls=make('div','toolbar'), grid=make('div','sector-grid');
    const type=select('分类',[['行业','行业'],['板块','概念及其他板块']],'行业');
    const horizon=select('排行周期',[[1,'当日'],[5,'近 5 日'],[20,'近 20 日']],1);
    const order=select('排序方式',[[1,'领涨'],[-1,'领跌']],1);
    const query=search('搜索板块');
    controls.append(type,horizon,order,query);
    panel.append(controls,grid,make('p','caption','当前成员等权回看，至少 5 只。成员快照 ' + esc(d.themes_date) +
      '。右侧为当日上涨家数占比，未用于历史选股。'));
    function draw() {
      const key=horizon.value;
      const rows=d.sectors.filter(r => r.kind===type.value && r[key]!=null && r.name.includes(query.value.trim()))
        .sort((a,b)=>Number(order.value)*(b[key]-a[key])).slice(0,12);
      grid.innerHTML=rows.map(r=>'<div class="sector"><div><strong>'+esc(r.name)+'</strong><small>'+r.count+' 只</small></div>'+
        '<b>'+pc(r[key])+'</b><div class="breadth"><span style="width:'+r.breadth+'%"></span></div><small>'+r.breadth+'%</small></div>'
      ).join('') || '<div class="empty">无匹配板块</div>';
    }
    controls.oninput=draw;
    draw();
    root.append(panel);
  }

  function selectionTools(main, stocks, data, show) {
    const row=make('div','toolbar picks');
    const query=search('股票代码、名称或板块');
    const sort=select('排序', [['rank','强度排名'],['code','股票代码'],['industry','所属行业']], 'rank');
    const options=(data.themes || []).map(t=>[t.name,t.kind+' · '+t.name+' ('+t.count+')']);
    const theme=select('所属板块',[['','全部板块'],...options],'');
    const count=make('span','toolbar-note');
    row.append(query,sort,theme,count);
    main.append(row);
    const repeated=(data.themes||[]).filter(t=>t.count>1);
    for(const kind of ['行业','板块']) {
      const top=repeated.filter(t=>t.kind===kind && (!t.members || t.members>=5))
        .sort((a,b)=>(b.lift||0)-(a.lift||0)||b.count-a.count).slice(0,6);
      if(!top.length) continue;
      const chips=make('div','chips');
      chips.append(make('b','chip-caption',kind));
      for (const t of top) {
        const stats=t.members ? t.count+' / '+t.members+' · '+num(t.lift)+' 倍' : t.count+' 只';
        const button=make('button','chip',esc(t.name)+' <strong>'+stats+'</strong>');
        button.onclick=()=>{theme.value=theme.value===t.name ? '' : t.name; draw();};
        chips.append(button);
      }
      main.append(chips);
    }
    if (repeated.some(t=>t.lift)) {
      main.append(make('p','caption','入选数 / 同板块可比股票数。倍数为入选股中该板块占比与扫描池中占比之比，只用有标签的股票。小板块易出现高倍数。'));
    }
    function draw() {
      const term=query.value.trim().toLowerCase();
      const shown=stocks.filter(s=>{
        const fields=[s.industry,...(s.concepts||[])];
        return (!theme.value || fields.includes(theme.value)) &&
          [s.code,s.name,...fields].join(' ').toLowerCase().includes(term);
      });
      if (sort.value!=='rank') shown.sort((a,b)=>String(a[sort.value]||'').localeCompare(String(b[sort.value]||''),'zh'));
      count.textContent=shown.length+' / '+stocks.length+' 只';
      show(shown);
    }
    row.oninput=draw;
    draw();
  }


  async function candles(row, run) {
    const base=run ? 'data/studies/'+run : 'data/quotes';
    const [quotes,benchmark]=await Promise.all([
      unpack(base+(run ? '/quotes/'+row.code.slice(-2) : '/'+row.code)+'.bin'),
      fetchJson(base+'/index.json')
    ]);
    const k=run ? Object.fromEntries(['dates','open','high','low','close','volume'].map((key,i)=>[key,quotes[row.code][i]])) : quotes;
    const date=row.day||row.signal_date;
    const i=k.dates.indexOf(date);
    if (i<0) throw Error('当前行情未覆盖此信号日');
    const start=Math.max(0,i-100), end=i+31;
    const kline={};
    for (const key of ['dates','open','high','low','close','volume']) kline[key]=k[key].slice(start,end);
    if (run) kline.ma=Object.fromEntries([10,20,250].map(n=>[n,computeMA(k.close,n).slice(start,end)]));
    else if (k.ma) kline.ma=Object.fromEntries(Object.entries(k.ma).map(([key,v])=>[key,v.slice(start,end)]));
    const marks=[{date,label:'信号'}];
    const anchor=row.values?.a_date || row.values?.board_date;
    if (anchor) marks.unshift({date:anchor,label:'起点'});
    if (row.start && row.start!==date) marks.push({date:row.start,label:'观察'});
    return expandChart({...row,kline,marks,detail:row.detail||date+' · 得分 '+fmt(row.score)}, {benchmark},'selection');
  }

  let modalId=0;
  function close() {
    modalId++;
    $('modal').classList.remove('open');
    $('modal-body').replaceChildren();
  }
  $('modal-close').onclick=close;
  $('modal').onclick=e=>{ if(e.target===$('modal')) close(); };
  document.addEventListener('keydown',e=>{if(e.key==='Escape') close();});
  async function inspect(row, run) {
    const token=++modalId;
    const body=$('modal-body');
    $('modal').classList.add('open');
    $('modal-close').focus();
    body.innerHTML='<div class="loading">加载行情…</div>';
    try {
      const chart=await candles(row,run);
      if(token!==modalId) return;
      body.replaceChildren(chart);
      if (row.values) {
        const v=row.values;
        const fields={resist:'抗跌',attack:'横盘进攻',follow:'上涨跟随',resist_n:'下跌样本',attack_n:'横盘样本',follow_n:'上涨样本',
          shape_score:'原始强度',r5:'近 5 日涨幅 %',r20:'近 20 日涨幅 %',r60:'近 60 日涨幅 %',sigma20:'20 日波动 %',
          vol20:'20 日量比',rps120:'RPS120',rps250:'RPS250',max_drawdown_20d:'20 日回撤 %',ma20_gap:'均线乖离 %',
          vol_ratio:'量比',bottom_pos:'首板位置',sustain_ratio:'维持倍数',open_up_pct:'高开 %',cnt:'脉冲数',
          max_zf:'最大拉升 %',pullback:'回落 %',avg_excess_pct:'平均超额 %',break_pct:'破位 %',interval:'间隔日'};
        const list=Object.entries(fields).filter(([k])=>typeof v[k]==='number')
          .map(([k,label])=>'<span>'+label+' <b>'+num(v[k],k.endsWith('_n')?0:2)+'</b></span>');
        body.append(make('div','attributes',list.join('')));
        if (v.detail) body.append(make('p','caption',esc(v.detail)));
      }
    } catch(err){ if(token===modalId) body.textContent=err.message; }
  }

  function records(host, rows, run, horizon='5',cuts=[]) {
    const searchBox=search('代码、名称或信号日期');
    const order=select('明细排序',[['day','最近信号'],['score','高分优先'],['worst','跌幅最大'],['best','涨幅最大']],run?'score':'day');
    const scope=select('筛选范围',run ? [['all','所有命中'],['first','每日榜首'],['top','每日前三'],['loss','前三名亏损'],['pending','未到期或无报价']] :
      [['all','全部来源'],['daily','当日记录'],['auction_live','竞价'],['replay','回放'],['legacy','旧版']],'all');
    const band=select('评分档位',[['all','全部分数段'],...[5,4,3,2,1].map(g=>['g'+g,'档 '+g+(g===5?' · 最高':'')])],'all');
    const bar=make('div','toolbar'), body=make('div'), pager=make('div','toolbar pager');
    const sample=make('p','caption ledger-stats');
    sample.setAttribute('aria-live','polite');
    bar.append(searchBox,order,scope);
    if(run && cuts.length) bar.append(band);
    host.replaceChildren(bar,...(run?[sample]:[]),body,pager);
    const grade=r=>1+cuts.filter(x=>r.score>x).length;
    const value=r=>run ? r[horizon]?.[1] : r.latest;
    const labels=run ? ['信号日','股票','当日排名','得分','参考开盘','观察至','期末','超额','上冲','下探','走势'] :
      ['信号日','股票','来源','版本','得分','1 日','3 日','5 日','10 日','20 日','至今','走势'];
    let page=0;
    function draw() {
      const term=searchBox.value.trim().toLowerCase();
      const shown=rows.filter(r=>{
        if (![r.name,r.code,r.day].join(' ').toLowerCase().includes(term)) return false;
        if(band.value!=='all' && grade(r)!==Number(band.value.slice(1))) return false;
        switch(scope.value) {
          case 'first':return r.rank===1;
          case 'all':return true;
          case 'top':return r.rank<=3;
          case 'loss':return r.rank<=3 && value(r)<0;
          case 'pending':return value(r)==null;
          default:return scope.value===r.source;
        }
      });
      if (run) {
        const complete=shown.filter(r=>Number.isFinite(value(r)));
        const days=new Set(complete.map(r=>r.day)).size;
        const returns=complete.map(value).sort((a,b)=>a-b), k=returns.length;
        const median=k?(returns[Math.floor((k-1)/2)]+returns[Math.floor(k/2)])/2:null;
        const wins=returns.filter(x=>x>0).length;
        const detail='有效 '+days+' 日 · 已到期 '+k+' / '+shown.length+' 笔';
        sample.innerHTML=detail+(!k || scope.value==='loss'?'':' · 盈利 '+wins+' 笔 · 扣费胜率 <b>'+num(winPct(wins,k))+'%</b>'+
          ' · 中位数 '+pc(median)+(days<30?' · 样本不足':''));
      }
      if (order.value==='score') shown.sort((a,b)=>b.score-a.score);
      if (['best','worst'].includes(order.value)) {
        const sign=order.value==='best'?-1:1;
        shown.sort((a,b)=>(value(a)==null)-(value(b)==null)||sign*(value(a)-value(b)));
      }
      const selected=shown.slice(page*30,page*30+30);
      body.innerHTML=table(labels,selected.map((r,i)=>{
        const whole=[esc(r.day),'<b>'+esc(r.name)+'</b> <small>'+esc(r.code)+'</small>'];
        const item=r[horizon];
        const button='<button class="btn" data-row="'+i+'">K 线</button>';
        return run ? tr([...whole,r.rank,fmt(r.score)+(cuts.length?' · 档 '+grade(r):''),r.start?fmt(r.price):esc(r.status),esc(item?.[0] || r.status),
          ...[1,2,3,4].map(k=>pc(item?.[k])),button]) :
          tr([...whole,tags[r.source]||'历史',esc(r.version),fmt(r.score),...[1,3,5,10,20,'latest'].map(k=>pc(r[k])),button]);
      }));
      body.onclick=e=>{const btn=e.target.closest('[data-row]'); if(btn) inspect(selected[btn.dataset.row],run);};
      const prev=make('button','btn','上一页'),next=make('button','btn','下一页');
      prev.disabled=!page;
      next.disabled=(page+1)*30>=shown.length;
      prev.onclick=()=>{page--;draw();};
      next.onclick=()=>{page++;draw();};
      pager.replaceChildren(make('span','caption',shown.length+' 条 · 第 '+(page+1)+' / '+Math.max(1,Math.ceil(shown.length/30))+' 页'),prev,next);
    }
    bar.oninput=()=>{page=0;draw();};
    draw();
  }

  async function tracking(meta) {
    const root=routeHeader(meta,'tracking');
    const data=await fetchJson('data/'+meta.name+'/tracking.json');
    root.append(make('p','caption','按信号日收盘至各交易日收盘计算，未扣成本。至今截至 '+esc(data.day)+'，缺失或未到期显示 —。回放表示事后重算。'));
    const panel=make('div','panel ledger');
    root.append(panel);
    records(panel,data.rows,null);
  }


  function review(d) {
    const months=Object.entries(d.monthly);
    if (!months.length) return '';
    const positive=months.filter(([,v])=>v.excess>0).length;
    const rows=months.map(([m,v])=>tr([esc(m),v.days,pc(v.excess)]));
    let result='<details class="versions"><summary>前三名 5 日超额为正的月份　'+positive+' / '+months.length+
      '</summary>'+table(['信号月份','有效信号日','按日等权超额'],rows)+'</details>';
    if (d.stability) {
      const {rank_ic,ic_days,interval}=d.stability;
      result+='<div class="panel"><div class="chart-title">2026 年排序复核 · 5 日</div>'+
        '<p>同日分数与超额的秩相关均值 <b>'+(rank_ic==null?'—':num(rank_ic,4))+'</b>（'+ic_days+' 日）。'+
        (interval?'前三名日均超额的 95% 重抽样区间为 '+pc(interval[0])+' 至 '+pc(interval[1])+'。':'有效信号日不足，未计算区间。')+'</p>'+
        '<p class="caption">同日须有至少 5 只可比较的股票。正相关表示高分股更常排在涨幅前列。区间按连续 20 个交易日分块重抽 2,000 次，仅反映历史波动，未校正多版本筛选。</p></div>';
    }
    if (d.behavior) {
      const stats=['低分组','高分组','每日前三'].flatMap((label,j)=>
        d.behavior[['low','high','top'][j]].map((v,i)=>tr([label,['抗跌','横盘进攻','跟涨'][i],v.days,
          pc(v.rate),pc(v.market),v.days?num(v.rate-v.market)+' 个百分点':'—'])));
      result+='<div class="panel"><div class="chart-title">入选后 20 日还能保持原有特征吗</div>'+
        table(['分组','表现','交易日','入选股达标率','同期主板','相差'],stats)+
        '<p class="caption">只纳入完整 20 日样本。按未来每个交易日计算组内达标比例，再按日等权。抗跌指跌市跑赢指数，横盘进攻要求涨幅超过自身波动的四分之一，跟涨要求捕获指数涨幅的八成。重复入选的窗口可能重叠。</p></div>';
    }
    return result;
  }

  function reliabilityPanel(v,sample) {
    const r=sample.reliability;
    if (!r) return '';
    const ci=val=>val ? val.map(x=>num(x,1)+'%').join(' – ') : '—';
    const line=(label,g)=>tr([esc(label),g.days,g.n,g.wins,pc(rate(g)),ci(g.ci),pc(g.median),pc(g.tail),g.days<30?'样本不足':'']);
    const cuts=v.cuts||[];
    const rows=[line('榜首',r.first),line('前三',r.three),...r.grades.map((g,i)=>{
      const lo=i===0?'':fmt(cuts[i-1])+' < ';
      const hi=i===4?'':' ≤ '+fmt(cuts[i]);
      return line('档 '+(i+1)+'　'+lo+'分'+hi,g);
    })];
    return '<div class="panel"><div class="chart-title">前排与评分可靠性 · 固定 5 日</div>'+
      table(['名次 / 原始分','有效日','样本','盈利','胜率','Wilson 95%','中位数','下十分位','提示'],rows)+
      '<p class="caption">前三胜率按 20 个交易日分块重采样的 95% 区间为 '+ci(r.three.block)+
      '。逐笔区间未校正同日相关。'+(cuts.length?'按训练期 20%、40%、60%、80% 分位固定边界。同分不拆档，5 档最高，留空表示无样本。':'训练期无可用分数，暂不划档。')+'</p></div>';
  }

  async function study(meta) {
    const root=routeHeader(meta,'study');
    const prefix='data/studies/'+meta.study+'/'+meta.name+'/';
    const data=await fetchJson(prefix+'summary.json');
    const controls=make('div','toolbar');
    const current=meta.research?.tag;
    const title=v=>v.tag+(v.tag===current?' · 主版本':v.tag===data.selected?' · 研究选择':'');
    const version=select('参数版本',data.versions.map(v=>[v.tag,title(v)]),current||data.selected);
    const period=select('样本期',Object.entries(years).filter(([k])=>k!=='early'||data.extended),'test');
    const horizon=select('观察期',[1,3,5,10,20].map(n=>[n,n+' 日']),'5');
    controls.append(version,period,horizon);
    const summary=make('div'), ledger=make('div','ledger panel');
    root.append(controls,summary,ledger);
    let request=0;
    async function draw() {
      const ticket=++request;
      const v=data.versions.find(x=>x.tag===version.value);
      const p=period.value, n=horizon.value, sample=v.periods[p];
      const [from,to]=data.periods[p];
      const visible=sample.horizons[n], top=sample.top[n];
      const compare=data.versions.map(other=>{
        const s=other.periods[p], a=s.horizons[n], t=s.top[n];
        const label='<button data-tag="'+esc(other.tag)+'" class="btn">'+esc(other.tag)+'</button>';
        return tr([label,s.signals,a.n,t.days,pc(rate(n==='5' && s.reliability?s.reliability.three:t)),pc(t.median),pc(t.tail),pc(t.peak),pc(t.trough),pc(t.daily_excess)],
          other===v?'selected':'');
      });
      const bands=sample.bands.map((g,i)=>tr([['低分','中分','高分'][i],g.n,pc(g.mean),pc(g.excess),pc(g.peak),pc(g.trough),pc(g.win)]));
      const opening=meta.name==='weak_to_strong';
      const note=o=>esc(o.note.replace('当日量比',opening?'昨日量比':meta.name.startsWith('tiger')?'B/A 量比':'当日量比'));
      summary.innerHTML='<p class="caption">'+esc(from||data.start)+' 至 '+esc(to==='9999'?data.end:to+' 前')+
        ' · '+(opening?'信号日开盘仅作参照，确认后未必能按此价成交':'信号次日开盘为起点')+
        ' · 期末扣 '+num(data.cost)+'% 往返成本 · 沪深 300 同期对照</p>'+
        '<div class="cards">'+metric('完整观察',visible.n+' <small>/ '+sample.signals+'</small>')+
        metric('前三胜率',pc(rate(n==='5' && sample.reliability?sample.reliability.three:top)))+metric('前三收益中位数',pc(top.median))+
        metric('前三收益下十分位',pc(top.tail))+metric('开盘近涨停剔除',sample.blocked)+'</div>'+
        '<div class="panel"><div class="chart-title">参数版本对比</div>'+
        table(['版本','信号','有效','前三信号日','前三胜率','前三中位数','前三下十分位','前三上冲','前三下探','前三日均超额'],compare)+
        '<p class="caption"><b>'+esc(v.tag)+'</b>　'+note(v)+'</p></div>'+
        (current && data.selected!==current ? '<p class="note">研究候选 '+esc(data.selected)+' 尚未替换 '+esc(current)+'。同日对照、高低档覆盖与跨期稳定性仍需核验。</p>':'')+
        reliabilityPanel(v,sample)+
        '<details class="versions"><summary>'+(meta.reference?'':('主版本 '+esc(current)+' · '))+'研究选择 '+esc(data.selected)+' · '+esc(data.reason)+'</summary>'+
        '<p>按信号日取前三只，开盘近涨停、停牌、缺口及跨样本期的结果不补位。期末均值按信号计算，前三日均超额按日等权。上冲和下探相对开盘，包含开盘当天，不能视作卖出收益。</p>'+
        (data.rank_first && !meta.reference ? '<p>P1 按形态、波动率和涨幅重排。P2 加波动与加速上限，P3 增加指数确认。P4 混合主版本评分，P5 加下行波动与收盘位置。以榜首、前三胜率和中位数优先，验证和训练均须通过。</p>':'')+
        (data.versions.some(t=>t.tag==='R3e')?'<p>R3 因检查九阳股份的漏选而设计。可选择 R3c，搜索 002242 查看该例。开发时已知它的后续走势，不能作为独立验证。</p>':'')+
        '<p>开发中已查看过 2026 年走势。分数不等于未来概率，各版本分值仅适合内部排名。</p>'+
        (data.versions.some(t=>t.tag==='R2a')?'<p>R2 按原始形态、20 日与 5 日涨幅、量比及波动打分。双虎使用 B/A 量比，弱转强所有收盘量价指标截至昨日，R2b 进一步限制短期涨幅与放量。</p>':'')+
        '<div class="attributes">'+Object.entries(v.config).map(([k,x])=>'<span>'+esc(k)+' <b>'+esc(String(x))+'</b></span>').join('')+'</div>'+
        data.versions.map(o=>'<div class="ver-row"><b>'+esc(o.tag)+'</b>　'+note(o)+'</div>').join('')+
        '</details>'+
        (sample.reliability?'':bands.length ? '<div class="panel"><div class="chart-title">强度分组 · 固定 5 日</div>'+
          table(['分组','有效','均值','超额','上冲','下探','正收益率'],bands)+
          '<p class="caption">训练期 30% / 70% 分位点为 '+v.bounds.map(fmt).join(' / ')+'。同分不拆组。</p></div>' :
          '<p class="note">训练期样本不足，仅展示观察结果。</p>')+
        (p==='test' && v.tag===data.diagnostics?.tag ? review(data.diagnostics) : '')+
        '<h2>逐笔走势 · '+esc(n)+' 日</h2>';
      summary.onclick=e=>{const b=e.target.closest('[data-tag]');if(b){version.value=b.dataset.tag;draw();}};
      ledger.innerHTML='<div class="loading">加载信号明细…</div>';
      try {
        const files=v.years.filter(y=>y+'-12-31'>=from && y+'-01-01'<to);
        const chunks=await Promise.all(files.map(y=>unpack(prefix+v.tag+'-'+y+'.bin')));
        if (request!==ticket) return;
        const rows=chunks.flat().filter(r=>r.day>=from && r.day<to).map(r=>
          r[n] && r[n][0]>=to ? {...r,[n]:null,status:'跨段'} : r);
        records(ledger,rows,data.price_run || meta.study,n,v.cuts||[]);
      } catch(err) {if (ticket===request) ledger.textContent=err.message;}
    }
    controls.oninput=draw;
    await draw();
  }

  return { overview, sectors, selectionTools, study, tracking, candles, close };
}
