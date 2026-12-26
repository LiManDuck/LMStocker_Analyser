/* 主板研究台。明细与日 K 在用户打开时加载。 */
function mondayOf(day){
  const d=new Date(day+'T00:00:00Z');
  d.setUTCDate(d.getUTCDate()-(d.getUTCDay()+6)%7);
  return d.toISOString().slice(0,10);
}

function sealFilter(select){
  return select('近期收盘涨停',[['','不限涨停记录'],['5','近 5 日有涨停'],['10','近 10 日有涨停']],'');
}

// 仅影响选股视图。按代码和信号日匹配收盘板，原始快照、排名和研究样本不变。
function createRallyView(onChange) {
  let exclude=true;
  const sealed=(meta,day,code)=>meta.sealed_by_day?.[day]?.includes(code)===true;
  const visible=(meta,day,code)=>meta.name!=='volume_rally'||!exclude||!sealed(meta,day,code);
  function badge(meta,day,code){
    return meta?.name==='volume_rally'&&sealed(meta,day,code)?'<span class="rally-sealed">涨停</span>':'';
  }
  function count(meta){
    const n=meta.selection_count;
    if(meta.name!=='volume_rally'||!exclude||n==null)return n;
    return Math.max(0,n-(meta.sealed_by_day?.[meta.selection_date]?.length||0));
  }
  function tracking(meta,data){
    if(meta.name!=='volume_rally'||!exclude)return data;
    const counts=new Map();
    const rows=data.rows.filter(r=>visible(meta,r.day,r.code));
    for(const r of rows){
      const key=r.day+'@'+r.kind;
      counts.set(key,(counts.get(key)||0)+1);
    }
    const frames=data.frames.map(f=>({...f,count:counts.get(f.day+'@'+f.kind)||0}));
    return {...data,rows,frames};
  }
  function changes(meta,codes){
    if(meta.name!=='volume_rally'||!exclude)return codes;
    return codes.map(c=>({...c,hits:Object.fromEntries(Object.entries(c.hits)
      .filter(([day])=>visible(meta,day,c.code)))}))
      .filter(c=>Object.keys(c.hits).length)
      .sort((a,b)=>Object.keys(b.hits).length-Object.keys(a.hits).length||a.code.localeCompare(b.code));
  }
  function control(meta,host,redraw){
    if(meta.name!=='volume_rally')return;
    const bar=document.createElement('div');
    bar.className='toolbar rally-filter';
    const label=document.createElement('label'),box=document.createElement('input');
    box.type='checkbox';
    box.checked=exclude;
    label.append(box,'去除涨停板');
    const note=document.createElement('span');
    note.className='toolbar-note';
    note.textContent='按信号日收盘封板判定，盘中触板后打开的保留。筛选保留原排名。';
    bar.append(label,note);
    host.append(bar);
    box.onchange=()=>{
      exclude=box.checked;
      onChange();
      redraw();
    };
  }
  return {visible,badge,count,tracking,changes,control};
}

