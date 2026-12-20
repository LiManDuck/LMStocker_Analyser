/* Tiger 月内倍价研究。总表按日、股票去重，分支保留各自原始信号。 */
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
  function statistics(rows) {
    let wins=0,n=0,sellable=0,blocked=0,pending=0,gaps=0,early=0;
    for(const r of rows) {
      if(r.win!=null){n++;wins+=Number(r.win);sellable+=Number(!!r.sellable_win);}
      else if(r.status==='区间缺口')gaps++;
      else if(['待开盘','观察中','提前触及'].includes(r.status)){pending++;early+=Number(r.status==='提前触及');}
      else blocked++;
    }
    return {signals:rows.length,days:new Set(rows.map(r=>r.day)).size,n,wins,sellable,pending,blocked,gaps,early};
  }
  const cols=['范围','信号日','信号数','完整样本','触及倍价','月内胜率','可卖期触及率','未成熟','未入场','区间缺口'];
  const line=(name,a,selected=false)=>tr([name,a.days,a.signals,a.n,a.wins,'<b>'+rate(a.wins,a.n)+'</b>',
    rate(a.sellable,a.n),a.pending,a.blocked,a.gaps],selected?'selected':'');
  function overview(root,data) {
    setTitles(data);
    root.append(make('section','panel','<div class="chart-title">'+link('tiger','Tiger 策略 · 月内倍价回测 ↗')+'</div>'+
      table(cols,['all',j,e].map(k=>line(link(k==='all'?'tiger':k+'/study',titles[k]),data.totals[k],k==='all')))+
      '<p class="caption">'+esc(data.start)+' 至 '+esc(data.end)+' · 全部命中，合计按信号日和股票去重。买入后一个月内触及首板收盘价的两倍计胜。</p>'));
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
      make('p','','信号日 D 不买入，从 D+1 开盘至一个自然月后的对应日止，取期间最高价。开盘封板、停牌或缺少开盘报价不换股。观察期未满单列，已知提前触及也不加入完整样本。可卖期从买入次一交易日起算。'),
      make('p','','以首板收盘为倍价基准。达到目标不代表相对买价翻倍，也不代表可按该价卖出。股价采用同一复权口径，缺原价的日期按前收盘推算涨停。'));
    return box;
  }
  function ledger(host,data,rows,scope) {
    const input=search('代码、名称或信号日期');
    const status=select('倍价结果',[['all','所有结果'],['win','触及倍价'],['miss','未触及'],['pending','未成熟'],['skip','未入场或缺口']],'all');
    const order=select('Tiger 明细排序',[['recent','最近信号'],['interval','整理最长'],['volume','量比最高'],['score','分支得分最高']],'recent');
    if(scope==='all')order.remove(3);
    const heading=make('div','chart-title','全部信号 · 点击股票查看首板和月内走势');
    const bar=make('div','toolbar'),note=make('p','caption'),body=make('div'),pager=make('div','toolbar pager');
    bar.append(input,status,order);
    host.replaceChildren(heading,bar,note,body,pager);
    const size=30;
    let page=0;
    const rank=r=>scope==='all'?r.group_rank:r.rank;
    function draw(){
      const q=input.value.trim().toLowerCase();
      const list=rows.filter(r=>{
        if(![r.day,r.code,r.name,r.values.a_date].join(' ').toLowerCase().includes(q))return false;
        const pending=['待开盘','观察中','提前触及'].includes(r.status);
        return {all:true,win:r.win===true,miss:r.win===false,pending,skip:r.win==null&&!pending}[status.value];
      });
      const recent=(a,b)=>b.day.localeCompare(a.day)||rank(a)-rank(b)||a.code.localeCompare(b.code);
      const val=r=>({interval:r.values.interval,volume:r.values.vol_ratio,score:r.score})[order.value];
      list.sort((a,b)=>order.value==='recent'?recent(a,b):val(b)-val(a)||recent(a,b));
      const items=list.slice(page*size,page*size+size);
      note.textContent='明细筛选后 '+list.length+' / '+rows.length+' 条 · 搜索和结果筛选只影响下表，原排名不变。';
      const title=['信号日','股票','形态','结果','首次触及','目标价','月内最高','首板日','首板收盘','量比','60 日天量','整理日','名次','分数','到期净收益','同期超额','B/A 量','整理期最高涨幅','平均振幅','上影达标','下影达标',
        '开盘日','买价','月截止日','可卖期首次触及'];
      body.innerHTML=table(title,items.map((r,i)=>{
        const v=r.values;
        return tr([esc(r.day),'<button class="stock-link" data-i="'+i+'">'+esc(r.name)+' '+esc(r.code)+' ↗</button>',
          esc(r.version),'<b class="'+(r.win===true?'pos':r.win===false?'':'caption')+'">'+esc(r.status)+'</b>',
          esc(r.hit_day||'—'),fmt(r.target),fmt(r.peak),esc(v.a_date),fmt(v.a_close),fmt(v.vol_ratio)+'×',
          v.volume_record?'是':'否',v.interval,rank(r),fmt(r.score),pc(r.net),pc(r.excess),fmt(v.b_vol_ratio),
          v.max_intraday_pct==null?'—':fmt(v.max_intraday_pct)+'%',v.amplitude_pct==null?'—':fmt(v.amplitude_pct)+'%',r.version==='E2'?pc(v.upper_pct):'—',r.version==='E2'?pc(v.lower_pct):'—',esc(r.start||'—'),fmt(r.price),esc(r.end||'—'),esc(r.sellable_day||'—')]);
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
    draw();
  }
  function timeline(data,base,now,previous,scope,selectedKey) {
    const host=make('section','panel evidence tiger-timeline','<div class="chart-title">版本变化 · 同一批行情重跑</div>');
    const points=[];
    for(const k of scope==='all'?[j,e]:[scope]){
      for(const [edition,rows] of [[base,previous],[data,now]]){
        const tag=edition.versions[k];
        points.push({label:tag+' · '+names[k],is_base:false,...evidence.metrics(rows.filter(r=>r.key===k))});
      }
    }
    host.append(make('div','',evidence.rowsTable(points,'倍价胜率','版本')));
    host.append(make('p','caption','分支按原始排名统计，同股同日可能同时入选。满一个自然月时的收盘相对次日开盘扣除 0.10% 往返成本，平均超额对照同期沪深 300。横杠代表无可用观察。'));
    for(const k of scope==='all'?[j,e]:[scope]){
      const a=base.versions[k],b=data.versions[k];
      const section=make('details','version-trail','<summary>'+esc(names[k])+' · '+a+' → '+b+'　逐项查看参数与评分变化</summary>');
      section.open=k===selectedKey;
      for(const [d,t] of [[base,a],[data,b]])section.append(make('p','','<b>'+t+'</b>　'+esc(d.notes[k])+'<br>'+esc(d.scores?.[k]||'')+' '+esc(d.score_note||'')));
      section.append(make('div','',evidence.diff({tag:a,params:data.params[a]},{tag:b,params:data.params[b]},data.labels)));
      host.append(section);
    }
    return host;
  }
  function experiment(sweeps,current,scope,year,rank,choices) {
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
        return {signals:0,n:0,wins:0,days:0,...s,label:p.label,is_base:p.is_base};
      });
      hint.textContent=g.tag+' · '+(year==='all'?'近三年':year+' 年')+' · '+({'0':'分支全部','1':'分支原榜首','3':'分支原前三'})[rank]+
        '。仅修改 '+g.factor+'，每档重新选股和排名。大点为已采用参数。横轴按试验档等距排列。'+
        (g.factor==='anchor.close_rule'?'涨幅取收盘相对昨收，8% 与 9% 均须严格超过。倍价基准为起点日收盘。':'')+
        '各档样本重叠，少于 30 个有效日仅供观察。';
      evidence.plot(body,points,'倍价胜率',g.label);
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
    panel.append(bar,make('p','caption','按分支原始信号分层，保留名次筛选。每档含左端点，最高档含 100 分。命中表示触及首板倍价，净正率按期末净收益计算。'),body);
    function draw(){
      const k=branch.value,subset=rows.filter(r=>r.key===k);
      if(options.length>1)filters.key=k;
      const points=[[0,40],[40,60],[60,70],[70,80],[80,100]].map(([lo,hi])=>({label:lo+'–'+hi+' 分',...evidence.metrics(
        subset.filter(r=>r.score>=lo&&(hi===100||r.score<hi)))}));
      evidence.plot(body,points,'倍价胜率','强度');
      const front=[1,3,Infinity].map((n,i)=>({label:['原榜首','原前三','当前范围'][i],...evidence.metrics(subset.filter(r=>r.rank<=n))}));
      body.append(make('div','',evidence.rowsTable(front,'倍价胜率','名次')));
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
    const edition=select('Tiger 版本',[['now','新版 · '+(meta?current.versions[scope]:'J2 / E2')],
      ['prior','旧版 · '+(meta?prior?.versions[scope]:'J1 / E1')]],'now');
    const years=Object.keys(current.years).sort().reverse();
    const year=select('信号年份',[['all','近三年 · 全部年份'],...years.map(y=>[y,y+' 年'])],'all');
    const tier=select('首板量能',[['all','全部放量首板'],['record','仅 60 日天量'],['regular','未创天量']],'all');
    const rank=select('Tiger 原排名',[['0','全部名次'],['1','每日榜首'],['3','每日前三']],'0');
    const bar=make('div','toolbar tiger-controls'),branches=make('div','switcher');
    if(!meta)bar.append(branches);
    if(prior)bar.append(edition);
    bar.append(year,tier,rank);
    const info=make('p','caption',esc(current.start)+' 至 '+esc(current.end)+' · 按信号年分组，首尾年份可能不足全年。'+
      '主板名录 '+current.universe+' 只，其中 '+current.stocks+' 只达到研究所需历史长度。全部信号纳入明细，含待开盘与缺口。');
    const results=make('div','tiger-results'),detail=make('section','panel tiger-ledger');
    const exampleBox=make('div');
    root.append(bar,info,results,exampleBox,detail);
    function draw(){
      const previous=edition.value==='prior';
      const data=previous?prior:current, all=previous?old:revised;
      setTitles(data);
      tier.hidden=!previous&&!!prior;
      if(tier.hidden)tier.value='all';
      exampleBox.replaceChildren();
      if(data.examples?.length)exampleBox.append(examples({...data,run:current.run},all));
      branches.replaceChildren(...['all',j,e].map(k=>{
        const b=button(titles[k],()=>{scope=k;draw();});
        b.setAttribute('aria-pressed',String(k===scope));return b;
      }));
      const eligible=(r,k)=> (k==='all'?r.primary:r.key===k) &&
        (tier.value==='all'||r.values.volume_record===(tier.value==='record'))&&
        (rank.value==='0'||(k==='all'?r.group_rank:r.rank)<=Number(rank.value));
      const inYear=r=>year.value==='all'||r.day.startsWith(year.value);
      const list=all.filter(r=>eligible(r,scope)), selected=list.filter(inYear);
      const s=statistics(selected);
      const head=make('section','tiger-hero','<div><small>'+esc(titles[scope])+' · '+(year.value==='all'?'全期':year.value+' 年')+
        '</small><h2>月内倍价胜率</h2><strong>'+rate(s.wins,s.n)+'</strong></div>'+
        '<div><b>'+s.wins+' 次触及 / '+s.n+' 个完整样本</b><p>次日开盘买入后一个自然月内，最高价达到首板涨停价的两倍。</p>'+
        '<small>可卖期触及 '+s.sellable+' 次 · '+rate(s.sellable,s.n)+'　｜　未成熟中已触及 '+s.early+' 次</small></div>');
      const cards=make('div','cards',metric('信号数',s.signals+' <small>/ '+s.days+' 日</small>')+
        metric('未成熟',s.pending)+metric('未入场',s.blocked)+metric('区间缺口',s.gaps));
      const compare=make('section','panel','<div class="chart-title">年度与形态对照</div>'+
        table(cols,['all',j,e].map(k=>line(link(k==='all'?'tiger':k+'/study',titles[k]),
          statistics(all.filter(r=>eligible(r,k)&&inYear(r))),k===scope)))+
        '<p class="caption">合计按同股同日去重。同日重叠先取双涨停，之后再筛选原排名及量能。未成熟、未入场和缺口均不计入胜率。</p>'+
        table(cols,years.map(y=>line('<button class="stock-link" data-year="'+y+'">'+y+' 年</button>',
          statistics(list.filter(r=>r.day.startsWith(y))),year.value===y))));
      compare.onclick=ev=>{const b=ev.target.closest('[data-year]');if(b){year.value=b.dataset.year;draw();}};
      const branchRows=rows=>rows.filter(r=>inYear(r)&&eligible(r,r.key));
      const warning=s.days<30?make('p','note','不足 30 个信号日。样本有限，无法据此判断胜率是否稳定。'):null;
      results.replaceChildren(head,cards,...(warning?[warning]:[]),conditions(data,scope),compare);
      if(prior){
        results.append(timeline(current,prior,branchRows(revised),branchRows(old),scope,scope));
        if(!previous)results.append(experiment(sweeps,current,scope,year.value,rank.value,choices));
        else results.append(make('p','caption','当前显示旧版明细。切回新版可查看各门槛的单因子重跑曲线。'));
      }
      results.append(strength(branchRows(all),scope,choices));
      ledger(detail,{...data,run:current.run},selected,scope);
    }
    bar.oninput=draw;
    draw();
  }
  return {overview,report};
}
