/* R2 仅对分钟已核验且收盘满足条件的样本分组。不看未来收益。 */
function shapeCases(data, minutes, limit, speed=data.rule.rise_minutes) {
  const exact=[], nearby=[], other=[];
  for (const row of data.rows) {
    const leg=row.legs.find(x=>x.start>=minutes && row.peak-x.start<=speed);
    if(!leg) {
      other.push({row,reason:row.peak<=minutes?'过早见顶':'未满足午后直拉'});
      continue;
    }
    const item={row,leg,width:100*(leg.hi-leg.lo)/row.cap};
    (100*(leg.hi-leg.lo)<=limit*row.cap?exact:nearby).push(item);
  }
  nearby.sort((a,b)=>a.width-b.width || b.row.date.localeCompare(a.row.date));
  return {exact, nearby, other};
}

function shapeStats(items, day) {
  const results = items.map(x=>x.row.results[day-1]).filter(x=>Number.isFinite(x?.net));
  const vals = results.map(x=>x.net).sort((a,b)=>a-b), n=vals.length;
  const wins = vals.filter(x=>x>0).length;
  const avg = a=>a.length?a.reduce((s,v)=>s+v,0)/a.length:null;
  return {n, wins, win:n?100*wins/n:null, mean:avg(vals),
    median:n?(vals[Math.floor((n-1)/2)]+vals[Math.floor(n/2)])/2:null,
    excess:avg(results.filter(x=>Number.isFinite(x.bench)).map(x=>x.net-x.bench))};
}

