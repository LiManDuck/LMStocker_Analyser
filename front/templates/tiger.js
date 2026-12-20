/* Tiger 60 交易日倍数分布。总表按日、股票去重，分支保留各自原始信号。 */
function createTiger({$,pc,evidence,make,select,search,table,tr,metric,esc,num,fmt,fetchJson,unpack,routeHeader,inspect}) {
  const j='tiger_capture', e='tiger_strategy';
  const names={[j]:'底部双涨停',[e]:'底部震荡向上'};
  const titles={all:'Tiger 合计'};
  function setTitles(data){
    for(const k of [j,e])titles[k]=names[k]+' · '+data.versions[k];
  }
  const rate=(wins,n)=>n?num(100*wins/n)+'%':'—';
  const button=(name,fn,active=false)=>{
    const node=make('button','btn'+(active?' active':''),esc(name));
    node.type='button';node.onclick=fn;return node;
  };
  const link=(path,text)=>'<a href="#/'+esc(path)+'">'+esc(text)+'</a>';
  const labels=['≤ 1 倍','> 1 且 < 1.2 倍','1.2 至不足 1.5 倍','1.5 至不足 2 倍','2 至不足 3 倍','≥ 3 倍'];
  const pending=r=>['待开盘','观察中','提前触及'].includes(r.status);
  // 研究记录只读。选定分母和观察起点后，图、明细、K 线与分层共用同一份投影。
  function view(r,basis,phase) {
    const a=basis==='anchor'?'a_':'',sell=phase==='sellable'?'sellable_':'';
    const target=r[a+'target'], hitDay=r[a+(sell?'sellable_day':'hit_day')], win=r[a+sell+'win'];
    const status=r.mature?(win?'触及 2 倍':'未触及 2 倍'):
      pending(r)&&r.start?(hitDay?'提前触及':'观察中'):r.status;
    return {...r,basis,phase,target,values:{...r.values,target},status,win,
      hit_day:hitDay,sellable_day:r[a+'sellable_day'],sellable_win:r[a+'sellable_win'],
      peak:r[sell+'peak'],peak_day:r[sell+'peak_day'],bucket:r[a+sell+'bucket'],multiple:r[a+sell+'multiple']};
  }
  function statistics(rows) {
    const buckets=labels.map(()=>0);
    let wins=0,n=0,sellable=0,blocked=0,pendingCount=0,gaps=0,early=0,openLimit=0;
    for(const r of rows) {
      if(r.win!=null){n++;wins+=Number(r.win);sellable+=Number(!!r.sellable_win);buckets[r.bucket]++;}
      else if(r.status==='区间缺口')gaps++;
      else if(pending(r)){pendingCount++;early+=Number(r.status==='提前触及');}
      else {blocked++;openLimit+=Number(r.status==='开盘近涨停');}
    }
    return {signals:rows.length,days:new Set(rows.map(r=>r.day)).size,n,wins,sellable,
      pending:pendingCount,blocked,gaps,early,buckets,openLimit};
  }
  const cols=['范围','信号日','信号数','完整样本',...labels,'≥ 2 倍占比','未成熟','未入场','区间缺口'];
  const line=(name,a,selected=false)=>tr([name,a.days,a.signals,a.n,...a.buckets,
    '<b>'+rate(a.wins,a.n)+'</b>',a.pending,a.blocked,a.gaps],selected?'selected':'');
  function overview(root,data) {
    setTitles(data);
    if(!data.horizon)return;
    root.append(make('section','panel','<div class="chart-title">'+link('tiger','Tiger 策略 · 60 交易日倍数分布 ↗')+'</div>'+
      table(cols,['all',j,e].map(k=>line(link(k==='all'?'tiger':k+'/study',titles[k]),data.totals[k],k==='all')))+
      '<p class="caption">'+esc(data.start)+' 至 '+esc(data.end)+' · 次日开盘入场，含买入日 60 个交易日的最高价除以买价。按同日同股去重，点击策略可按档位查看股票。</p>'));
  }
  function distribution(s,description) {
    const panel=make('section','panel tiger-distribution','<div class="chart-title">60 个交易日最高价倍数分布</div>');
    const bins=make('div','tiger-bins'),max=Math.max(1,...s.buckets);
    const note=make('p','caption'),clear=button('查看全部信号',()=>choose(null));
    let filter;
    const controls=s.buckets.map((n,i)=>{
      const b=make('button','tiger-bin','<span class="bin-label">'+esc(labels[i])+'</span>'+
        '<span class="bin-track"><i style="width:'+100*n/max+'%"></i></span>'+
        '<b class="bin-count">'+n+' 笔 · '+rate(n,s.n)+'</b>');
      b.type='button';
      b.dataset.bucket=String(i);
      b.onclick=()=>choose(b.getAttribute('aria-pressed')==='true'?null:i);
      return b;
    });
    function highlight(index){
      controls.forEach((b,i)=>b.setAttribute('aria-pressed',String(index===i)));
      clear.disabled=index==null;
      note.textContent=index==null?'点击档位筛选下方逐笔。每笔只计入一档，柱长相对最大档。':
        '已选 '+labels[index]+' · '+s.buckets[index]+' 笔。再次点击可清除。';
    }
    function choose(index){
      filter(index);
      if(innerWidth<700)note.scrollIntoView({block:'start',behavior:'smooth'});
    }
    bins.append(...controls);
    panel.append(make('p','caption',esc(description)+' · '+s.n+' 笔完整样本。倍数反映区间最高价，不保证可按该价成交。'),
      bins,note,clear);
    highlight(null);
    return {panel,highlight,bind:callback=>{filter=callback;}};
  }
  function entries(root,site,meta) {
    const nav=make('div','tiger-links');
    for(const k of [j,e]){
      const s=site.strategies.find(x=>x.name===k);
      if(!s)continue;
      nav.append(make('div','',link(k+'/study',titles[k])+
        '<span>'+link(k,'当日选股 '+(s.selection_count??'—')+' 只')+link(k+'/history','历史选股')+'</span>'));
    }
    if(!meta)root.append(nav);
  }
  function examples(data,all) {
    const host=make('section','panel tiger-examples','<div class="chart-title">形态对照 · 九阳股份与峨眉山</div>');
    for(const r of data.examples||[]) {
      const item=make('div','example-row');
      const match=all.find(x=>x.code===r.code&&x.day===r.day&&x.key===r.key&&x.values.a_date===r.values.a_date);
      const b=button(r.name+' '+r.code+' ↗',()=>inspect(match||r,data.run));
      item.append(b,make('span','',esc(r.values?.a_date||'')+' → '+esc(r.day)+' · '+esc(titles[r.key])+
        ' · <b>'+ (r.matched?'触发':'过滤')+'</b><br>'+esc(r.detail)));
      host.append(item);
    }
    return host;
  }
  function conditions(data,scope) {
    const box=make('details','versions tiger-rules','<summary>版本条件、评分算法与统计口径</summary>');
    for(const key of [j,e]){
      if(scope!=='all'&&scope!==key)continue;
      box.append(make('h3','',titles[key]),make('p','',esc(data.notes[key])));
      if(data.scores?.[key])box.append(make('p','',esc(data.scores[key])));
    }
    if(data.score_note)box.append(make('p','',esc(data.score_note)));
    box.append(make('p','','当日同一股票的两种信号只在合计中去重，双涨停优先，分支各自统计。同日排名先按分支内名次交错，同名次双涨停优先。分数只在同一形态内比较。'),
      make('p','','D 收盘确认后，次一市场交易日开盘尝试买入。开盘封板、停牌或缺报价不顺延。60 个交易日包含买入日，切到可卖期时取第 2 至第 60 日的最高价，截止日不变。未满 60 日、未入场或区间缺口均不分档。'),
      make('p','','默认以实际模拟买价为分母，也可切换首板 A 收盘价。各档按未取整倍数划分。2 倍及以上包括 3 倍及以上。收益统一使用第 60 日收盘相对买价，扣 0.10 个百分点，超额对照同期沪深 300。'),
      make('p','','最高价与区间价格采用同一复权基准，缺原价时按前收盘推算涨停。提前触及仅供观察。'));
    return box;
  }
  function ledger(host,data,rows,scope,chart) {
    const input=search('代码、名称或信号日期');
    const status=select('倍数结果',[['all','所有信号'],['ready','完整观察'],...labels.map((v,i)=>['band'+i,v]),
      ['win','达到 2 倍或以上'],['pending','未成熟'],['open','开盘封板'],['skip','入场日缺口'],['gaps','观察期缺口']],'all');
    const order=select('Tiger 明细排序',[['recent','最近信号'],['multiple','最高倍数'],['interval','整理最长'],
      ['volume','量比最高'],...(scope==='all'?[]:[['score','分支得分最高']])],'recent');
    const heading=make('div','chart-title','选股明细 · 点击股票查看首板和后续走势');
    const bar=make('div','toolbar'),note=make('p','caption'),body=make('div'),pager=make('div','toolbar pager');
    bar.append(input,status,order);
    host.replaceChildren(heading,bar,note,body,pager);
    const size=30;
    let page=0;
    const rank=r=>scope==='all'?r.group_rank:r.rank;
    function draw(){
      const q=input.value.trim().toLowerCase();
      const bucket=status.value.startsWith('band')?Number(status.value.slice(4)):null;
      chart.highlight(bucket);
      const list=rows.filter(r=>{
        if(![r.day,r.code,r.name,r.values.a_date].join(' ').toLowerCase().includes(q))return false;
        if(bucket!=null)return r.bucket===bucket;
        return {all:true,ready:r.mature,win:r.win===true,pending:pending(r),open:r.status==='开盘近涨停',
          skip:r.status==='停牌或缺口',gaps:r.status==='区间缺口'}[status.value];
      });
      const recent=(a,b)=>b.day.localeCompare(a.day)||rank(a)-rank(b)||a.code.localeCompare(b.code);
      const val=r=>({multiple:r.multiple??-1,interval:r.values.interval,volume:r.values.vol_ratio,score:r.score})[order.value];
      list.sort((a,b)=>order.value==='recent'?recent(a,b):val(b)-val(a)||recent(a,b));
      const items=list.slice(page*size,page*size+size);
      note.textContent='当前 '+list.length+' / '+rows.length+' 条 · 搜索和筛选只影响明细，保留原排名。未成熟记录显示已观察最高价，最终倍数留空。';
      const title=['信号日','股票','形态','档位或状态','最高倍数','最高价','最高价日','买价','观察日数','满期净收益','同期超额',
        '名次','分数','开盘日','观察截止','2 倍目标价','首次触及 2 倍','可卖期首触 2 倍','首板日','首板收盘','首板量比','60 日天量','整理日',
        'B/A 量','整理期最高涨幅','平均振幅','上影达标','下影达标'];
      body.innerHTML=table(title,items.map((r,i)=>{
        const v=r.values;
        return tr([esc(r.day),'<button class="stock-link" data-i="'+i+'">'+esc(r.name)+' '+esc(r.code)+' ↗</button>',
          esc(r.version),'<b class="'+(r.win===true?'pos':r.mature?'':'caption')+'">'+esc(r.mature?labels[r.bucket]:r.status)+'</b>',
          r.multiple==null?'—':num(r.multiple,4)+'×',fmt(r.peak),esc(r.peak_day||'—'),fmt(r.price),r.bars,pc(r.net),pc(r.excess),
          rank(r),fmt(r.score),esc(r.start||r.entry_day||'—'),esc(r.last||'—'),fmt(r.target),esc(r.hit_day||'—'),esc(r.sellable_day||'—'),
          esc(v.a_date),fmt(v.a_close),fmt(v.vol_ratio)+'×',v.volume_record?'是':'否',v.interval,fmt(v.b_vol_ratio),
          fmt(v.max_intraday_pct)+'%',fmt(v.amplitude_pct)+'%',r.version==='E2'?pc(v.upper_pct):'—',r.version==='E2'?pc(v.lower_pct):'—']);
      }));
      body.onclick=ev=>{const b=ev.target.closest('[data-i]');if(b)inspect(items[b.dataset.i],data.run);};
      const prev=button('上一页',()=>{page--;draw();}),next=button('下一页',()=>{page++;draw();});
      prev.disabled=!page;next.disabled=(page+1)*size>=list.length;
      const pages=Math.max(1,Math.ceil(list.length/size));
      const picker=select('Tiger 明细页码',Array.from({length:pages},(_,i)=>[String(i),'第 '+(i+1)+' / '+pages+' 页']),String(page));
      picker.onchange=()=>{page=Number(picker.value);draw();};
      pager.replaceChildren(prev,picker,next);
    }
    bar.oninput=()=>{page=0;draw();};
    chart.bind(index=>{
      input.value='';
      status.value=index==null?'all':'band'+index;
      page=0;
      draw();
    });
    draw();
  }
  function timeline(data,base,now,previous,scope,selectedKey) {
    const host=make('section','panel evidence tiger-timeline','<div class="chart-title">版本变化 · 同一批行情重跑</div>');
    const points=[];
    for(const k of scope==='all'?[j,e]:[scope]){
      const runs=data.versions[k]===base.versions[k]?[[data,now]]:[[base,previous],[data,now]];
      for(const [edition,rows] of runs){
        const tag=edition.versions[k];
        points.push({label:tag+' · '+names[k],is_base:false,...evidence.metrics(rows.filter(r=>r.key===k))});
      }
    }
    host.append(make('div','',evidence.rowsTable(points,'≥ 2 倍占比','版本')));
    host.append(make('p','caption','分支按原始排名统计，同股同日可能同时入选。第 60 个交易日收盘相对买价扣除 0.10% 往返成本，平均超额对照同期沪深 300。横杠代表无可用观察。'));
    for(const k of scope==='all'?[j,e]:[scope]){
      const a=base.versions[k],b=data.versions[k];
      const section=make('details','version-trail','<summary>'+esc(names[k])+' · '+(a===b?b+' 条件沿用':a+' → '+b)+'　查看参数与评分</summary>');
      section.open=k===selectedKey;
      for(const [d,t] of (a===b?[[data,b]]:[[base,a],[data,b]]))section.append(make('p','','<b>'+t+'</b>　'+esc(d.notes[k])+'<br>'+esc(d.scores?.[k]||'')+' '+esc(d.score_note||'')));
      section.append(make('div','',evidence.diff(a===b?null:{tag:a,params:data.params[a]},{tag:b,params:data.params[b]},data.labels)));
      host.append(section);
    }
    return host;
  }
  function experiment(sweeps,current,scope,year,rank,choices,basis,phase) {
    const host=make('section','panel evidence tiger-experiment','<div class="chart-title">单因子实验 · 从新版条件出发</div>');
    const options=scope==='all'?[j,e]:[scope];
    const available=options.flatMap(k=>{
      const tag=current.versions[k];
      return sweeps[tag].map(g=>({...g,tag,id:tag+'/'+g.factor}));
    });
    const remembered=available.find(g=>g.id===choices[scope]);
    const initial=remembered||available.find(g=>g.factor===(scope===j?'trigger.b_volume_min':'anchor.close_rule'))||available[0];
    if(!initial)return host;
    const picker=select('实验因子',available.map(g=>[g.id,g.tag+' · '+g.label]),initial.id);
    const controls=make('div','toolbar'),hint=make('p','caption'),body=make('div');
    controls.append(picker);
    host.append(controls,hint,body);
    function draw(){
      choices[scope]=picker.value;
      const g=available.find(x=>x.id===picker.value);
      const points=g.points.map(p=>{
        const group=year==='all'?p:p.years[year];
        const s=rank==='0'?group:group?.[rank==='1'?'first':'top3'];
        const bins=s[(basis==='anchor'?'a_':'')+(phase==='sellable'?'sellable_':'')+'buckets'];
        const wins=bins[4]+bins[5];
        return {...s,wins,win:s.n?wins*100/s.n:null,label:p.label,is_base:p.is_base};
      });
      hint.textContent=g.tag+' · '+(year==='all'?'近三年':year+' 年')+' · '+({'0':'分支全部','1':'分支原榜首','3':'分支原前三'})[rank]+
        '。仅修改 '+g.factor+'，每档重新选股和排名。大点为已采用参数。横轴按试验档等距排列。'+
        (g.factor==='anchor.close_rule'?'涨幅取收盘相对昨收，8% 与 9% 均须严格超过。':'')+
        '各档样本重叠，少于 30 个有效日仅供观察。';
      evidence.plot(body,points,'≥ 2 倍占比',g.label);
    }
    picker.onchange=draw;
    draw();
    return host;
  }
  function strength(rows,scope,filters) {
    const panel=make('section','panel evidence tiger-strength','<div class="chart-title">强度与前排名次 · 分支内比较</div>');
    const options=scope==='all'?[j,e]:[scope];
    const branch=select('强度分支',options.map(k=>[k,titles[k]]),scope==='all'?filters.key:scope);
    const bar=make('div','toolbar'),body=make('div');
    if(options.length>1)bar.append(branch);
    panel.append(bar,make('p','caption','按分支原始信号分层，保留名次筛选。每档含左端点，最高档含 100 分。倍数采用上方选定的基准与观察期，净正率按第 60 日净收益计算。'),body);
    function draw(){
      const k=branch.value,subset=rows.filter(r=>r.key===k);
      if(options.length>1)filters.key=k;
      const points=[[0,40],[40,60],[60,70],[70,80],[80,100]].map(([lo,hi])=>({label:lo+'–'+hi+' 分',...evidence.metrics(
        subset.filter(r=>r.score>=lo&&(hi===100||r.score<hi)))}));
      evidence.plot(body,points,'≥ 2 倍占比','强度');
      const front=[1,3,Infinity].map((n,i)=>({label:['原榜首','原前三','当前范围'][i],...evidence.metrics(subset.filter(r=>r.rank<=n))}));
      body.append(make('div','',evidence.rowsTable(front,'≥ 2 倍占比','名次')));
    }
    branch.onchange=draw;
    draw();
    return panel;
  }
  async function report(site,meta) {
    const root=meta?routeHeader(meta,'study'):make('section','tiger-family');
    if(!meta) {
      root.innerHTML='<div class="page-head"><div><h1>Tiger 策略</h1><div class="sub">沪深主板 · 首板放量后的两类形态</div></div></div>';
      $('main').replaceChildren(root);
    }
    if(site.tiger)setTitles(site.tiger);
    entries(root,site,meta);
    if(!site.tiger){root.append(make('p','note','当前构建未载入 Tiger 冻结回测。'));return;}
    const base='data/studies/'+site.tiger.run+'/';
    const wait=make('div','loading','加载全量 Tiger 记录…');
    root.append(wait);
    let current,revised,prior,old,sweeps;
    try {
      [current,revised,prior,old,sweeps]=await Promise.all([fetchJson(base+'summary.json'),unpack(base+'rows.bin'),
        ...(site.tiger.comparison?[fetchJson(base+'baseline_summary.json'),unpack(base+'baseline_rows.bin'),unpack(base+'sweeps.bin')]:[])]);
    }
    finally{wait.remove();}
    if(!root.isConnected)return;
    let scope=meta?.name||'all';
    const choices={key:e};
    if(current.horizon!==60||!prior){
      root.append(make('p','note','当前快照没有完整的 60 个交易日分布。'));
      return;
    }
    const versions=d=>meta?d.versions[scope]:d.versions[j]+' / '+d.versions[e];
    const edition=select('Tiger 版本',[['now','当前 · '+versions(current)],['prior','对照 · '+versions(prior)]],'now');
    const years=Object.keys(current.years).sort().reverse();
    const year=select('信号年份',[['all','近三年 · 全部年份'],...years.map(y=>[y,y+' 年'])],'all');
    const rank=select('Tiger 原排名',[['0','全部名次'],['1','每日榜首'],['3','每日前三']],'0');
    const basis=select('倍数基准',[['entry','按次日开盘买价'],['anchor','按首板 A 收盘价']],'entry');
    const phase=select('最高价区间',[['all','含买入日 · 第 1–60 日'],['sellable','仅可卖期 · 第 2–60 日']],'all');
    const bar=make('div','toolbar tiger-controls'),branches=make('div','switcher');
    if(!meta)bar.append(branches);
    bar.append(edition,year,rank,basis,phase);
    const info=make('p','caption',esc(current.start)+' 至 '+esc(current.end)+' · 按信号年分组，首尾年份可能不足全年。'+
      '主板名录 '+current.universe+' 只，其中 '+current.stocks+' 只达到研究所需历史长度。');
    const results=make('div','tiger-results'),detail=make('section','panel tiger-ledger');
    const lead=make('div','tiger-results');
    root.append(bar,info,lead,detail,results);
    function draw(){
      edition.hidden=scope===e;
      if(edition.hidden)edition.value='now';
      const previous=edition.value==='prior', data=previous?prior:current;
      const project=r=>view(r,basis.value,phase.value);
      const now=revised.map(project),priorRows=old.map(project),all=previous?priorRows:now;
      const description=(phase.value==='sellable'?'买入后第 2 至 60 个交易日':'含买入日 60 个交易日')+
        '最高价 ÷ '+(basis.value==='anchor'?'首板 A 收盘价':'买入开盘价');
      setTitles(data);
      branches.replaceChildren(...['all',j,e].map(k=>{
        const b=button(titles[k],()=>{scope=k;draw();});
        b.setAttribute('aria-pressed',String(k===scope));return b;
      }));
      const eligible=(r,k)=>(k==='all'?r.primary:r.key===k)&&
        (rank.value==='0'||(k==='all'?r.group_rank:r.rank)<=Number(rank.value));
      const inYear=r=>year.value==='all'||r.day.startsWith(year.value);
      const list=all.filter(r=>eligible(r,scope)),selected=list.filter(inYear);
      const s=statistics(selected),chart=distribution(s,description);
      const reach=i=>s.buckets.slice(i).reduce((a,b)=>a+b,0);
      const head=make('section','tiger-hero','<div><small>'+esc(titles[scope])+' · '+(year.value==='all'?'全期':year.value+' 年')+
        '</small><h2>完整观察</h2><strong>'+s.n+' 笔</strong></div>'+
        '<div><b>'+esc(description)+'</b><p>'+[1.2,1.5,2,3].map((m,i)=>'≥ '+m+' 倍 '+reach(i+2)+' 笔').join('　·　')+'</p>'+
        '<small>可卖期达到 2 倍 '+s.sellable+' 笔 · '+rate(s.sellable,s.n)+'　｜　未成熟中已触及 2 倍 '+s.early+' 笔</small></div>');
      const cards=make('div','cards',metric('信号数',s.signals+' <small>/ '+s.days+' 日</small>')+
        metric('未成熟',s.pending)+metric('未入场',s.blocked+' <small>开盘封板 '+s.openLimit+'</small>')+metric('区间缺口',s.gaps));
      const compare=make('section','panel','<div class="chart-title">年度与形态分布 · '+esc(description)+'</div>'+
        table(cols,['all',j,e].map(k=>line(link(k==='all'?'tiger':k+'/study',titles[k]),
          statistics(all.filter(r=>eligible(r,k)&&inYear(r))),k===scope)))+
        '<p class="caption">合计按同股同日去重，重叠先取双涨停，再筛选原排名。未成熟、未入场和缺口均不分档。各档单位为笔。</p>'+
        table(cols,years.map(y=>line('<button class="stock-link" data-year="'+y+'">'+y+' 年</button>',
          statistics(list.filter(r=>r.day.startsWith(y))),year.value===y))));
      compare.onclick=ev=>{const b=ev.target.closest('[data-year]');if(b){year.value=b.dataset.year;draw();}};
      const branchRows=rows=>rows.filter(r=>inYear(r)&&eligible(r,r.key));
      const warning=new Set(selected.filter(r=>r.mature).map(r=>r.day)).size<30?
        make('p','note','不足 30 个有效信号日。样本有限，分布可能受少量个股影响。'):null;
      ledger(detail,{...data,run:current.run},selected,scope,chart);
      lead.replaceChildren(head,cards,chart.panel,...(warning?[warning]:[]));
      results.replaceChildren(conditions(data,scope),compare);
      results.append(timeline(current,prior,branchRows(now),branchRows(priorRows),scope,scope));
      if(!previous)results.append(experiment(sweeps,current,scope,year.value,rank.value,choices,basis.value,phase.value));
      else results.append(make('p','caption','当前显示对照版明细。切回当前版可查看单因子重跑曲线。'));
      results.append(strength(branchRows(all),scope,choices));
      if(data.examples?.length)results.append(examples({...data,run:current.run},all));
    }
    bar.oninput=draw;
    draw();
  }
  return {overview,report};
}