function createDesk({ $, renderNav, ensureChart, computeMA, esc, num, pct, cls, fetchJson, head, tabs, expandChart, activeName }) {
  const fmt = v => v == null ? '—' : num(v);
  const pc = v => v == null ? '—' : '<span class="' + cls(v) + '">' + pct(v) + '</span>';
  // 百分比先用胜场和样本数算至基点，避免摘要的三位小数再次舍入。
  const winPct=(wins,n)=>Math.floor((20000*wins+n)/(2*n))/100;
  const rate=g=>g?.n && Number.isInteger(g.wins)?winPct(g.wins,g.n):g?.win;
  const tags = {daily:'收盘', auction_live:'竞价', replay:'回放', frozen:'研究回放', legacy:'旧版'};
  const years = {train:'训练', validation:'验证', test:'2026 复查', all:'全期', early:'早期复核'};
  const cached = new Map();

  const loading=new Map();
  async function unpack(url) {
    if(cached.has(url))return cached.get(url);
    if(loading.has(url))return loading.get(url);
    const task=(async()=>{
      for(let attempt=0;attempt<2;attempt++){
        const controller=new AbortController();
        const timer=setTimeout(()=>controller.abort(),20000);
        try {
          const r=await fetch(url,{signal:controller.signal,cache:attempt?'reload':'default'});
          if(!r.ok)throw Error('行情或信号分片不可用');
          const data=await new Response(r.body.pipeThrough(new DecompressionStream('gzip'))).json();
          if(cached.size>=5)cached.delete(cached.keys().next().value);
          cached.set(url,data);
          return data;
        } catch(err){
          if(attempt)throw Error('行情或信号加载失败，请稍后重试');
        } finally {clearTimeout(timer);}
      }
    })();
    loading.set(url,task);
    try{return await task;}finally{loading.delete(url);}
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

  const panorama=createPanorama({$,make,select,search,table,tr,metric,esc,num,pc,unpack,inspect,ensureChart});
  const rally=createRallyView(renderNav);
  const panels=createReview({rally,panorama,make,select,search,table,tr,metric,menuLink,pc,fmt,num,pct,esc,tags,winPct,fetchJson,unpack,routeHeader,inspect});

  const evidence=createEvidence({make,select,table,tr,esc,num,pc,ensureChart});
  const tiger=createTiger({$,pc,evidence,make,select,search,table,tr,metric,esc,num,fmt,fetchJson,unpack,routeHeader,inspect});
  function overview(site) {
    const root = make('section','overview');
    root.innerHTML = '<div class="page-head"><div><h1>策略对照</h1><div class="sub">沪深主板 · 日线截至 ' + esc(site.data_date) + ' · 2026 年复查段</div></div></div>';
    panels.directory(root,site);
    if(site.tiger)tiger.overview(root,site.tiger);
    const list = site.strategies.filter(s => s.research && !s.reference && !s.research.short);
    for(const s of site.strategies.filter(s=>s.research?.short)){
      const a=s.research;
      root.append(make('div','panel','<div class="chart-title">小票分时 · 信号后三日触板率</div>'+
        table(['策略','版本','榜首触板','前三触板','前三封板','前三有效日','可卖期触板','退出胜率','净收益中位数'],
          [tr([menuLink(s.name,s.display,'study'),esc(a.tag),pc(a.first.hit),pc(a.top.hit),pc(a.top.seal),
               a.top.days,pc(a.top.after),pc(a.top.win),pc(a.top.median)])])));
    }
    root.append(make('p','caption','先按原始得分取榜首和前三，停牌或开盘近涨停不补位。逐笔统计扣费后正收益占比，观察至参考开盘后第 5 个交易日收盘。'));
    root.append(make('div','panel',table(['策略','最新选股','研究版本','有效日','榜首胜率','前三胜率','前三中位数','前三下十分位','复查结论','复盘'],
      list.map(s => {
        const {top,first,tag} = s.research;
        // 盘前快照的日期可能晚于最新完整日线，单列日期，不借用日线研究版本。
        const auction=s.source==='auction_live' && s.selection_date && s.selection_date>=site.data_date;
        const latest=auction ? menuLink(s.name,s.selection_date+' 竞价 '+s.selection_count+' 只')
          : s.selection_date===site.data_date ? rally.count(s) : '未更新';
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
    panels.rotation(root,d.rotation);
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
    const type=select('分类',[['上位概念','上位概念'],['行业','行业'],['板块','细分概念']],'上位概念');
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

  function waveSummary(stock,mode) {
    const v=stock.values;
    if(!v?.wave_days)return stock.detail;
    const daily=Object.entries(v.wave_days).sort(([a],[b])=>a.localeCompare(b));
    const waves=(mode==='day'?daily.slice(-1):daily).flatMap(([d,list])=>list
      .filter(w=>!w.rejected.length).map(w=>({...w,date:d}))).sort((a,b)=>b.score-a.score);
    const best=waves[0];
    if(!best)return stock.detail;
    return (mode==='day'?'今日':'三日')+waves.length+' 波 · 最强 '+best.date.slice(5)+' '+best.end.slice(0,2)+':'+best.end.slice(2)+
      ' · '+fmt(best.score)+' 分 · +'+fmt(best.gain)+'% · 整段量 '+fmt(best.ratio)+' 倍 · 波后回吐 '+fmt(100*best.after)+'% · 换手 '+fmt(v.turnover)+'%';
  }

  function selectionTools(main, stocks, data, show, meta) {
    if(data.strategy==='offensive_intraday'&&stocks.some(s=>s.day_rank||s.rolling_rank)){
      const bar=make('div','toolbar'),inner=make('div');
      const seals=sealFilter(select);
      main.append(bar,inner);
      function choose(mode){
        const other=mode==='rolling'?'day':'rolling';
        const eligible=stocks.filter(s=>!seals.value||s.values['board_'+seals.value]>0);
        const subset=eligible.filter(s=>s[mode+'_rank']).map(s=>({...s,score:s[mode+'_score'],rank:s[mode+'_rank'],
          rankingTag:data.version?.split('+')[mode==='day'?0:1],
          detail:(s[other+'_rank']?'另一榜第 '+s[other+'_rank']+' · ':'')+waveSummary(s,mode)})).sort((a,b)=>a.rank-b.rank);
        bar.replaceChildren();
        const [one,three]=(data.version||'T10+T11').split('+');
        for(const [key,label] of [['day','当天进攻强度 · '+one],['rolling','近三日强度 · '+three]]){
          const b=make('button','btn'+(key===mode?' chosen':''),label+'　'+eligible.filter(s=>s[key+'_rank']).length+' 只');
          b.setAttribute('aria-pressed',String(key===mode));b.onclick=()=>choose(key);bar.append(b);
        }
        bar.append(seals);
        seals.onchange=()=>choose(mode);
        inner.replaceChildren(make('p','caption','近 5 / 10 日均排除信号日，只认收盘涨停。筛选保留原榜名次。'),make('p','caption',one.startsWith('W')?
          (mode==='day'?'同一时段 6–30 分钟内出现两波有效拉升，日强度至少 50 分。日强度占 90%，低换手最多加 10 分。':
          '三天中至少一天满足双波及强度要求，按三天日强度均值排序。无有效波记 0，缺日或有封板不纳入。'):
          mode==='day'?'只按信号日评分。日强度 35%、双脉冲 25 分、频率 20 分、留存与低换手各 10 分。':
          '近三个交易日的原始强度取均值，至少一天符合双脉冲条件。零脉冲日记 0，缺分钟或三日有封板不纳入。'));
        if(!subset.length){
          inner.append(make('p','note','当前条件没有入选股票。'));show([]);return;
        }
        selectionTools(inner,subset,{...data,strategy:'pulse_list',themes:[]},show);
      }
      choose(stocks.some(s=>s.day_rank)?'day':'rolling');
      return;
    }
    const row=make('div','toolbar picks');
    const query=search('股票代码、名称或板块');
    const sort=select('排序', [['rank','强度排名'],['code','股票代码'],['industry','所属行业']], 'rank');
    const label=kind=>kind==='板块'?'细分概念':kind;
    const theme=select('所属板块',[],'');
    const count=make('span','toolbar-note');
    const small=['offensive_intraday','pulse_list'].includes(data.strategy) && stocks.some(s=>s.values?.turnover!=null);
    const turn=select('换手上限',[['100','全部换手'],['5','换手 ≤ 5%'],['8','换手 ≤ 8%']],'100');
    row.append(query,sort,theme,...(small?[turn]:[]),count);
    const summary=make('div','selection-themes');
    let eligible=stocks;
    if(meta?.name==='volume_rally')rally.control(meta,main,refresh);
    main.append(row,summary);
    function refresh(){
      eligible=meta?.name==='volume_rally'?stocks.filter(s=>rally.visible(meta,data.scan_date,s.code)):stocks;
      // 过滤后各板块占比的分母变了，不能复用全名单的倍数。
      const themes=selectionThemes(eligible,eligible.length===stocks.length?data.themes:[]);
      const before=theme.value;
      theme.replaceChildren(new Option('全部板块',''));
      for(const t of themes)theme.add(new Option(label(t.kind)+' · '+t.name+' ('+t.count+')',t.id));
      if(themes.some(t=>t.id===before))theme.value=before;
      summary.replaceChildren();
      const repeated=themes.filter(t=>t.count>1);
      for(const kind of ['上位概念','行业','板块']) {
        const top=repeated.filter(t=>t.kind===kind && (!t.members || t.members>=5))
          .sort((a,b)=>(b.lift||0)-(a.lift||0)||b.count-a.count).slice(0,6);
        if(!top.length) continue;
        const chips=make('div','chips');
        chips.append(make('b','chip-caption',label(kind)));
        for (const t of top) {
          const stats=t.members ? t.count+' / '+t.members+' · '+num(t.lift)+' 倍' : t.count+' 只';
          const button=make('button','chip',esc(t.name)+' <strong>'+stats+'</strong>');
          button.onclick=()=>{theme.value=theme.value===t.id ? '' : t.id; draw();};
          chips.append(button);
        }
        summary.append(chips);
      }
      if (repeated.some(t=>t.lift)) {
        summary.append(make('p','caption','入选数 / 同板块可比股票数。倍数为入选股中该板块占比与扫描池中占比之比，只用有标签的股票。小板块易出现高倍数。'));
      }
      draw();
    }
    function draw() {
      const term=query.value.trim().toLowerCase();
      const shown=eligible.filter(s=>{
        const groups=stockTags(s),fields=groups.flatMap(([,names])=>names);
        return (!small||s.values.turnover<=Number(turn.value)) && (!theme.value || groups.some(([k,names])=>names.some(n=>k+'|'+n===theme.value))) &&
          [s.code,s.name,...fields].join(' ').toLowerCase().includes(term);
      });
      if (sort.value!=='rank') shown.sort((a,b)=>String(a[sort.value]||'').localeCompare(String(b[sort.value]||''),'zh'));
      count.textContent=shown.length+' / '+eligible.length+' 只'+
        (eligible.length<stocks.length?' · 已去除 '+(stocks.length-eligible.length)+' 只涨停股':'');
      show(shown);
    }
    row.oninput=draw;
    refresh();
  }


  async function candles(row, run) {
    const base=run ? 'data/studies/'+run : 'data/quotes';
    const relative=strategyNeedsBenchmark(activeName());
    const [quotes,benchmark]=await Promise.all([
      unpack(base+(run?'/quotes/':'/')+row.code+'.bin'),
      relative?fetchJson(base+'/index.json',AbortSignal.timeout(12000)).catch(()=>null):undefined
    ]);
    const k=run ? Object.fromEntries(['dates','open','high','low','close','volume'].map((key,i)=>[key,quotes[i]])) : quotes;
    const date=row.day||row.signal_date;
    if(run) {
      // 回测价格在样本段结束处截断，防止展开全图看到下一段的行情。
      const cutoff=k.dates.findIndex(d=>d>=row.until);
      if(cutoff>=0)for(const key of Object.keys(k))k[key]=k[key].slice(0,cutoff);
    }
    const i=k.dates.indexOf(date);
    if (i<0) throw Error('当前行情未覆盖此信号日');
    return expandChart({...row,kline:k}, {benchmark},'selection');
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
      if(!run&&!row.panorama) row=await panels.restore(activeName(),row);
      if(token!==modalId)return;
      const chart=row.source==='auction_live'&&row.kline&&row.signal_close==null?
        expandChart(row,{},'selection'):await candles(row,run);
      if(token!==modalId) return;
      body.replaceChildren(chart);
      if (row.values && !/^([JE])[123]$/.test(row.version)) {
        const v=row.values;
        const fields={last_force:'末日强度',prev_force:'昨日强度',float_cap:'流通市值（亿）',turnover:'换手 %',
          relative:'相对换手',warm5:'前置 5 日量倍数',warm15:'前置 15 日量倍数',last_cnt:'末日次数',prev_cnt:'昨日次数',
          attack_gain:'拉升 %',attack_slope:'斜率 %/分',index_drop:'指数跌幅 %',attack_excess:'超额 %',
          resist:'抗跌',attack:'横盘进攻',follow:'上涨跟随',resist_n:'下跌样本',attack_n:'横盘样本',follow_n:'上涨样本',
          shape_score:'原始强度',r5:'近 5 日涨幅 %',r20:'近 20 日涨幅 %',r60:'近 60 日涨幅 %',sigma20:'20 日波动 %',
          vol20:'20 日量比',rps120:'RPS120',rps250:'RPS250',max_drawdown_20d:'20 日回撤 %',ma20_gap:'均线乖离 %',
          vol_ratio:'量比',bottom_pos:'首板位置',sustain_ratio:'维持倍数',open_up_pct:'高开 %',cnt:v.wave_days?'有效波数':'脉冲数',
          max_zf:'最大拉升 %',pullback:v.wave_days?'当日最大确认期回吐 %':'回落 %',avg_excess_pct:'平均超额 %',break_pct:'破位 %',interval:'间隔日'};
        const list=Object.entries(fields).filter(([k])=>typeof v[k]==='number')
          .map(([k,label])=>'<span>'+label+' <b>'+num(v[k],k.endsWith('_n')?0:2)+'</b></span>');
        body.append(make('div','attributes',list.join('')));
        if (v.detail) body.append(make('p','caption',esc(v.detail)));
      }
    } catch(err){ if(token===modalId) body.textContent=err.message; }
  }

  function records(host, rows, run, horizon='5',cuts=[],dynamic=false,meta=null) {
    const searchBox=search('代码、名称或信号日期');
    const order=select('明细排序',[['day','最近信号'],['score','高分优先'],['worst','跌幅最大'],['best','涨幅最大']],run?'score':'day');
    const scope=select('筛选范围',run ? [['all','所有命中'],['first','每日榜首'],['top','每日前三'],['loss','前三名亏损'],['pending','未到期或无报价']] :
      [['all','所有来源'],['first','每日榜首'],['top','每日前三'],['frozen','研究回放'],['daily','收盘记录'],['auction_live','竞价'],['replay','回放'],['legacy','旧版']],'all');
    const band=select('评分档位',[['all','全部分数段'],...[5,4,3,2,1].map(g=>['g'+g,'档 '+g+(g===5?' · 最高':'')])],'all');
    const bar=make('div','toolbar'), body=make('div'), pager=make('div','toolbar pager');
    const sample=make('p','caption ledger-stats');
    sample.setAttribute('aria-live','polite');
    bar.append(searchBox,order,scope);
    if(run && cuts.length) bar.append(band);
    const version=select('跟踪版本',[['','每天主记录'],...Array.from(new Set(rows.map(r=>r.version)),v=>[v,v])],'');
    const unique=fn=>Array.from(new Set(rows.map(r=>fn(r.day)))).sort().reverse();
    const month=select('信号月份',[['','全部月份'],...(!run?unique(d=>d.slice(0,7)).map(m=>[m,m]):[])],'');
    const week=select('信号周',[['','全部周']],'');
    const initWeeks=()=>{
      week.replaceChildren(new Option('全部周',''));
      const dates=rows.map(r=>r.day).filter(d=>d.startsWith(month.value));
      for(const monday of Array.from(new Set(dates.map(mondayOf))).sort().reverse()){
        const sunday=new Date(monday+'T00:00:00Z');sunday.setUTCDate(sunday.getUTCDate()+6);
        week.add(new Option(monday+' 至 '+sunday.toISOString().slice(0,10),monday));
      }
    };
    const dual=!run&&rows.some(r=>r.rolling_rank||r.day_rank);
    const board=select('后续走势分时榜',[['day','当天进攻强度'],['rolling','近三日强度'],['all','所有原始记录']],'day');
    const seals=sealFilter(select);
    if(!run){
      initWeeks();
      month.oninput=initWeeks;
      bar.append(month,week,...(dual?[board,seals]:[]),version);
    }
    host.replaceChildren();
    if(meta)rally.control(meta,host,()=>{page=0;draw();});
    host.append(bar,sample,body,pager);
    const grade=r=>1+cuts.filter(x=>r.score>x).length;
    const value=r=>run ? r[horizon]?.[1] : r.latest;
    const same=rows.some(r=>r.session!=null);
    const labels=run ? ['信号日','股票','当日排名','得分',same?'当天开盘':'参考开盘',...(same?['当日浮盈']:[]),'观察至','期末','超额','上冲','下探',...(dynamic?['触发日 / 原因','执行日 / 价格','动态净收益']:[]),'走势'] :
      ['信号日','股票','名次','来源','版本','得分',...(same?['当天开盘','当日浮盈']:[]),'更新至','最新收盘','截至该日','1 日','3 日','5 日','10 日','20 日','走势'];
    let page=0;
    function draw() {
      const term=searchBox.value.trim().toLowerCase();
      const selectedRows=dual&&board.value!=='all'?rows.filter(r=>r[board.value+'_rank'])
        .map(r=>({...r,rank:r[board.value+'_rank'],score:r[board.value+'_score']}))
        .sort((a,b)=>b.day.localeCompare(a.day)||a.rank-b.rank):rows;
      const shown=selectedRows.filter(r=>{
        if(meta&&!rally.visible(meta,r.day,r.code))return false;
        if(dual&&seals.value&&!r['board_'+seals.value])return false;
        if(!run&&(!r.day.startsWith(month.value)||week.value&&mondayOf(r.day)!==week.value))return false;
        if(!run && (version.value?r.version!==version.value:r.primary===false))return false;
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
      if (!run)sample.innerHTML='<div class="cards">'+panels.stats(shown)+'</div>';
      if (order.value==='score') shown.sort((a,b)=>b.score-a.score);
      if (['best','worst'].includes(order.value)) {
        const sign=order.value==='best'?-1:1;
        shown.sort((a,b)=>(value(a)==null)-(value(b)==null)||sign*(value(a)-value(b)));
      }
      const selected=shown.slice(page*30,page*30+30);
      body.innerHTML=table(labels,selected.map((r,i)=>{
        const whole=[run?esc(r.day):menuLink(activeName(),r.day,'history/'+r.day),'<b>'+esc(r.name)+'</b> <small>'+esc(r.code)+'</small>'+rally.badge(meta,r.day,r.code)];
        const item=r[horizon];
        const button='<button class="btn" data-row="'+i+'">K 线</button>';
        return run ? tr([...whole,r.rank,fmt(r.score)+(cuts.length?' · 档 '+grade(r):''),r.start?fmt(r.price):esc(r.status),...(same?[pc(r.session)]:[]),esc(item?.[0] || r.status),
          ...[1,2,3,4].map(k=>pc(item?.[k])),...(dynamic?(r.exit?
          [esc(r.exit.trigger+' '+r.exit.clock+' '+r.exit.reason),esc(r.exit.date)+' / '+fmt(r.exit.price)+(r.exit.delayed?' · 延后':''),pc(r.exit.net)]:
          ['—','—','—']):[]),button]) :
          tr([...whole,r.rank,tags[r.source]||'历史',esc(r.version),fmt(r.score),...(same?[fmt(r.signal_open),pc(r.session)]:[]),esc(r.as_of||'—'),fmt(r.current_close),...['latest',1,3,5,10,20].map(k=>pc(r[k])),button]);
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
    root.append(make('p','caption','按信号日'+(meta.name==='weak_to_strong'?'开盘':'收盘')+'至各交易日收盘计算，未扣成本。最近刷新 '+esc(data.day)+'，默认更新最近一个月的信号，更早记录保留各自的截止日。按信号日期筛选，周一至周日，月份与周取交集。缺失或未到期显示 —。回放表示事后重算。'));
    const panel=make('div','panel ledger');
    root.append(panel);
    records(panel,data.rows,null,'5',[],false,meta);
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
      '。逐笔区间未校正同日相关。'+(v.fixed_cuts?'按预设强度边界分档，同分不拆，5 档最高。':cuts.length?'按训练期 20%、40%、60%、80% 分位固定边界。同分不拆档，5 档最高，留空表示无样本。':'训练期无可用分数，暂不划档。')+'</p></div>';
  }

  const paramLabel={
    rules:'单波条件',minutes:'拉升分钟数',pre_minutes:'波前量能窗口',pre_minimum:'最少基准分钟数',candidate_pct:'候选涨幅 %',
    confirm_minutes:'确认分钟数',gain_min:'单波涨幅下限 %',volume_min:'整段量比下限',up_share_min:'上涨分钟量占比下限',
    inner_max:'波内回撤上限',end_max:'段末回吐上限',after_max:'确认期回吐上限',spacing:'两波最短间隔',
    gain_full:'涨幅满分 %',volume_full:'量比满分',count_full:'满分波数',quality_weight:'单波均分权重',
    day_weight:'日强度权重',turn_scale:'换手奖励归零 %',wave_weights:'单波各项分值',
    pattern:'形态',cap:'流通市值上限（亿）',warm_days:'前置放量天数',min_warm:'启用放量时的倍数下限',
    turn_max:'换手上限 %',relative_max:'相对换手上限',retain:'末次脉冲保留',turnover_score:'低换手加分',
    window_days:'观察日数',window:'窗口',lookback:'回看天数',min_pulses:'窗口最少脉冲',min_last_pulses:'末日最少脉冲',
    min_active_days:'最少进攻天数',last_weight:'末日权重',close_retention:'收盘保留比例',strict_clock:'缺分钟重置',
    pulse_min_pct:'脉冲涨幅下限 %',pulse_lookback:'脉冲回看分钟',pulse_vol_mult:'脉冲量倍数',period:'分钟周期',
    require_trend_up:'末价高于首价',price_max:'收盘价上限',exclude_limitup_in_window:'窗口排除涨停',
    drop:'指数跌幅下限 %',acceleration:'加速度差下限 %/分',max_loss:'同步跌幅上限 %',drawdown:'起涨前最大下探 %',
    max_early_gain:'抢跑上限 %',rise:'拉升下限 %',slope:'斜率下限 %/分',excess:'超额下限 %',delay:'最多等候分钟',
    volume_ratio:'拉升量倍数下限',exclude_coal:'剔除煤炭',style:'排序',cooldown:'冷却间隔',min_count:'状态最少天数',
    threshold:'综合分下限',floor:'单项下限',limit_up_pct_main:'主板涨停识别 %',min_interval_days:'最短间隔',
    max_interval_days:'最长间隔',retest_volume_mult:'B/A 量比下限',break_tolerance_pct:'破位容差 %',
    sideways_range_pct:'整理振幅上限 %',count_close_only:'只按收盘计数',confirm_breakout:'缩量与突破确认',
    min_avg_turnover:'日均成交额下限',first_change_pct:'A 涨幅 %',second_change_pct:'B 涨幅 %',
    volume_mult:'放量倍数',volume_avg_days:'均量天数',washout_min_drawdown_pct:'洗盘回撤 %',
    box60_min:'60 日箱宽下限 %',box120_min:'120 日箱宽下限 %',median_range_min:'20 日振幅中位下限 %',
    rally_days_min:'20 日强涨日数下限',rally_pct:'强涨涨幅下限 %',sigma20_max:'20 日波动率上限 %',
    activity_weight:'活跃分权重',box60:'60 日箱宽 %',box120:'120 日箱宽 %',median_range20:'20 日振幅中位 %',
    rally_days20:'20 日强涨日数',cool_score:'R2a 原分',sigma20:'20 日波动率 %',
    bottom_pos_max:'底部位置上限',min_days_after:'首板后最少日数',vol_mult:'首板量倍数',vol_sustain:'维持量倍数',
    signal_threshold:'信号门槛',regime_threshold_pct:'状态界限 %',max_drawdown_20d:'20 日回撤上限',
    rps_sum_min:'RPS 和下限',win1_days:'短窗天数',win1_min:'短窗板数',win2_days:'长窗天数',win2_min:'长窗板数',
    peak_multiple:'30 日天量倍数',low_max_pct:'底部距离上限 %',min_angle:'分钟角度下限',scale_pct:'每分钟单位涨幅 %',
    seal_days:'前期收盘涨停窗口（0 关闭）',board_5:'近 5 日板数',board_10:'近 10 日板数',pair_minutes:'双脉冲间隔上限',pair_gain:'每次涨幅下限 %',force_floor:'日强度下限',min_attacks:'脉冲次数下限',
    rise:'拉升幅度下限 %',max_loss:'同步跌幅上限 %',volume_mode:'量口径',open_up_pct:'高开下限 %',vol_ratio:'量比下限',vol_avg_days:'量均值天数',
    require_green_y:'昨日收阴',exclude_yiziban:'剔除一字板',min_history_days:'最短历史天数'
  };
  function ranking(meta,v) {
    const tiger=meta.name.startsWith('tiger'), weak=meta.name==='weak_to_strong';
    const cap={railroad_strategy:35,market_regime_strategy:20,conditional_strength:10}[meta.name]||25;
    if (v.style==='rank') {
      const base='P1 按形态 35、20 日波动率 30、近 5 日涨幅 20、20 日涨幅 15 分重排。'+
        (tiger?'短涨幅扣除 B 日涨幅。':weak?'收盘特征用昨日数据。':'');
      return base+({
        P2:'保留波动率 ≤ '+(tiger?'4.5':'3')+'%、短涨幅 ≤ 6%、20 日涨幅 ≤ 25%。',
        P3:'指数不低于 MA20。P1 占 80%，量比接近 '+(tiger?'1.5':'0.8')+' 占 20%。',
        P4:'基础归一分占 60%，P1 占 40%。',
        P5:'先按 P4 混合。振幅超过前 20 日中位数 1.5 倍且收盘位置低于 25% 则淘汰。P4 占 70%，下行波动占 30%。'
      }[v.tag]||'');
    }
    if (['active','balanced'].includes(v.style)) {
      const x=v.config;
      return '箱宽（最高 / 最低 − 1）60 日 ≥ '+x.box60_min+'%，120 日 ≥ '+x.box120_min+'%。'+
        '最近 20 日均有成交，振幅中位 ≥ '+x.median_range_min+'%，收涨 ≥ '+x.rally_pct+'% 至少 '+x.rally_days_min+' 日。'+
        (x.sigma20_max!=null?'收盘涨跌幅标准差 ≤ '+x.sigma20_max+'%。':'')+
        '基础排序按 R2a。'+ranking(meta,{style:'cool'})+(x.activity_weight?'另混入 '+num(x.activity_weight*100,0)+'% 活跃分。':'');
    }
    if (['cool','reset'].includes(v.style)) {
      return '20 日涨幅 ≤ '+cap+'%，60 日涨幅 ≤ '+(cap===35?'100':'60')+'%，'+(tiger?'B/A 量比 ≤ 2.5':'量比 ≤ 2')+
        '。形态、20 日涨幅、量比、5 日涨幅与波动分别占 25、25、20、15、15 分。'+
        (weak?'高开 ≤ 5%，近十日 ≤ 3 板。':'')+
        (v.style==='reset'?(tiger?'另限 5 日涨幅 ≤ 15%，量比 ≤ 2。':'另限 5 日涨幅 ≤ 6%，量比 ≤ 1.1。'):'');
    }
    return ({
      support:'缩量 35、支撑 25、收盘位置 20、20 日涨幅 20 分。',
      rail:'高于 MA20 不超过 15%。RPS 40、贴线 35、回撤 25 分。',
      moderate:'20 日涨幅 ≤ 25%。原始强度 40、20 日涨幅 35、5 日涨幅 25 分。',
      base:'整理后半段低点必须抬高。低点抬升 35、维持量 30、底部位置 35 分。',
      gap:'高开 ≤ 4%，近十日 ≤ 3 板。高开接近 2% 占 40 分，量比与板数各 30 分。',
      auction:'高开接近 2% 占 40 分，首笔量比与板数各 30 分。'
    })[v.style]||'';
  }
  function versionPanel(meta,data,current,note) {
    const versions=data.versions;
    const tagged=v=>({tag:v.tag,params:data.archive?.[v.tag]||{筛选:v.config,排序:{算法:v.style,去重交易日:v.cooldown}}});
    const lines=versions.map((o,i)=>{
      const family=o.tag.match(/^(W[13])[a-z]$/);
      const control=data.run?.startsWith('state-')&&/^[CV][0-9]+$/.test(o.tag)?
        (o.tag.endsWith('1')&&o.tag.length===2?'R2a':o.tag[0]+'1'):family?.[1];
      const previous=control?versions.find(x=>x.tag===control):versions[i-1];
      return '<details class="rule-version" '+(o===current?'open':'')+'><summary><b>'+esc(o.tag)+'</b>　'+note(o)+'</summary>'+
        '<p>'+esc(ranking(meta,o))+'</p>'+
        evidence.diff(previous?tagged(previous):null,tagged(o),paramLabel)+'</details>';
    });
    return '<section class="panel rules"><div class="chart-title">版本历史与参数 · '+esc(data.run)+'</div>'+
      '<p class="conditions">'+esc(meta.conditions||'')+'</p>'+
      '<p class="caption">默认对照上一行，W 系列后缀版对照 W1 或 W3。'+(data.run?.startsWith('state-')?'三态 C1、V1 对照 R2a，单因子分别对照 C1、V1。':'')+'高亮为发生变化的参数，展开可查看完整键值。'+
      (data.archive?'历史版本按冻结配置和原算法补录。':'此批次只显示原始快照字段。')+
      '相邻版本可有多处差异。'+(data.entry_rule==='same_open'?'信号当天':'信号次日')+'开盘观察，旧模拟器的持有、退出与其他板块参数不参与本页研究。</p>'+
      lines.join('')+'</section>';
  }
  function exitPanel(sample) {
    const x=sample.exit;
    if(!x) return '';
    const line=(label,g)=>tr([label,g.days,g.n,pc(g.fixed?.win),pc(g.rule?.win),pc(g.fixed?.median),pc(g.rule?.median),pc(g.rule?.tail)]);
    return '<div class="panel"><div class="chart-title">首触涨停或跌破买价 95% · 与固定 5 日配对</div>'+
      table(['组别','有效日','笔数','固定胜率','动态胜率','固定中位数','动态中位数','动态下十分位'],
        [line('榜首',x.first),line('前三',x.three),line('全部',x.all),...x.grades.map((g,i)=>line('档 '+(i+1),g))])+
      '<p class="caption">涨停 '+(x.reasons['涨停']||0)+' · 止损 '+(x.reasons['止损']||0)+' · 到期 '+(x.reasons['到期']||0)+
      ' · 延后执行 '+x.delayed+' · 满五日仍缺退出 '+x.unmatched+
      '。按普通主板昨收 ±10% 估算，跳空按开盘。买入当天触发、停牌或一字跌停，顺延至可卖日开盘。未触发按买入后第 5 日收盘。只比较同段内两项均到期的交易。</p></div>';
  }


  async function shortStudy(root,meta,data,prefix,controls,version,period) {
    const summary=make('div'),ledger=make('section','ledger panel');
    const report=make('section','panel period-report');
    const diagnostic=make('section','panel evidence');
    const pairs=make('section','panel evidence param-curves');
    root.append(controls,report,diagnostic,pairs,summary,ledger);
    let request=0;
    const market=meta.exit_benchmark?await fetchJson('data/parameters/'+meta.exit_benchmark).catch(()=>null):null;
    const ci=g=>g.ci?g.ci.map(x=>fmt(x)+'%').join(' – '):'—';
    const line=(name,g)=>tr([esc(name),g.days,g.n,g.hits,pc(g.hit),ci(g),pc(g.seal),pc(g.failed),g.timing.join(' / '),
      g.blocked,g.bought,pc(g.after),g.closed,pc(g.win),pc(g.median),pc(g.stop),g.days<30?'样本不足':'']);
    const cols=['分组','日数','笔数','触板笔数','触板率','Wilson 95%','封板率','触板未封','首触 D+1 / 2 / 3','开盘涨停','已买入','可卖期触板','已退出','净胜率','净中位数','止损占比','提示'];
    async function draw(){
      const token=++request;
      const tag=version.value,p=period.value,v=data.versions.find(x=>x.tag===tag);
      const s=v.periods[p],g=s.three,[from,to]=data.periods[p];
      const groups=s.grades.map((b,i)=>{
        const range=(i?fmt(v.cuts[i-1])+' < ':'')+'分'+(i<4?' ≤ '+fmt(v.cuts[i]):'');
        return line('档 '+(i+1)+' · '+range,b)+line('档 '+(i+1)+' · 原前三',s.front_grades[i]);
      });
      const compare=data.versions.map(o=>{
        const a=o.periods[p],b=a.three;
        return tr(['<button class="btn" data-tag="'+esc(o.tag)+'">'+esc(o.tag)+'</button>',
          '<div class="rule-brief">'+esc(o.note)+'</div>',a.signals,b.days,b.n,pc(a.first.hit),pc(b.hit),pc(b.seal),
          pc(b.after),pc(b.win),pc(b.median),pc(b.stop)],o===v?'selected':'');
      });
      summary.innerHTML='<p class="note">三日触板研究 · '+data.stocks+' 只主板历史抽样内排名 · '+esc(data.start)+' 至 '+esc(data.end)+
        '。信号后第 1–3 个交易日中，最高价触及涨停即命中。只计完整三日，收盘封住另列。样本池与当日选股覆盖不同。</p>'+
        '<div class="cards">'+metric('榜首触板率',pc(s.first.hit))+metric('前三触板率',pc(g.hit))+
        metric('前三封板率',pc(g.seal))+metric('前三触板 / 有效',g.hits+' / '+g.n)+
        metric('前三可卖期触板率',pc(g.after))+metric('前三退出净中位数',pc(g.median))+'</div>'+
        '<div class="panel"><div class="chart-title">三日触板 · '+esc(tag)+' · '+esc(v.note)+'</div>'+
        table(cols,[line('榜首',s.first),line('前三',g),line('全部',s.all)])+
        '<p class="caption">开盘涨停计入形态，模拟交易不补位。可卖期触板指已买入股票在第 2 或第 3 日触板。次日开盘买入，首触涨停或相对买价跌超 5% 退出，买入当天触发顺延。未触发在第 3 日收盘结束，往返扣 0.10%。触板未封为三日内未有一次收盘封板。</p></div>'+
        '<div class="panel"><div class="chart-title">参数版本对比 · 先看触板，再看能否兑现</div>'+
        table(['版本','条件差异','信号','前三日数','前三笔数','榜首触板','前三触板','前三封板','可卖期触板','退出胜率','净中位数','止损占比'],compare)+'</div>'+
        versionPanel(meta,data,v,o=>esc(o.note))+
        '<div class="panel"><div class="chart-title">按信号日换手率分组 · 全部候选</div>'+
        table(cols,s.turnover.map((t,i)=>line(['≤3%','3%–5%','5%–8%','>8%'][i],t)))+
        '<p class="caption">各区间含上限。换手率为成交股数除以流通股数，单凭换手无法区分吸筹与出货。</p></div>'+
        '<div class="panel"><div class="chart-title">强度分档 · 固定训练分位</div>'+table(cols,groups)+
        '<p class="caption">各档不重新排名。区间为逐笔 Wilson 95%，未校正同日相关。少于 30 个有效日仅供观察。2026 年为已查看的复查段。</p></div>'+
        '<h2>逐笔信号与三日结果</h2>';
      summary.onclick=e=>{const b=e.target.closest('[data-tag]');if(b){version.value=b.dataset.tag;draw();}};
      evidence.versionCurves(pairs,data,p,'3',paramLabel);
      diagnostic.textContent=report.textContent=ledger.textContent='加载分时信号…';
      try {
        const chunks=await Promise.all(v.years.filter(y=>y+'-12-31'>=from && y+'-01-01'<to).map(y=>unpack(prefix+tag+'-'+y+'.bin')));
        if(token!==request)return;
        const rows=chunks.flat().filter(r=>r.day>=from&&r.day<to).map(r=>r.end>=to?
          {...r,first_hit:null,seal:null,exit:null,start:null,price:null,status:'跨段'}:r);
        for(const row of rows){
          row.version=tag;row.short=true;row.until=to;row.minuteSet='sample';
          const start=market?.[row.start]?.[0],end=market?.[row.exit?.date]?.[1];
          if(row.exit&&start>0&&end>0)row.exit={...row.exit,excess:row.exit.net-100*(end/start-1)};
        }
        evidence.observed(diagnostic,rows,v,'3',true,paramLabel);
        panels.report(report,meta,rows,data.price_run||data.run,tag,'3',true);
        const box=search('股票、日期或代码'), scope=select('筛选范围',[['all','所有信号'],['top','原前三'],['first','原榜首'],['hit','三日触板'],['miss','未触板']],'all');
        const band=select('评分档位',[['all','全部档位'],...[5,4,3,2,1].map(i=>[String(i),'档 '+i])],'all');
        const bar=make('div','toolbar'),body=make('div'),pager=make('div','toolbar pager');
        bar.append(box,scope,band);
        ledger.replaceChildren(bar,body,pager);
        let page=0;
        const grade=r=>1+v.cuts.filter(x=>r.score>x).length;
        const day=x=>x?'D+'+x:(x===0?'未命中':'—');
        function show(){
          const hits=rows.filter(r=>(r.day+r.name+r.code).includes(box.value.trim())&&
            (band.value==='all'||grade(r)===Number(band.value))&&
            ({all:true,first:r.rank===1,top:r.rank<=3,hit:r.first_hit>0,miss:r.first_hit===0})[scope.value]);
          const visible=hits.slice(page*30,page*30+30);
          body.innerHTML=table(['日期','名称 / 代码','排名','强度 / 档',v.tag.startsWith('W')?'三日有效波数':'三日脉冲数','昨日 → 今日强度','换手','流通亿','首次触板','首次封板','次日开盘','退出 / 价格','净收益','走势'],
            visible.map((r,i)=>{
              const a=r.values;
              return tr([esc(r.day),esc(r.name)+' '+esc(r.code),r.rank,fmt(r.score)+' / '+grade(r),
                [a.prior_cnt,a.prev_cnt,a.last_cnt].join(' / '),fmt(a.prev_force)+' → '+fmt(a.last_force),fmt(r.turnover)+'%',fmt(r.cap),
                day(r.first_hit),day(r.seal),fmt(r.price),r.exit?esc(r.exit.date+' '+r.exit.reason+(r.exit.delayed?' 延后':''))+' / '+fmt(r.exit.price):esc(r.status),
                pc(r.exit?.net),'<button class="btn" data-row="'+i+'">K 线</button>']);
            }));
          body.onclick=e=>{const btn=e.target.closest('[data-row]');if(btn)inspect(visible[btn.dataset.row],data.price_run||data.run);};
          const prev=make('button','btn','上一页'),next=make('button','btn','下一页');
          prev.disabled=!page; next.disabled=(page+1)*30>=hits.length;
          prev.onclick=()=>{page--;show();};next.onclick=()=>{page++;show();};
          pager.replaceChildren(make('span','caption',hits.length+' 条 · 第 '+(page+1)+' 页'),prev,next);
        }
        bar.oninput=()=>{page=0;show();};show();
      } catch(e) {if(token===request)diagnostic.textContent=report.textContent=ledger.textContent=e.message;}
    }
    controls.oninput=draw;
    await draw();
  }

  async function study(meta,run=meta.study) {
    const legacy=meta.family==='tiger'&&run!==meta.study;
    const root=routeHeader(meta,legacy?'legacy':'study');
    if(meta.name==='volume_rally')root.append(make('p','note','本页使用各版本完整的原始信号与排名，包含收盘涨停股。去除涨停板选项仅用于查看选股和跟踪结果。'));
    if(legacy){
      meta={...meta,conditions:'旧版固定观察期实验，旧参数仅适用于当前归档。'};
      root.append(make('p','note','旧版归档 · 固定期回测，不计入 Tiger 60 日分布统计。'));
    }
    const prefix='data/studies/'+run+'/'+meta.name+'/';
    const [data,archive]=await Promise.all([fetchJson(prefix+'summary.json'),
      meta.batches?.includes(run)?fetchJson('data/parameters/'+meta.name+'.json').catch(()=>null):null]);
    data.archive=archive?.[run];
    if(meta.sample_study && run!==meta.sample_study && data.minute_source && !data.pulse_short){
      const training=await fetchJson('data/studies/'+meta.sample_study+'/'+meta.name+'/summary.json').catch(()=>null);
      for(const v of data.versions){
        const match=training?.versions.find(t=>t.tag===v.tag && t.cuts?.length && t.style===v.style &&
          JSON.stringify(t.config)===JSON.stringify(v.config));
        if(match&&!v.cuts?.length&&!v.bounds?.length)v.previewCuts=match.cuts;
      }
    }
    if(!root.isConnected)return;
    const controls=make('div','toolbar');
    const current=run===meta.study?meta.research?.tag:null;
    const title=v=>v.tag+(['W3','T11'].includes(v.tag)?' · 近三日':['W1','T10'].includes(v.tag)?' · 当天':v.tag===current?' · 主版本':v.tag===data.selected?' · 研究选择':'');
    const version=select('参数版本',data.versions.map(v=>[v.tag,title(v)]),data.versions.some(v=>v.tag===current)?current:data.selected);
    const period=select('样本期',Object.entries(years).filter(([k])=>k!=='early'||data.extended),'test');
    if(!data.entry_rule&&meta.name==='weak_to_strong')data.entry_rule='same_open';
    const same=data.entry_rule==='same_open';
    const horizon=select('观察期',[1,3,5,10,20].map(n=>[n,n+' 日']),same?'1':'5');
    const history=meta.batches||[];
    if(history.length>1&&!meta.sample_study){
      const primary=legacy?meta.archive_study:meta.study;
      const studyRun=select('研究批次',history.map(r=>[r,r+(primary===r?' · 当前':' · 归档')]),run);
      studyRun.oninput=ev=>{
        ev.stopPropagation();
        study(meta,studyRun.value).catch(err=>{if(root.isConnected)root.textContent=err.message;});
      };
      controls.append(studyRun);
    }
    if(meta.sample_study) {
      const choices=meta.recent_study?
        [[meta.study,'小票三日触板 · 历史抽样'],[meta.recent_study,'旧版对照 · 近期主板'],[meta.sample_study,'旧版对照 · 历史抽样']]:
        [[meta.study,'近期主板 · 真实指数'],[meta.sample_study,'历史抽样 · ETF 代理']];
      for(const id of history)if(!choices.some(([x])=>x===id))choices.push([id,id+' · 归档']);
      const sample=select('数据样本',choices,run);
      sample.oninput=e=>{
        e.stopPropagation();
        study(meta,sample.value).catch(err=>{ $('main').textContent=err.message; });
      };
      controls.append(sample);
    }
    if (data.pulse_short) {
      controls.append(version,period);
      return shortStudy(root,meta,data,prefix,controls,version,period);
    }
    controls.append(version,period,horizon);
    const summary=make('div'), ledger=make('div','ledger panel');
    const report=make('section','panel period-report');
    const diagnostic=make('section','panel evidence');
    const pairs=make('section','panel evidence param-curves');
    root.append(controls,report,diagnostic,pairs,summary,ledger);
    if(same&&run===meta.study){
      const actual=make('section','panel auction-snapshots');
      controls.after(actual);
      const tracking=await fetchJson('data/weak_to_strong/tracking.json');
      const live=tracking.rows.filter(r=>r.source==='auction_live');
      actual.innerHTML='<div class="chart-title">竞价原始选股 · 当日开盘买入</div>'+
        '<p class="caption">按实际保存的竞价名单回看，不与下方首笔代理合并。当日浮盈为收盘 ÷ 开盘 − 1，次日起可卖，按期收益另扣 '+num(data.cost)+'% 往返费用。</p>'+
        table(['信号日','股票','开盘价','收盘价','当天浮盈','第 1 日净收益','第 3 日净收益','第 5 日净收益'],live.map(r=>
          tr([menuLink(meta.name,r.day,'history/'+r.day),esc(r.name)+' '+esc(r.code),fmt(r.signal_open),fmt(r.signal_close),
            pc(r.session),...[1,3,5].map(i=>pc(r[i]==null?null:r[i]-data.cost))])),'暂无盘前快照');
    }
    let request=0;
    async function draw() {
      const ticket=++request;
      const v=data.versions.find(x=>x.tag===version.value);
      const p=period.value, n=horizon.value, sample=v.periods[p];
      const [from,to]=data.periods[p];
      const visible=sample.horizons[n], top=sample.top[n];
      const opening=meta.name==='weak_to_strong';
      const note=o=>esc(o.note.replace('当日量比',opening?'昨日量比':meta.name.startsWith('tiger')?'B/A 量比':'当日量比'));
      const compare=data.versions.map(other=>{
        const s=other.periods[p], a=s.horizons[n], t=s.top[n];
        const label='<button data-tag="'+esc(other.tag)+'" class="btn">'+esc(other.tag)+'</button>';
        return tr([label,'<div class="rule-brief">'+note(other)+'</div>',s.signals,a.n,t.days,pc(rate(n==='5' && s.reliability?s.reliability.three:t)),pc(t.median),pc(t.tail),pc(t.peak),pc(t.trough),pc(t.daily_excess)],
          other===v?'selected':'');
      });
      const bands=sample.bands.map((g,i)=>tr([['低分','中分','高分'][i],g.n,pc(g.mean),pc(g.excess),pc(g.peak),pc(g.trough),pc(g.win)]));
      summary.innerHTML=(data.minute_source?'<p class="note">'+esc(data.minute_source)+' · '+esc(data.minute_dates.join(' 至 '))+
        ' · '+(data.coverage?'主板池 '+data.universe:data.minute)+' 只 · '+data.minute_days+' 个股日。'+(run===meta.sample_study?'抽样池内排名，ETF 与指数存在跟踪差异。':'短窗口内未到期交易不计胜率。')+'</p>':'')+
        '<p class="caption">'+esc(data.signal_start&&from<data.signal_start&&to>data.signal_start?data.signal_start:from||data.start)+' 至 '+esc(to==='9999'?data.end:to+' 前')+
        ' · '+(same?'信号当天开盘':'信号次日开盘')+'买入，最早下一交易日可卖。净收益 =（第 '+n+' 个后续交易日收盘 ÷ 买入价 − 1）× 100%'+
        ' · 期末扣 '+num(data.cost)+'% 往返成本 · 沪深 300 同期对照</p>'+
        '<div class="cards">'+metric('完整观察',visible.n+' <small>/ '+sample.signals+'</small>')+
        metric('前三胜率',pc(rate(n==='5' && sample.reliability?sample.reliability.three:top)))+metric('前三收益中位数',pc(top.median))+
        metric('前三收益下十分位',pc(top.tail))+metric('开盘近涨停剔除',sample.blocked)+'</div>'+
        '<div class="panel"><div class="chart-title">参数版本对比</div>'+
        table(['版本','条件差异','信号','有效','前三信号日','前三胜率','前三中位数','前三下十分位','前三上冲','前三下探','前三日均超额'],compare)+
        '<p class="caption"><b>'+esc(v.tag)+'</b>　'+note(v)+'</p></div>'+
        (meta.name==='conditional_strength'&&current==='V1'?'<p class="note">日更 V1 用于筛除长期窄箱和低活跃票。研究仍选 R2a，V1 训练期前三净胜率下降，2026 复查前三净收益中位数仍为负。</p>':
        current && data.selected!==current ? '<p class="note">研究候选 '+esc(data.selected)+' 尚未替换 '+esc(current)+'。同日对照、高低档覆盖与跨期稳定性仍需核验。</p>':'')+
        versionPanel(meta.recent_study?{...meta,conditions:'早期研究按收盘低于 50 元与窗口趋势过滤，不限流通盘。v3 原版与 v5 频率和末日加权仅供历史对照。'}:meta,data,v,note)+reliabilityPanel(v,sample)+exitPanel(sample)+
        '<details class="versions"><summary>'+(meta.reference?'':('主版本 '+esc(current)+' · '))+'研究选择 '+esc(data.selected)+' · '+esc(data.reason)+'</summary>'+
        '<p>按信号日取前三只，开盘近涨停、停牌、缺口及跨样本期的结果不补位。期末均值按信号计算，前三日均超额按日等权。上冲和下探相对开盘，包含开盘当天，不能视作卖出收益。</p>'+
        (data.versions.some(t=>t.tag==='P1') && !meta.reference ? '<p>P1 按形态、波动率和涨幅重排。P2 加波动与加速上限，P3 增加指数确认。P4 混合主版本评分，P5 加下行波动与收盘位置。以榜首、前三胜率和中位数优先，验证和训练均须通过。</p>':'')+
        (data.versions.some(t=>t.tag==='R3e')?'<p>R3 因检查九阳股份的漏选而设计。可选择 R3c，搜索 002242 查看该例。开发时已知它的后续走势，不能作为独立验证。</p>':'')+
        '<p>开发中已查看过 2026 年走势。分数不等于未来概率，各版本分值仅适合内部排名。</p>'+
        (data.versions.some(t=>t.tag==='R2a')?'<p>R2 按原始形态、20 日与 5 日涨幅、量比及波动打分。双虎使用 B/A 量比，弱转强所有收盘量价指标截至昨日，R2b 进一步限制短期涨幅与放量。</p>':'')+
        '</details>'+
        (sample.reliability?'':bands.length ? '<div class="panel"><div class="chart-title">强度分组 · 固定 5 日</div>'+
          table(['分组','有效','均值','超额','上冲','下探','正收益率'],bands)+
          '<p class="caption">训练期 30% / 70% 分位点为 '+v.bounds.map(fmt).join(' / ')+'。同分不拆组。</p></div>' :
          '<p class="note">训练期样本不足，仅展示观察结果。</p>')+
        (p==='test' && v.tag===data.diagnostics?.tag ? review(data.diagnostics) : '')+
        '<h2>逐笔走势 · '+esc(n)+' 日</h2>';
      summary.onclick=e=>{const b=e.target.closest('[data-tag]');if(b){version.value=b.dataset.tag;draw();}};
      evidence.versionCurves(pairs,data,p,n,paramLabel);
      diagnostic.textContent=report.textContent=ledger.textContent='加载信号明细…';
      try {
        const files=v.years.filter(y=>y+'-12-31'>=from && y+'-01-01'<to);
        const chunks=await Promise.all(files.map(y=>unpack(prefix+v.tag+'-'+y+'.bin')));
        if (request!==ticket) return;
        const rows=chunks.flat().filter(r=>r.day>=from && r.day<to).map(r=>
          ({...r,...(r.start>=to?{start:null,price:null,status:'跨段'}:{}),...(r[n] && r[n][0]>=to?{[n]:null,status:'跨段'}:{}),
             ...(r.exit?.date>=to?{exit:null}:{})}));
        for(const row of rows) {
          row.version=v.tag;
          row.until=to;
          row.horizon=n;
          row.minuteSet=run===meta.sample_study||data.minute_source?.includes('510300')?'sample':'recent';
        }
        evidence.observed(diagnostic,rows,v,n,false,paramLabel);
        panels.report(report,{...meta,entry_rule:data.entry_rule},rows,data.price_run||run,v.tag,n);
        if(same){
          const obs=rows.filter(r=>Number.isFinite(r.session));
          const explain=v.config.volume_mode==='auction'?'历史量为 09:30 首笔代理，按开盘价回看存在时序偏差，不保证可成交。':'本版本按高开与昨日条件回放，不含竞价量。';
          const box=make('section','panel','<div class="chart-title">开盘至当日收盘 · 未扣费浮动收益</div><p class="caption">'+explain+
            ' 当天不能卖出。下表持有收益从信号日开盘计算，第 1 日为下一交易日收盘。</p><div class="cards">'+
            metric('当日收红',obs.filter(r=>r.session>0).length+' / '+obs.length)+metric('原前三收红',obs.filter(r=>r.rank<=3&&r.session>0).length+' / '+obs.filter(r=>r.rank<=3).length)+'</div>');
          report.prepend(box);
        }
        records(ledger,rows,data.price_run || run,n,v.cuts||[],!!v.exit_rule);
      } catch(err) {if (ticket===request) diagnostic.textContent=report.textContent=ledger.textContent=err.message;}
    }
    controls.oninput=draw;
    await draw();
  }

  return { rally, panorama, tiger, overview, sectors, selectionTools, study, tracking, candles, inspect, close, unpack, history:panels.history };
}