function renderShapeReview(root, data, {esc,ensureChart,pct,cls}) {
  const {rule,stats:s}=data;
  let speed=rule.rise_minutes, minutes=rule.minutes, limit=rule.range_pct, horizon=5, chart='minute', group, chosen;
  const $=selector=>root.querySelector(selector);
  const time=t=>String(t).padStart(4,'0').replace(/(..)(..)/,'$1:$2');
  const price=v=>(v/100).toFixed(2);
  const pm=v=>v==null?'—':'<span class="'+cls(v)+'">'+pct(v)+'</span>';
  const buttons=(values,current,action,label)=>values.map(v=>
    '<button type="button" data-'+action+'="'+v+'" aria-pressed="'+(v===current)+'">'+label(v)+'</button>').join('');
  const horizons=[2,3,5,10];
  const choices=[2,2.5,3,3.5,4,5,6,8,9,10];
  const metric=(k,v,note)=>'<div><span>'+k+'</span><strong>'+v+'</strong><small>'+note+'</small></div>';
  const conflicts=Object.entries(s.issues).filter(([k])=>!['seal','verified','close_or_retreat'].includes(k))
    .reduce((a,[,v])=>a+v,0);
  root.innerHTML=`
    <div class="page-head"><div><h1>历史走势回顾</h1>
      <div class="sub">沪深主板 · 确认日 ${esc(data.start)} 至 ${esc(data.end)} · 独立历史样本</div></div></div>
    <div class="sr">
      <section class="sr-rule">
        <div class="sr-row"><h2><span class="sr-tag">${esc(data.version)}</span> 底部首板回封，次日午后直拉回落</h2>
          <button class="sr-reset" data-reset>恢复原始条件</button></div>
        <div class="sr-steps">
          <div><b>01　低位首板</b>前收在近 30 日价格区间下 30%，此前 5 日无收盘涨停。</div>
          <div><b>02　一次炸板后回封</b>首板日先封住涨停，打开一次后重新封住，涨停收盘。</div>
          <div><b>03　次日上午横盘，午后拉升回落</b>低开 2%～4%，整个上午横盘，下午才直拉。收涨 ≥3%，较最高涨幅回落 ≥1 个百分点，成交量超过首板日。</div>
        </div>
        <div class="sr-tools">
          <label>最早起涨 <select id="sr-length">${[120,150,180,210].map((v,i)=>'<option value="'+v+'">'+['13:00','13:30','14:00','14:30'][i]+'</option>').join('')}</select></label>
          <label>振幅上限 <select id="sr-limit">${choices.map(v=>'<option value="'+v+'">'+v+'%</option>').join('')}</select></label>
          <label>直拉至最高 <select id="sr-speed">${[5,10,15,30].map(v=>'<option value="'+v+'">'+v+' 分钟内</option>').join('')}</select></label>
          <span id="sr-explain"></span>
        </div>
        <details><summary>筛选过程与样本范围</summary>
          <div class="sr-funnel">${[['历史主板股',s.universe],['低位首板',s.bottom],['次日低开',s.gap],['触及 +3% 且放量',s.candidate],
              ['分钟核验通过',s.candidate-conflicts],['一次炸板回封',s.verified],['收涨及回落达标',s.finish]].map(([l,v])=>'<span>'+l+' <b>'+v.toLocaleString()+'</b></span>').join('')}</div>
          <p>第一项按股票计数，其余按相邻两交易日事件计数。剔除停牌、ST、价格不连续等窗口。首板前一日收盘在前 30 日最低价到最高价的底部 30%。普通主板按昨收 × 1.10 四舍五入到分估算涨停价。近五日以收盘涨停计。</p>
          <p>按有成交分钟的收盘价首次封板，之后最低价低于板价算打开，重新收在板价算回封。连续打开只记一次，分钟内多次开合无法分辨。两天都要求完整分钟时钟、日线开高低收一致、成交量偏差不超过 2%。缺片段 ${s.issues.missing||0} 组，价格冲突 ${s.issues.ohlc||0} 组，其他异常 ${conflicts-(s.issues.missing||0)-(s.issues.ohlc||0)} 组。</p>
          <p>从 09:30 到起涨前整段取最高与最低之差，除以首板涨停价。覆盖 09:30 到 11:30 和午后起涨前所有分钟，不截取其中最平的一段。紧接着的上行段从上一分钟收盘起算，首分钟上涨，至第一次触及全天最高，至少拉升 4 个百分点。途中按分钟收盘测得的最大回撤 ≤1 个百分点。用时只计交易分钟，午休不计，最高价所在分钟取最高价。多个分界合格时先取盘整振幅最小者，同宽选更短的拉升。</p>
          <p>涨幅均相对首板收盘价。收盘须达到其 103%，且最高价减收盘价至少为首板收盘价的 1%。例如首板收于 10 元，次日收在 10.30 元时，最高价至少为 10.40 元。次日全天成交股数须严格高于首板日。</p>
          <p>公开原价日线 a-share-data，分钟行情 neigezhu，交集截至 ${esc(data.end)}，后续日线截至 ${esc(data.pricesEnd)}。名称取本地名录，以代码为准。冻结样本不会随日报自动延长。未命中只代表可核验范围。</p>
        </details>
      </section>
      <section class="sr-results"></section>
      <section class="sr-case"></section>
      <section class="sr-list"></section>
    </div>`;

  function refresh(resetGroup=true) {
    const {exact,nearby,other}=shapeCases(data,minutes,limit,speed);
    const original=speed===rule.rise_minutes && minutes===rule.minutes && limit===rule.range_pct;
    if (resetGroup) {group=exact.length?'exact':nearby.length?'nearby':'other';chosen=null;}
    const end=minutes===120?1300:data.times[minutes], stat=shapeStats(exact,horizon);
    $('#sr-length').value=minutes;
    $('#sr-speed').value=speed;
    $('#sr-limit').value=limit;
    $('#sr-explain').textContent='09:30 起横盘，最早 '+time(end)+' 直拉，途中回撤 ≤1 个百分点。';
    const next=choices.find(v=>v>limit && nearby.length && nearby[0].width<=v);
    $('.sr-results').innerHTML=`
      <div class="sr-row"><h2>${original?'原始条件回测':'调整条件回测'} <small>确认日为 T</small></h2>
        <div class="sr-buttons">${buttons(horizons,horizon,'horizon',v=>'T+'+v)}</div></div>
      <div class="sr-metrics">
        ${metric('符合条件',exact.length+' <i>组</i>',(exact.length+nearby.length)+' 组通过直拉时序检查')}
        ${metric('净收益为正',stat.n?stat.win.toFixed(2)+'%':'—',stat.n?stat.wins+' 胜 / '+stat.n+' 笔可计':'暂无可计样本')}
        ${metric('平均净收益',pm(stat.mean),'T+1 开盘至 T+'+horizon+' 收盘')}
        ${metric('净收益中位数',pm(stat.median),'扣除成本 '+rule.cost_pct+' 个百分点')}
        ${metric('平均超额',stat.excess==null?'—':pm(stat.excess).replace('%',''),'相对沪深 300 · 百分点')}
      </div>
      <div class="sr-hint">${exact.length ?
        '次日放量在收盘确认。买入次一交易日起可卖。当前期限未计 '+(exact.length-stat.n)+' 组。'+(stat.n<20?' 样本较少，仅作个案回顾。':'') :
        '当前条件下没有可核验的完整命中。'+(nearby.length?'最接近的振幅为 '+nearby[0].width.toFixed(2)+'%，下方仅作对照，不计入回测。':'未通过直拉时序的样本单列展示。')}
        ${!exact.length&&next?'<button data-relax="'+next+'">对照振幅 ≤ '+next+'%</button>':''}</div>
      <div class="sr-horizons sr-compare"><span>仅调整振幅</span>${[2,4,5,8,10].map(v=>{
        const count=shapeCases(data,minutes,v,speed).exact.length;
        return '<button data-relax="'+v+'" aria-pressed="'+(v===limit)+'">≤ '+v+'%　<b>'+count+' 组</b></button>';
      }).join('')}</div>
      ${exact.length?'<div class="sr-horizons">'+horizons.map(n=>{
        const st=shapeStats(exact,n);return '<button data-horizon="'+n+'" aria-pressed="'+(horizon===n)+'">T+'+n+' 平均 '+pm(st.mean)+' <small>'+st.n+' 笔</small></button>';
      }).join('')+'</div>':''}`;
    const items={exact,nearby,other}[group];
    if(!items.some(x=>x.row===chosen)) chosen=items[0]?.row;
    const title={exact:'命中记录',nearby:'接近案例',other:'时序不符'}[group];
    $('.sr-list').innerHTML=`
      <div class="sr-row"><h2>历史明细</h2><div class="sr-buttons">${buttons(['exact','nearby','other'],group,'group',g=>({exact:'命中 '+exact.length,nearby:'振幅超限 '+nearby.length,other:'时序不符 '+other.length})[g])}</div></div>
      <p>${group==='exact'?'按确认日从近到远排列。':group==='other'?'收盘与回落达标，但最高点过早或拉升段不符合条件，均不计入回测。':'按振幅从小到大排列，全部排除在当前回测之外。'}点击任意一行回看两天分时和后续走势。</p>
      ${!items.length?'<p class="sr-none">此分组暂无样本</p>':`<div class="sr-scroll"><table><thead><tr>
        <th>股票</th><th>确认日</th><th>低开</th><th>横盘振幅</th><th>直拉用时</th><th>最高涨幅</th><th>收盘涨幅</th><th>回落（百分点）</th><th>成交量比</th><th>T+${horizon} 净收益</th></tr></thead>
        <tbody>${items.map(({row:r,width,leg,reason},i)=>`<tr data-idx="${i}" class="${r===chosen?'sr-current':''}">
        <td><button data-idx="${i}">${esc(r.name||r.code)}</button> <small>${r.name?r.code:''}</small></td><td>${r.date}</td>
        <td>${pct(r.gap)}</td><td>${leg?width.toFixed(2)+'%':'—'}</td><td>${leg?(r.peak-leg.start)+' 分钟':reason}</td>
        <td>${pct(100*(r.high-r.cap)/r.cap)}</td><td>${pct(100*(r.close-r.cap)/r.cap)}</td><td>${(100*(r.high-r.close)/r.cap).toFixed(2)}</td><td>${r.volume.toFixed(2)} 倍</td><td>${pm(r.results[horizon-1]?.net)}</td></tr>`).join('')}</tbody></table></div>`}
      <p>按笔等权统计。开盘涨停不模拟买入，缺行情、除权、状态变化与退出日一字跌停等不可比结果留空。超额为净收益减去同期指数涨幅，按百分点理解。</p>`;
    const panel=$('.sr-case');
    function show(item) {
      if(!item){panel.hidden=true;panel.replaceChildren();return;}
      panel.hidden=false;
      const {row:r,width,leg,reason}=item;
      const pp=value=>(100*value/r.cap).toFixed(2);
      const plateau=leg?`09:30–${time(data.times[leg.start])}　${price(leg.lo)}～${price(leg.hi)} 元，振幅 <b>${width.toFixed(2)}%</b>${group==='nearby'?' <span class="sr-over">超出 '+(width-limit).toFixed(2)+' 个百分点</span>':''}`:'<b>'+reason+'</b>';
      chosen=r;
      panel.innerHTML=`
        <div class="sr-row"><h2><span class="sr-tag ${group!=='exact'?'sr-amber':''}">${title}</span>
        ${esc(r.name)} ${r.code} <small>${r.date} 确认</small></h2>
        <div class="sr-buttons">${buttons(['minute','daily'],chart,'chart',v=>v==='minute'?'两日分时':'日 K 与后续')}</div></div>
        <p>前收区间位置 ${r.position.toFixed(1)}%　低开 ${pct(r.gap)}　${plateau}　次日量为首板的 ${r.volume.toFixed(2)} 倍</p>
        <div class="sr-phase">
          ${leg?'<span>直拉 <b>'+ (r.peak-leg.start)+' 分钟</b>　上涨 '+pp(leg.gain)+' 个百分点　途中回撤 '+pp(leg.draw)+' 个百分点</span>':''}
          <span>最高 ${pm(100*(r.high-r.cap)/r.cap)}　收盘 ${pm(100*(r.close-r.cap)/r.cap)}　回落 <b>${pp(r.high-r.close)} 个百分点</b></span>
        </div>
        <div class="sr-graphs ${chart==='daily'?'sr-single':''}"></div>
        <div class="sr-foot"><b>${r.entry?'T+1 开盘 '+price(r.entry)+' 元':'未模拟买入'}</b>
        ${horizons.map(n=>'<span>T+'+n+'　'+pm(r.results[n-1]?.net)+'</span>').join('')}
        <small>${esc(r.results[horizon-1]?.reason||'模拟净收益')} · ${group!=='exact'?'仅供对照':'计入条件样本'}</small></div>`;
      const host=panel.querySelector('.sr-graphs');
      if(chart==='daily') shapeDaily(host,r,ensureChart,time,price);
      else shapeMinutes(host,r,leg,ensureChart,time,price);
    }
    show(items.find(x=>x.row===chosen));
    $('.sr-list').onclick=e=>{
      const pick=e.target.closest('[data-idx]');
      if(!pick)return;
      for(const tr of root.querySelectorAll('tr[data-idx]')) tr.classList.toggle('sr-current',tr.dataset.idx===pick.dataset.idx);
      show(items[+pick.dataset.idx]);
      panel.scrollIntoView({block:'nearest'});
    };
  }
  $('.sr').onclick=e=>{
    const b=e.target.closest('button'); if(!b)return;
    const d=b.dataset;
    if('reset' in d){speed=rule.rise_minutes;minutes=rule.minutes;limit=rule.range_pct;horizon=5;chart='minute';refresh();}
    else if(d.relax){limit=+d.relax;refresh();}
    else if(d.horizon){horizon=+d.horizon;refresh(false);}
    else if(d.group){group=d.group;chosen=null;refresh(false);}
    else if(d.chart){chart=d.chart;refresh(false);}
  };
  $('#sr-speed').onchange=e=>{speed=+e.target.value;refresh();};
  $('#sr-length').onchange=e=>{minutes=+e.target.value;refresh();};
  $('#sr-limit').onchange=e=>{limit=+e.target.value;refresh();};
  refresh();
}

