// 旧快照只使用其自身记录的标签，不借用后来采集的成员。
function withTopics(stock,taxonomy) {
  if(!taxonomy)return stock;
  const {parents,fine_only}=taxonomy;
  const clean=[...new Set((stock.concepts||[]).map(x=>x.trim())
    .filter(x=>Object.hasOwn(parents,x)||fine_only.includes(x)))];
  const topics=[...new Set([...clean,stock.industry?.trim()]
    .filter(x=>x&&Object.hasOwn(parents,x)).map(x=>parents[x]))];
  return {...stock,concepts:clean,topics};
}
function stockTags(stock) {
  return [['上位概念',stock.topics||[]],['行业',[stock.industry].filter(Boolean)],['板块',stock.concepts||[]]];
}
function selectionThemes(stocks,original=[]) {
  const existing=new Map(original.map(t=>[t.kind+'|'+t.name,t]));
  const groups=new Map();
  for(const stock of stocks)for(const [kind,names] of stockTags(stock))for(const name of new Set(names)){
    const id=kind+'|'+name;
    const item=groups.get(id)||{id,name,kind,count:0};
    item.count++;
    groups.set(id,item);
  }
  const order=['上位概念','行业','板块'];
  return [...groups.values()].map(t=>{
    const old=existing.get(t.id);
    return old?.count===t.count?{...old,...t}:t;
  }).sort((a,b)=>order.indexOf(a.kind)-order.indexOf(b.kind)||b.count-a.count||a.name.localeCompare(b.name,'zh'));
}

// 概念表和历史表共享当天主记录，保留来源、版本和排名供明细恢复。
function historyByDay(tracking,dates,stocks,dualVersion) {
  const range=new Set(dates);
  const frames=new Map(tracking.frames.filter(f=>range.has(f.day)&&f.primary!==false&&
    (!dualVersion||f.version===dualVersion)).map(f=>[f.day,f]));
  const byDay=new Map([...frames.keys()].map(day=>[day,[]]));
  for(const row of tracking.rows){
    const frame=frames.get(row.day);
    if(frame&&frame.kind===row.kind&&frame.version===row.version&&row.primary!==false&&stocks[row.code]){
      byDay.get(row.day).push(row);
    }
  }
  return byDay;
}

/* 主板情绪与策略交集共用同一份交易日历和成员表。历史成员只用于复盘。 */
function createPanorama({$,make,select,search,table,tr,metric,esc,num,pc,unpack,inspect,ensureChart}) {
  const rail='railroad_strategy', pulse='offensive_intraday';
  const button=(label,fn,selected=false)=>{
    const b=make('button','btn'+(selected?' chosen':''),esc(label));
    b.onclick=fn;
    return b;
  };
  const dateSelect=(label,days)=>select(label,days.map(d=>[d,d]),days[0]);
  const load=()=>unpack('data/panorama.bin');
  const count=a=>new Set(a).size;
  function prior(d,code,day) {
    return (d.history[code]||[]).filter(t=>t[0]<day).sort((a,b)=>b[1]-a[1])[0];
  }
  function badge(t) {
    return t?'<span class="spike" title="'+esc(t[2]+' 至 '+t[0])+'">历史妖股 · '+num(t[1],0)+'%</span>':'';
  }
  function disclaimer(d) {
    return make('p','caption','沪深主板 · 成员快照最晚 '+esc(d.membership||'暂无')+
      '。较早日期按现有成员回溯，不能还原当时成分。项目概念表 '+esc(d.taxonomy||'')+'，同股同日同一上位概念只计一次，跨概念有交叉。历史妖股只认事件日前已出现的记录。');
  }
  const category=(initial='topic')=>select('聚合分类',[['topic','上位概念'],['concept','细分概念'],['industry','行业']],initial);
  function partitions(d,items,kind) {
    const tags=c=>kind==='industry'?[d.stocks[c][1]].filter(Boolean):
      kind==='topic'?(d.stocks[c][4]||[]):d.stocks[c][2];
    const pool=new Map(),groups=new Map();
    for(const c of Object.keys(d.stocks))for(const t of tags(c))pool.set(t,1+(pool.get(t)||0));
    for(const r of items)for(const t of tags(r.code)){
      if(!groups.has(t))groups.set(t,[]);
      groups.get(t).push(r);
    }
    return [...groups].map(([name,rows])=>{
      const size=pool.get(name), n=count(rows.map(r=>r.code));
      return {name,rows,n,size,days:count(rows.map(r=>r.day)),strength:100*n/(size+10),
        old:count(rows.filter(r=>r.old).map(r=>r.code))};
    }).sort((a,b)=>b.rows.length-a.rows.length||b.n-a.n||b.strength-a.strength||a.name.localeCompare(b.name,'zh'));
  }
  function stockGrid(host,d,rows,kind){
    const query=search('在明细中查股票或概念');
    const bar=make('div','toolbar'),body=make('div'),pager=make('div','toolbar');
    let offset=0;
    const only=select('历史标签',[['','全部股票'],['spike','只看历史妖股']],'');
    const flow=['flow','rail'].includes(kind);
    const heading=make('div','chart-title');
    bar.append(query,...(kind==='spike'?[]:[only]));
    host.replaceChildren(heading,bar,body,pager);
    function draw(){
      const shown=rows.filter(r=>(!only.value||r.old)&&
        (r.code+d.stocks[r.code].join(' ')).includes(query.value.trim()));
      const visible=shown.slice(offset,offset+30);
      heading.textContent='个股明细 · '+count(shown.map(r=>r.code))+' 只 / '+shown.length+' 笔';
      const labels=kind==='spike'?['30 日涨幅','起始日','命中次数']:flow?['当日排名','更新至','跟踪涨幅']:['板数','价格依据'];
      body.innerHTML=table(['日期','股票',...labels,'行业','上位概念 / 细分概念'],visible.map((r,i)=>{
        const [name,industry,tags,,topics=[]]=d.stocks[r.code];
        const label='<button class="stock-link" data-i="'+i+'">'+esc(name)+' '+r.code+' ↗</button>'+badge(r.old);
        const detail=kind==='spike'?[pc(r.gain),r.first,r.times]:flow?[r.rank,esc(r.until||'—'),pc(r.latest)]:[r.height+' 板',r.exact?'原价':'复权估算'];
        return tr([r.day,label,...detail,esc(industry),'<div class="theme-tags"><strong>'+esc(topics.join(' · ')||'暂无上位概念')+'</strong><br>'+esc(tags.join(' · '))+'</div>']);
      }));
      body.onclick=e=>{
        const b=e.target.closest('[data-i]');
        if(!b)return;
        const r=visible[b.dataset.i];
        if(kind==='flow'){inspect(r,null);return;}
        inspect({...r,panorama:true,name:d.stocks[r.code][0],version:flow?'入选日':kind==='spike'?'30 日异动':'收盘涨停'},null);
      };
      const prev=button('上一页',()=>{offset-=30;draw();}),next=button('下一页',()=>{offset+=30;draw();});
      prev.disabled=!offset;next.disabled=offset+30>=shown.length;
      pager.replaceChildren(prev,make('span','caption',1+offset/30+' / '+Math.max(1,Math.ceil(shown.length/30))),next);
      pager.hidden=shown.length<=30;
    }
    bar.oninput=()=>{offset=0;draw();};
    draw();
  }
  function drill(host,d,items,kind,external) {
    const selector=external||category(kind==='rail'?'industry':'topic');
    const members=make('p','caption group-members');
    const order=select('板块排序',[['events','出现次数'],['stocks','覆盖股票数'],['strength','强度'],['spike','历史妖股数']],'events');
    const searchTag=search('查找板块'),bar=make('div','toolbar'),top=make('div','theme-results'),stocks=make('div');
    let choice='';
    const clear=button('全部股票',()=>{choice='';draw();});
    bar.append(...(external?[]:[selector]),order,searchTag,clear);
    host.replaceChildren(bar,make('p','caption','点击板块看个股。强度 = 100 × 入选去重股数 ÷（板块主板股数 + 10），加 10 用于降低小板块单只股票的影响。'),members,top,stocks);
    const cache={};
    function draw(){
      const groups=cache[selector.value]??=partitions(d,items,selector.value);
      const children=g=>selector.value==='topic'?(d.groups?.[g.name]||[]):[];
      const list=groups.filter(g=>[g.name,...children(g)].some(x=>x.includes(searchTag.value.trim())));
      if(order.value!=='events')list.sort((a,b)=>b[{stocks:'n',strength:'strength',spike:'old'}[order.value]]-a[{stocks:'n',strength:'strength',spike:'old'}[order.value]]);
      const chosen=list.find(g=>g.name===choice);
      members.hidden=!chosen||!children(chosen).length;
      members.textContent=members.hidden?'':chosen.name+' 收录的标签 · '+children(chosen).join('、');
      clear.textContent=chosen?'清除 · '+chosen.name:'全部股票';
      const max=Math.max(...list.map(g=>g.strength),1);
      top.innerHTML=table(['板块','强度','出现次数','股票 / 成员','覆盖日','历史妖股','代表股'],list.map((g,i)=>
        tr(['<button class="stock-link" data-theme="'+i+'">'+esc(g.name)+'</button>',
            '<span class="theme-meter" style="--fill:'+100*g.strength/max+'%">'+num(g.strength,1)+'</span>',
            g.rows.length,g.n+' / '+g.size,g.days,g.old,[...new Set(g.rows.map(r=>d.stocks[r.code][0]))].slice(0,4).map(esc).join(' · ')],
            chosen===g?'selected':'')));
      top.onclick=e=>{const b=e.target.closest('[data-theme]');if(b){const t=list[b.dataset.theme].name;choice=choice===t?'':t;draw();}};
      stockGrid(stocks,d,chosen?chosen.rows:items,kind);
    }
    bar.oninput=()=>{choice='';draw();};
    draw();
  }
  const flowRows=(d,events,dates,rank)=>dates.flatMap(day=>(events[day]||[])
    .map(([code,index,latest,a,b,until])=>({day,code,latest,until,rank:rank==='day'?a:rank==='rolling'?b:index,old:prior(d,code,day)}))
    .filter(r=>r.rank).sort((a,b)=>a.rank-b.rank));
  async function history(host,meta,day,tracking) {
    if(meta.reference||meta.name===rail)return;
    const d=await load();
    if(!host.isConnected)return;
    const dual=meta.name===pulse;
    const active=dual?(meta.scan_version||meta.version):null;
    const box=make('details','panel history-aggregation'),bar=make('div','toolbar'),body=make('div'),note=make('p','caption');
    const span=select('聚合交易日',[['14','近 14 个交易日'],['30','近 30 个交易日']],'14');
    const rank=select('聚合分时榜',[['day','当天强度'],['rolling','近三日强度']],'day');
    box.open=['bottom_surge','bottom_volume_board','volume_rally'].includes(meta.name);
    bar.append(span,...(meta.name===pulse?[rank]:[]),note);
    box.append(make('summary','chart-title','历史选股 · 概念跟踪'),bar,body,disclaimer(d));
    host.replaceChildren(box);
    function draw(){
      const dates=d.calendar.filter(t=>t<=day).slice(-Number(span.value)).reverse();
      const frames=historyByDay(tracking,dates,d.stocks,active);
      const items=dates.flatMap(day=>(frames.get(day)||[]).map(r=>({...r,old:prior(d,r.code,day),
        until:r.as_of,rank:dual?r[rank.value+'_rank']:r.rank,score:dual?r[rank.value+'_score']:r.score}))
        .filter(r=>r.rank).sort((a,b)=>a.rank-b.rank));
      note.textContent=(dates.at(-1)||'—')+' 至 '+(dates[0]||'—')+' · '+(active?active+' ':'')+'有记录 '+frames.size+' / '+dates.length+' 日 · 每日主记录 · '+items.length+' 笔';
      drill(body,d,items,'flow');
    }
    bar.oninput=draw; draw();
  }
  function curve(host,groups,months) {
    const chart=make('div','chart theme-curve'),bar=make('div','toolbar');
    const add=select('曲线概念',[['','添加概念'],...groups.map(g=>[g.name,g.name])],'');
    const pick=new Set(groups.slice(0,5).map(g=>g.name));
    const metric=select('月度指标',[['events','涨停次数'],['stocks','去重股票'],['days','活跃天数']],'events');
    host.replaceChildren(bar,chart);
    function draw(){
      bar.replaceChildren(metric,add,...[...pick].map(t=>button(t+' ×',()=>{pick.delete(t);draw();},true)));
      const series=groups.filter(g=>pick.has(g.name)).map(g=>({name:g.name,type:'line',symbolSize:7,
        data:months.map(m=>{
          const rows=g.rows.filter(r=>r.day.startsWith(m));
          return metric.value==='events'?rows.length:count(rows.map(r=>metric.value==='days'?r.day:r.code));
        })}));
      ensureChart(chart,{animation:false,legend:{top:4,type:'scroll'},grid:{left:52,right:20,bottom:30,top:50},
        tooltip:{trigger:'axis',confine:true},xAxis:{type:'category',data:months.map(m=>m.slice(5)+' 月')},
        yAxis:{type:'value',minInterval:1},series});
    }
    add.onchange=()=>{if(add.value)pick.add(add.value);add.value='';draw();};
    metric.onchange=draw;draw();
  }
  async function page(key) {
    const root=make('section','panorama');
    $('main').replaceChildren(root);
    const d=await load();
    if(!root.isConnected)return;
    const trend=key==='trend',view=location.hash.split('/')[2]||'day';
    const days=Object.keys(d.limits).sort().reverse();
    const title=trend?'日线主升浪总览':'短线看盘';
    root.append(make('div','page-head','<div><h1>'+title+'</h1><div class="sub">沪深主板 · 截至 '+d.day+'</div></div>'));
    if(!trend){
      const tabs=make('div','toolbar');
      for(const [value,label] of [['day','每日涨停'],['months','月度炒作曲线'],['spikes','历史妖股']])
        tabs.append(button(label,()=>location.hash='#/sentiment/'+value,value===view));
      root.append(tabs);
    }
    if(view==='spikes'){
      const rows=Object.entries(d.history).map(([code,spans])=>{
        const [day,gain,first]=spans.reduce((a,b)=>a[1]>=b[1]?a:b);
        return {day,code,gain,first,times:spans.length,key:'historical_spike'};
      }).sort((a,b)=>b.gain-a.gain);
      const host=make('section','panel');
      root.append(make('p','note',esc(d.start)+' 至 '+d.day+'，复权收盘价相隔 30 个交易日涨幅严格超过 130%。每只取最大一次，断档不跨窗，重叠窗口分别计数。'),host);
      stockGrid(host,d,rows,'spike');return;
    }
    const bar=make('div','toolbar'),cards=make('div','cards'),lines=make('div','panel'),host=make('section','panel'),note=make('p','caption');
    root.append(bar,cards,note,lines,host,disclaimer(d));
    lines.hidden=true;
    if(trend){
      const dates=days.filter(t=>t.startsWith(d.day.slice(0,4)));
      const events=d.flows[rail]||{},items=flowRows(d,events,dates);
      note.textContent='以量化火车轨当天通过筛选作为日线主升浪观察点，重复入选逐次记录。收益为信号收盘至逐笔跟踪截止日，未扣费，详见后续走势。';
      cards.innerHTML=metric('年内覆盖日',dates.filter(t=>events[t]).length)+metric('入选股票',count(items.map(r=>r.code)))+
        metric('行业数',partitions(d,items,'industry').length)+metric('信号次数',items.length);
      drill(host,d,items,'rail');return;
    }
    if(!days.length){host.textContent='尚无 2026 年起的交易日。';return;}
    const year=dateSelect('炒作年度',[...new Set(days.map(x=>x.slice(0,4)))]);
    const date=dateSelect('涨停日期',days);
    const monthly=view==='months',level=category();
    const items=days.flatMap(day=>d.limits[day].map(([code,height,exact])=>({day,code,height,exact,old:prior(d,code,day)}))
      .sort((a,b)=>b.height-a.height||a.code.localeCompare(b.code)));
    function rebuild(){
      const subset=items.filter(r=>r.day.startsWith(year.value));
      const months=[...new Set(days.filter(t=>t.startsWith(year.value)).map(t=>t.slice(0,7)))];
      const month=dateSelect('炒作月份',months);
      if(monthly){
        bar.replaceChildren(year,month,level);
        lines.hidden=false;
        const redraw=()=>curve(lines,partitions(d,subset,level.value),[...months].reverse());
        level.onchange=()=>{redraw();draw();};
        redraw();
      }else{
        const idx=days.indexOf(date.value);
        const back=button('← 前一日',()=>{date.value=days[idx+1];rebuild();});
        const forward=button('后一日 →',()=>{date.value=days[idx-1];rebuild();});
        back.disabled=idx===days.length-1;forward.disabled=!idx;
        bar.replaceChildren(back,date,forward,level);
        level.onchange=draw;
      }
      function draw(){
        const rows=items.filter(r=>r.day.startsWith(monthly?month.value:date.value));
        cards.innerHTML=metric(monthly?'涨停次数':'收盘涨停',rows.length)+metric('去重股票',count(rows.map(r=>r.code)))+
          metric('最高连板',Math.max(0,...rows.map(r=>r.height)))+metric('历史妖股',count(rows.filter(r=>r.old).map(r=>r.code)));
        note.textContent=(monthly?'按股票和交易日计次，当月统计到最后可用交易日。':'当日有交易 '+(d.coverage[date.value]||0)+' 只。')+
          '普通主板按 10% 涨停价收盘且最高等于涨停价，跳过最初 5 根。缺原价档案用复权价估算，本期 '+rows.filter(r=>!r.exact).length+' 笔估算。';
        drill(host,d,rows,'day',level);
      }
      month.onchange=draw;draw();
    }
    date.onchange=year.onchange=rebuild;rebuild();
  }
  function rsi(root,data){
    const options=[['industry','申万行业'],['concept','概念指数']].filter(([k])=>Object.keys(data?.[k]?.rsi||{}).length);
    if(!options.length){
      root.append(make('p','empty','暂时没有满足 14 日预热要求的板块数据。'));
      return;
    }
    const box=make('section','panel'),bar=make('div','toolbar'),cards=make('div','cards'),body=make('div','theme-results');
    const type=select('RSI 分类',options,options[0][0]);
    const status=select('RSI 状态',[['','全部板块'],['hot','超买'],['cold','超卖'],['middle','中性']],'');
    const query=search('查板块');
    bar.append(type,status,query);
    box.append(make('div','chart-title','板块超买超卖 · RSI (14)'),bar,cards,body,
      make('p','caption','Wilder 平滑，行业按主板成分日等权复合，概念按指数收盘。>70 超买，<30 超卖。缺口后重新预热 14 日，横盘记 50。'));
    root.append(box);
    function draw(){
      const t=data[type.value],rows=Object.entries(t.rsi).map(([name,v])=>{
        const x=v.at(-1);return {x,name,prev:v.at(-2),zone:x>70?'hot':x<30?'cold':'middle'};
      }).filter(r=>Number.isFinite(r.x)).sort((a,b)=>status.value==='cold'?a.x-b.x:b.x-a.x);
      cards.innerHTML=metric('截至',t.as_of)+metric('超买',rows.filter(r=>r.zone==='hot').length)+metric('超卖',rows.filter(r=>r.zone==='cold').length)+metric('可比板块',rows.length);
      body.innerHTML=table(['板块','RSI 14','昨日','变化','状态'],rows.filter(r=>(!status.value||r.zone===status.value)&&r.name.includes(query.value.trim()))
        .map(r=>tr([esc(r.name),'<span class="theme-meter '+r.zone+'" style="--fill:'+r.x+'%">'+num(r.x)+'</span>',r.prev==null?'—':num(r.prev),r.prev==null?'—':num(r.x-r.prev),{hot:'超买',cold:'超卖',middle:'中性'}[r.zone]])));
    }
    bar.oninput=draw;draw();
  }
  return {page,history,rsi};
}