function shapePlot(host, title, caption, bars, labels, price, {axis,series,marks}) {
  const box=document.createElement('div');
  box.innerHTML='<div class="sr-plot-title">'+title+'</div><div class="sr-legend">'+caption+'</div><div class="sr-canvas"></div>';
  host.append(box);
  const red='#c54553', green='#0a8a75', muted='#62778b';
  const vol=n=>n>=100000000?(n/100000000).toFixed(2)+' 亿股':(n/10000).toFixed(2)+' 万股';
  const option={
    animation:false,
    grid:[{left:53,right:15,top:16,bottom:95},{left:53,right:15,height:42,bottom:30}],
    axisPointer:{link:[{xAxisIndex:'all'}]},
    tooltip:{trigger:'axis',confine:true,backgroundColor:'#122337',borderWidth:0,textStyle:{color:'#fff',fontSize:12},
      formatter:ps=>{
        const i=ps[0]?.dataIndex, b=bars[i]; if(!b)return '';
        if(b.length===1)return labels[i]+'　缺行情';
        return labels[i]+(marks[i]?'　'+marks[i]:'')+'<br>开 '+price(b[1])+'　收 '+price(b[4])+
          '<br>高 '+price(b[2])+'　低 '+price(b[3])+'<br>成交 '+vol(b[5]);
      }},
    xAxis:[0,1].map(gridIndex=>({gridIndex,type:'category',data:labels,
      axisTick:{show:false},axisLine:{lineStyle:{color:'#dce6ea'}},
      axisLabel:{show:!!gridIndex,hideOverlap:true,fontSize:10,color:muted,
        formatter:v=>v.length>5?v.slice(5):v}})),
    yAxis:[{type:'value',scale:true,splitNumber:4,axisLabel:{color:muted,fontSize:10},splitLine:{lineStyle:{color:'#eaf0f3'}},...axis},
      {gridIndex:1,type:'value',splitLine:{show:false},axisLabel:{show:false},name:'量',nameLocation:'middle',
       nameRotate:0,nameGap:22,nameTextStyle:{fontSize:11,color:muted}}],
    series:[...series,{type:'bar',xAxisIndex:1,yAxisIndex:1,data:bars.map(b=>b.length===1?null:
        {value:b[5],itemStyle:{color:b[4]>=b[1]?red:green,opacity:.65}})}]
  };
  return [box.lastElementChild,option];
}

function shapeMinutes(host,r,leg,ensure,time,price) {
  const inks=['#2063ab','#d67716','#0a806f'], red='#c54553';
  r.minutes.forEach((bars,side)=>{
    const labels=bars.map(b=>time(b[0])), base=side?r.cap:r.candles[29][4];
    const rel=v=>100*(v/base-1);
    const lines=bars.map(b=>rel(b[4]));
    const points=side?[...(leg?[[bars[leg.start][0],4,'起涨前','#0a806f']]:[]),
      [bars[r.peak][0],2,'最高',red],[1500,4,'收盘','#965816']]:r.events.map((v,i)=>[v,i===1?3:4,['首封','炸板','回封'][i],inks[i]]);
    const marks={},dots=[],notes=[];
    for (const [t,col,desc,color] of points) {
      const i=labels.indexOf(time(t));
      if(i<0)continue;
      marks[i]=[marks[i],desc].filter(Boolean).join(' / ');
      notes.push('<span style="color:'+color+'">● '+desc+' '+time(t)+'</span>');
      dots.push({coord:[i,rel(bars[i][col])],itemStyle:{color,borderColor:'#fff',borderWidth:1.5}});
    }
    const bands=side?[
      ...(leg?[
        [{xAxis:0,itemStyle:{color:'rgba(22,138,121,.085)'}},{xAxis:leg.start}],
        [{xAxis:leg.start,itemStyle:{color:'rgba(213,69,86,.16)'}},{xAxis:r.peak}]
      ]:[]),
      [{xAxis:r.peak,itemStyle:{color:'rgba(219,144,40,.08)'}},{xAxis:bars.length-1}]
    ]:[];
    const level=side?3:rel(r.cap);
    const series=[{type:'line',name:'分钟收盘',data:lines,showSymbol:false,clip:true,
      lineStyle:{color:side?'#0f7d75':'#285a91',width:1.8},
      areaStyle:{color:side?'#0f7d75':'#285a91',opacity:.055},
      markLine:{silent:true,symbol:'none',lineStyle:{color:'#b45f35',type:'dashed',width:1},label:{show:false},data:[{yAxis:level}]},
      markArea:side?{silent:true,data:bands}:undefined,
      markPoint:{symbol:'circle',symbolSize:10,label:{show:false},data:dots}}];
    const all=[...lines,...dots.map(d=>d.coord[1]),level,...bars.map(b=>rel(b[3])),...bars.map(b=>rel(b[2]))];
    const axis={min:Math.floor(Math.min(...all)-.3),max:Math.ceil(Math.max(...all)+.3),
      axisLabel:{color:'#62778b',fontSize:10,formatter:v=>v+'%'}};
    const title=side?'次日 · 冲高回落　'+r.date:'首板 · 炸板回封　'+r.first;
    const today=r.candles[30+side];
    const report=side?'开盘 '+price(today[1])+'　最高 '+price(today[2])+'　收盘 '+price(today[4]):'涨停收盘 '+price(today[4]);
    const dailyNote='<span class="sr-volume">'+report+' 元　成交 '+(today[5]/10000).toFixed(2)+' 万股</span>';
    const [canvas,opt]=shapePlot(host,title,notes.join('')+dailyNote,bars,labels,price,{axis,series,marks});
    // 次日触价可能只出现在分钟最高价，用细线补出分钟高低范围。
    opt.series.unshift({type:'candlestick',data:bars.map(b=>[rel(b[1]),rel(b[4]),rel(b[3]),rel(b[2])]),
      itemStyle:{color:'#7995af',color0:'#7995af',borderColor:'#7995af',borderColor0:'#7995af',opacity:.29},barMaxWidth:1.5});
    const fmt=opt.tooltip.formatter;
    opt.tooltip.formatter=ps=>fmt(ps)+'<br>收盘相对昨收 '+lines[ps[0].dataIndex].toFixed(2)+'%';
    ensure(canvas,opt);
  });
}

function shapeDaily(host,r,ensure,time,price) {
  const bars=r.candles,labels=bars.map(x=>x[0]),marks={30:'首板',31:'次日确认'};
  if(r.entry)marks[32]='模拟买入';
  const series=[{type:'candlestick',
    itemStyle:{color:'#cf4453',color0:'#0b8c74',borderColor:'#cf4453',borderColor0:'#0b8c74'},
    data:bars.map(b=>b.length===1?'-':[b[1]/100,b[4]/100,b[3]/100,b[2]/100]),
    markArea:{silent:true,itemStyle:{color:'rgba(30,120,115,.09)'},data:[[{xAxis:30},{xAxis:31}]]},
    markPoint:{symbol:'circle',symbolSize:7,itemStyle:{color:'#31689d'},label:{show:false},
      data:Object.keys(marks).map(i=>({coord:[Number(i),bars[i][i==='32'?1:4]/100]}))}}];
  ensure(...shapePlot(host,'前 30 日与确认后 10 个交易日',
    '<span>首板 '+r.first+'</span><span>确认 '+r.date+'</span><span>未复权 · 元</span>',
    bars,labels,price,{axis:{},series,marks}));
}
